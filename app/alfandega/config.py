"""Settings read from the environment. A missing required value stops the process at start-up."""

import os
from dataclasses import dataclass, field
from pathlib import Path


def _required(name: str) -> str:
    value = os.environ.get(name, "")
    if not value:
        raise SystemExit(f"environment variable {name} is required")
    return value


@dataclass(frozen=True)
class Settings:
    database_url: str = field(default_factory=lambda: _required("DATABASE_URL"), repr=False)
    amqp_url: str = field(default_factory=lambda: os.environ.get("AMQP_URL", ""), repr=False)
    api_key: str = field(default_factory=lambda: os.environ.get("API_KEY", ""), repr=False)
    ca_file: str = field(default_factory=lambda: os.environ.get("CA_FILE", ""))


SERVICE = os.environ.get("DD_SERVICE", "alfandega")
ENVIRONMENT = os.environ.get("DD_ENV", "local")
VERSION = os.environ.get("DD_VERSION", "dev")
CONTRACT = Path(os.environ.get("CONTRACT_FILE", Path(__file__).parents[2] / "api" / "openapi.yaml"))
MIGRATIONS = Path(os.environ.get("MIGRATIONS_DIR", Path(__file__).parents[2] / "db" / "migrations"))
HEARTBEAT = Path(os.environ.get("HEARTBEAT_FILE", "/tmp/heartbeat"))  # noqa: S108 - private to the container
