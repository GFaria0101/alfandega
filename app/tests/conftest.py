import os
from uuid import uuid4

import psycopg
import pytest

from alfandega import config, migrate

API_KEY = "test-key"


@pytest.fixture(scope="session")
def settings():
    """A database and a RabbitMQ virtual host of their own, so tests never touch lab data."""
    url = os.environ.get("DATABASE_URL")
    if not url or not os.environ.get("AMQP_URL"):
        pytest.skip("DATABASE_URL and AMQP_URL are not set")
    name = f"test_{uuid4().hex[:12]}"
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(f"CREATE DATABASE {name}")
        test_url = url.rsplit("/", 1)[0] + "/" + name
        migrate.run(test_url)
        yield config.Settings(
            database_url=test_url,
            amqp_url=os.environ["AMQP_URL"],
            api_key=API_KEY,
            ca_file=os.environ.get("CA_FILE", ""),
        )
        admin.execute(f"DROP DATABASE {name} WITH (FORCE)")


@pytest.fixture
def queues(settings, monkeypatch):
    """Topology with unique names. Yields an open channel."""
    from alfandega import broker

    suffix = uuid4().hex[:8]
    names = ("EXCHANGE", "QUEUE", "DEAD_EXCHANGE", "DEAD_QUEUE")
    for name in names:
        monkeypatch.setattr(broker, name, f"test.{name.lower()}.{suffix}")
    connection = broker.connect(settings)
    channel = connection.channel()
    broker.declare(channel)
    channel.confirm_delivery()
    yield channel
    if channel.is_open:
        for name in names:
            delete = channel.queue_delete if name.endswith("QUEUE") else channel.exchange_delete
            delete(getattr(broker, name))
        connection.close()
