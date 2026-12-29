"""RabbitMQ connection and topology. Amazon MQ only accepts TLS, so TLS is also used locally."""

import ssl

import pika

from .config import Settings

EXCHANGE = "alfandega"
QUEUE = "declarations.assess"
ROUTING_KEY = "declaration.received"
DEAD_EXCHANGE = "alfandega.dead"
DEAD_QUEUE = "declarations.dead"


def connect(settings: Settings) -> pika.BlockingConnection:
    if not settings.amqp_url:
        raise SystemExit("environment variable AMQP_URL is required")
    parameters = pika.URLParameters(settings.amqp_url)
    parameters.heartbeat = 30
    parameters.blocked_connection_timeout = 30
    parameters.socket_timeout = 5
    if settings.amqp_url.startswith("amqps://"):
        # An empty CA_FILE means the system trust store, which is what Amazon MQ needs.
        context = ssl.create_default_context(cafile=settings.ca_file or None)
        parameters.ssl_options = pika.SSLOptions(context, parameters.host)
    return pika.BlockingConnection(parameters)


def declare(channel) -> None:
    channel.exchange_declare(EXCHANGE, "topic", durable=True)
    channel.exchange_declare(DEAD_EXCHANGE, "fanout", durable=True)
    channel.queue_declare(DEAD_QUEUE, durable=True, arguments={"x-queue-type": "quorum"})
    channel.queue_bind(DEAD_QUEUE, DEAD_EXCHANGE)
    channel.queue_declare(
        QUEUE,
        durable=True,
        arguments={
            "x-queue-type": "quorum",
            "x-dead-letter-exchange": DEAD_EXCHANGE,
            # A message that keeps killing its worker ends in the dead-letter queue.
            "x-delivery-limit": 10,
        },
    )
    channel.queue_bind(QUEUE, EXCHANGE, ROUTING_KEY)
