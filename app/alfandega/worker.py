"""Consume declarations and assess them. Delivery is at least once, so processing is idempotent."""

import json
import logging
import time
from uuid import UUID

import pika
import psycopg

from . import broker
from .config import Settings
from .rules import Item, assess
from .telemetry import beat, setup_logging, statsd

log = logging.getLogger("alfandega.worker")


class PoisonMessage(Exception):
    """Trying again cannot help: the message goes to the dead-letter queue."""


def parse(body: bytes) -> UUID:
    try:
        return UUID(json.loads(body)["declaration_id"])
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise PoisonMessage(f"malformed message: {error!r}") from error


def process(database: psycopg.Connection, declaration_id: UUID) -> str | None:
    """Assess one declaration. Returns its channel, or None if it was already assessed."""
    with database.transaction():
        found = database.execute(
            "SELECT status, created_at FROM declarations WHERE id = %s FOR UPDATE", (declaration_id,)
        ).fetchone()
        if found is None:
            raise PoisonMessage(f"declaration {declaration_id} does not exist")
        status, created_at = found
        if status != "RECEIVED":
            return None
        items = [
            Item(*row)
            for row in database.execute(
                "SELECT hs_code, quantity, unit_value_cents FROM declaration_items "
                "WHERE declaration_id = %s ORDER BY position",
                (declaration_id,),
            )
        ]
        # The rate that applies is the one valid on the day the declaration was made.
        rates = dict(
            database.execute(
                "SELECT chapter, rate_bps FROM tariffs WHERE valid @> (%s AT TIME ZONE 'UTC')::date",
                (created_at,),
            ).fetchall()
        )
        restricted = dict(database.execute("SELECT chapter, reason FROM restricted_chapters").fetchall())
        result = assess(items, rates, restricted)
        waited = database.execute(
            "UPDATE declarations SET status = %s, channel = %s, duty_cents = %s, vat_cents = %s, "
            "reasons = %s, assessed_at = clock_timestamp() WHERE id = %s "
            "RETURNING extract(epoch FROM assessed_at - created_at)::float",
            (result.status, result.channel, result.duty_cents, result.vat_cents, list(result.reasons),
             declaration_id),
        ).fetchone()[0]
        database.execute(
            "INSERT INTO declaration_events (declaration_id, status, note) VALUES (%s, %s, %s)",
            (declaration_id, result.status, "; ".join(result.reasons) or None),
        )
    statsd.increment("declarations.assessed", tags=[f"channel:{result.channel.lower()}"])
    statsd.distribution("declarations.wait", waited)
    log.info(
        "declaration assessed",
        extra={"declaration_id": declaration_id, "channel": result.channel, "wait_s": round(waited, 3)},
    )
    return result.channel


def handle(database: psycopg.Connection, channel, delivery_tag: int, body: bytes) -> None:
    try:
        process(database, parse(body))
    except PoisonMessage as error:
        statsd.increment("declarations.poisoned")
        log.error("message sent to the dead-letter queue", extra={"reason": str(error)})
        channel.basic_nack(delivery_tag, requeue=False)
    else:
        channel.basic_ack(delivery_tag)


def run(settings: Settings) -> None:
    # The database comes first: without it, messages stay in the queue instead of using up deliveries.
    with psycopg.connect(settings.database_url, autocommit=True) as database:
        connection = broker.connect(settings)
        try:
            channel = connection.channel()
            broker.declare(channel)
            channel.basic_qos(prefetch_count=10)
            log.info("worker connected")
            for method, _, body in channel.consume(broker.QUEUE, inactivity_timeout=1):
                beat()
                if method is not None:
                    handle(database, channel, method.delivery_tag, body)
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
            beat()
            statsd.increment("worker.reconnects")
            log.warning("dependency unavailable, retrying", extra={"reason": repr(error)})
            time.sleep(2)


if __name__ == "__main__":
    main()
