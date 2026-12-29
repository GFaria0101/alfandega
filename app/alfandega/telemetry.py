"""JSON logs and DogStatsD metrics that share the Datadog env, service and version tags."""

import json
import logging
import os
import sys
import time
from datetime import UTC, datetime

from datadog.dogstatsd import DogStatsd

from . import config

_STANDARD = set(vars(logging.makeLogRecord({}))) | {"message", "asctime", "taskName", "color_message"}


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "status": record.levelname.lower(),
            "logger": record.name,
            "message": record.getMessage(),
            "dd": {"env": config.ENVIRONMENT, "service": config.SERVICE, "version": config.VERSION},
        }
        entry |= {key: value for key, value in vars(record).items() if key not in _STANDARD}
        if record.exc_info:
            kind, error, _ = record.exc_info
            entry["error"] = {
                "kind": kind.__name__,
                "message": str(error),
                "stack": self.formatException(record.exc_info),
            }
        return json.dumps(entry, default=str, ensure_ascii=False)


def setup_logging() -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"), handlers=[handler], force=True)
    # pika logs every connection step at INFO, and the API logs its own requests.
    logging.getLogger("pika").setLevel(logging.CRITICAL)
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)


# UDP: without an agent listening, metrics are simply dropped.
statsd = DogStatsd(
    host=os.environ.get("DD_AGENT_HOST") or "127.0.0.1",
    port=int(os.environ.get("DD_DOGSTATSD_PORT", "8125")),
    namespace="alfandega",
    constant_tags=[f"env:{config.ENVIRONMENT}", f"service:{config.SERVICE}", f"version:{config.VERSION}"],
    disable_telemetry=True,
)


def beat() -> None:
    config.HEARTBEAT.write_text(str(time.time()))


def heartbeat_is_fresh(max_age: float = 30) -> bool:
    try:
        return time.time() - float(config.HEARTBEAT.read_text()) < max_age
    except (OSError, ValueError):
        return False
