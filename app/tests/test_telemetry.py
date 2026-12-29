import json
import logging
import sys

from alfandega import config, telemetry


def test_logs_carry_the_datadog_tags_and_extra_fields():
    record = logging.makeLogRecord({"name": "x", "levelname": "INFO", "msg": "hello %s", "args": ("you",)})
    record.declaration_id = "42"
    entry = json.loads(telemetry.JsonFormatter().format(record))
    assert entry["message"] == "hello you"
    assert entry["declaration_id"] == "42"
    assert set(entry["dd"]) == {"env", "service", "version"}


def test_errors_use_the_standard_attributes():
    try:
        raise ValueError("broken")
    except ValueError:
        record = logging.LogRecord("x", logging.ERROR, "", 0, "failed", (), sys.exc_info())
    entry = json.loads(telemetry.JsonFormatter().format(record))
    assert entry["error"]["kind"] == "ValueError"
    assert "Traceback" in entry["error"]["stack"]


def test_settings_do_not_print_secrets():
    settings = config.Settings(database_url="hunter2", amqp_url="hunter2", api_key="hunter2", ca_file="")
    assert "hunter2" not in repr(settings)


def test_heartbeat_gets_old(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "HEARTBEAT", tmp_path / "beat")
    assert not telemetry.heartbeat_is_fresh()
    telemetry.beat()
    assert telemetry.heartbeat_is_fresh()
    assert not telemetry.heartbeat_is_fresh(max_age=-1)
