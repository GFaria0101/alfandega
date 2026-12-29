"""Against real PostgreSQL and RabbitMQ."""

from uuid import uuid4

import pika
import psycopg
import pytest
from fastapi.testclient import TestClient

from alfandega import broker, dlq, migrate, relay, worker
from alfandega.api import create_app
from conftest import API_KEY

pytestmark = pytest.mark.integration
SHOES = {"hs_code": "640399", "description": "Shoes", "quantity": 1, "unit_value_cents": 20000}


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings), headers={"X-Api-Key": API_KEY}) as client:
        yield client


@pytest.fixture
def database(settings):
    with psycopg.connect(settings.database_url, autocommit=True) as connection:
        connection.execute("TRUNCATE declarations CASCADE")
        yield connection


def submit(client, key=None, **changes):
    body = {"reference": "P-1", "origin_country": "BR", "items": [SHOES]} | changes
    return client.post("/v1/declarations", json=body, headers={"Idempotency-Key": key or uuid4().hex})


def consume_one(channel, database):
    method, _, body = channel.basic_get(broker.QUEUE)
    assert method is not None
    worker.handle(database, channel, method.delivery_tag, body)


def depth(channel, queue):
    return channel.queue_declare(queue, passive=True).method.message_count


def test_declaration_goes_from_request_to_release(client, database, queues):
    created = submit(client)
    assert created.status_code == 202
    assert created.json()["status"] == "RECEIVED"
    assert relay.publish_batch(database, queues) == 1
    assert relay.publish_batch(database, queues) == 0
    consume_one(queues, database)
    done = client.get(f"/v1/declarations/{created.json()['id']}").json()
    assert (done["status"], done["duty_cents"], done["vat_cents"]) == ("RELEASED", 3400, 5382)


def test_same_key_returns_the_original_and_queues_nothing_new(client, database):
    first, second = submit(client, "same-key-1"), submit(client, "same-key-1")
    assert first.json() == second.json()
    assert database.execute("SELECT count(*) FROM outbox").fetchone()[0] == 1
    assert submit(client, "same-key-1", reference="other").status_code == 409


def test_a_second_delivery_changes_nothing(client, database):
    declaration = submit(client).json()["id"]
    assert worker.process(database, declaration) == "GREEN"
    assert worker.process(database, declaration) is None
    events = database.execute("SELECT count(*) FROM declaration_events WHERE declaration_id = %s", (declaration,))
    assert events.fetchone()[0] == 2


def test_only_held_declarations_can_be_decided_and_only_once(client, database):
    weapon = SHOES | {"hs_code": "930200"}
    declaration = submit(client, items=[weapon]).json()["id"]
    url = f"/v1/declarations/{declaration}/decision"
    body = {"decision": "SEIZE", "note": "no licence"}
    assert client.post(url, json=body).status_code == 409
    worker.process(database, declaration)
    assert client.get("/v1/declarations", params={"status": "HELD"}).json()[0]["channel"] == "RED"
    assert client.post(url, json=body).json()["status"] == "SEIZED"
    assert client.post(url, json=body).status_code == 409


def test_bad_messages_go_to_the_dead_letter_queue_and_can_be_replayed(database, queues):
    unknown = f'{{"declaration_id": "{uuid4()}"}}'.encode()
    for body in (b"not json", b"[]", unknown):
        queues.basic_publish(broker.EXCHANGE, broker.ROUTING_KEY, body)
        consume_one(queues, database)
    queues.connection.sleep(1)
    assert depth(queues, broker.DEAD_QUEUE) == 3
    assert dlq.drain(queues, replay=False) == 3
    queues.connection.sleep(0.5)
    assert dlq.drain(queues, replay=True) == 3
    assert depth(queues, broker.QUEUE) == 3


def test_nothing_is_marked_as_published_when_the_broker_refuses(client, database, queues):
    submit(client)
    queues.queue_unbind(broker.QUEUE, broker.EXCHANGE, broker.ROUTING_KEY)
    with pytest.raises(pika.exceptions.UnroutableError):
        relay.publish_batch(database, queues)
    assert database.execute("SELECT count(*) FROM outbox WHERE published_at IS NULL").fetchone()[0] == 1


def test_requests_are_validated_and_authenticated(client):
    assert submit(client, items=[]).status_code == 422
    assert submit(client, surprise=1).status_code == 422
    assert submit(client, items=[SHOES | {"quantity": "1"}]).status_code == 422
    assert client.get("/v1/declarations", headers={"X-Api-Key": "wrong"}).status_code == 401
    assert client.get(f"/v1/declarations/{uuid4()}").status_code == 404


def test_overlapping_tariffs_are_impossible(database):
    with pytest.raises(psycopg.errors.ExclusionViolation):
        database.execute("INSERT INTO tariffs VALUES ('64', 100, '[2026-01-01,)')")


def test_report_rolls_over_calendar_days(client, database):
    for days in (0, 3, 10):
        declaration = submit(client).json()["id"]
        worker.process(database, declaration)
        database.execute("UPDATE declarations SET created_at = created_at - make_interval(days => %s) WHERE id = %s",
                         (days, declaration))
    rows = client.get("/v1/reports/daily").json()
    assert [row["taxes_7d_cents"] // row["taxes_cents"] for row in rows] == [2, 1, 1]


def test_an_edited_migration_is_refused(settings, tmp_path, monkeypatch):
    assert migrate.run(settings.database_url) == 0
    for source in migrate.config.MIGRATIONS.glob("*.sql"):
        (tmp_path / source.name).write_text(source.read_text(encoding="utf-8") + "\n-- edited", encoding="utf-8")
    monkeypatch.setattr(migrate.config, "MIGRATIONS", tmp_path)
    with pytest.raises(SystemExit, match="was changed"):
        migrate.run(settings.database_url)
