"""Publish the outbox to RabbitMQ. A row is marked only after the broker confirms the message."""

import json
import logging
import time

import pika
import psycopg

from . import broker
from .config import Settings
from .telemetry import beat, setup_logging, statsd

log = logging.getLogger("alfandega.relay")
BATCH = 100
PERSISTENT = pika.BasicProperties(delivery_mode=2, content_type="application/json")


def publish_batch(database: psycopg.Connection, channel) -> int:
    """Publish up to BATCH rows. If the broker refuses one, the transaction rolls back and all are retried."""
    with database.transaction():
        rows = database.execute(
            "SELECT id, declaration_id FROM outbox WHERE published_at IS NULL "
            "ORDER BY id LIMIT %s FOR UPDATE SKIP LOCKED",
            (BATCH,),
        ).fetchall()
        for _, declaration_id in rows:
            body = json.dumps({"declaration_id": str(declaration_id)}).encode()
            channel.basic_publish(broker.EXCHANGE, broker.ROUTING_KEY, body, PERSISTENT, mandatory=True)
        if rows:
            database.execute(
                "UPDATE outbox SET published_at = now() WHERE id = ANY(%s)", ([row[0] for row in rows],)
            )
    return len(rows)


def report(database: psycopg.Connection, channel) -> None:
    pending, oldest = database.execute(
        "SELECT count(*), coalesce(extract(epoch FROM now() - min(created_at)), 0)::float "
        "FROM outbox WHERE published_at IS NULL"
    ).fetchone()
    statsd.gauge("outbox.pending", pending)
    statsd.gauge("outbox.oldest_seconds", oldest)
    for queue in (broker.QUEUE, broker.DEAD_QUEUE):
        depth = channel.queue_declare(queue, passive=True).method.message_count
        statsd.gauge("queue.depth", depth, tags=[f"queue:{queue}"])
    database.execute("DELETE FROM outbox WHERE published_at < now() - INTERVAL '7 days'")


def run(settings: Settings) -> None:
    with psycopg.connect(settings.database_url, autocommit=True) as database:
        connection = broker.connect(settings)
        try:
            channel = connection.channel()
            broker.declare(channel)
            channel.confirm_delivery()
            log.info("relay connected")
            next_report = 0.0
            while True:
                published = publish_batch(database, channel)
                if published:
                    statsd.increment("outbox.published", published)
                if time.monotonic() >= next_report:
                    report(database, channel)
                    next_report = time.monotonic() + 10
                beat()
                if published < BATCH:
                    connection.sleep(0.5)
        finally:
            if connection.is_open:
                connection.close()


def main() -> None:
    setup_logging()
    settings = Settings()
    while True:
        try:
            run(settings)
        except (pika.exceptions.AMQPError, psycopg.OperationalError, OSError) as error:
            # An outage of a dependency is not a fault of this process: restarting would not help.
            beat()
            statsd.increment("relay.reconnects")
            log.warning("dependency unavailable, retrying", extra={"reason": repr(error)})
            time.sleep(2)


if __name__ == "__main__":
    main()
