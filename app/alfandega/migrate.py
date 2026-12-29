"""Apply db/migrations in order. Safe to run from several pods at once."""

import hashlib
import logging
import re
import time

import psycopg

from . import config
from .telemetry import setup_logging

log = logging.getLogger("alfandega.migrate")
LOCK = 727_001


def discover() -> list[tuple[int, str, str, str]]:
    found = []
    for path in sorted(config.MIGRATIONS.glob("*.sql")):
        match = re.fullmatch(r"V(\d{3})__\w+\.sql", path.name)
        if not match:
            raise SystemExit(f"unexpected migration name: {path.name}")
        sql = path.read_text(encoding="utf-8")
        found.append((int(match[1]), path.name, sql, hashlib.sha256(sql.encode()).hexdigest()))
    versions = [version for version, *_ in found]
    if versions != list(range(1, len(versions) + 1)):
        raise SystemExit(f"migration versions must be 1..n without gaps, found {versions}")
    return found


def run(database_url: str) -> int:
    applied_now = 0
    with psycopg.connect(database_url, autocommit=True) as connection:
        connection.execute("SELECT pg_advisory_lock(%s)", (LOCK,))
        connection.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            "version integer PRIMARY KEY, name text NOT NULL, checksum char(64) NOT NULL, "
            "applied_at timestamptz NOT NULL DEFAULT now())"
        )
        applied = dict(connection.execute("SELECT version, checksum FROM schema_migrations").fetchall())
        for version, name, sql, checksum in discover():
            if version in applied:
                if applied[version] != checksum:
                    raise SystemExit(f"{name} was changed after it was applied; add a new migration instead")
                continue
            with connection.transaction():
                connection.execute(sql)
                connection.execute(
                    "INSERT INTO schema_migrations (version, name, checksum) VALUES (%s, %s, %s)",
                    (version, name, checksum),
                )
            applied_now += 1
            log.info("migration applied", extra={"migration": name})
    return applied_now


def main() -> None:
    setup_logging()
    url = config.Settings().database_url
    for attempt in range(30):
        try:
            log.info("schema is up to date", extra={"applied": run(url)})
            return
        except psycopg.OperationalError as error:
            log.warning("database not reachable yet", extra={"attempt": attempt + 1, "reason": str(error)})
            time.sleep(2)
    raise SystemExit("database not reachable")


if __name__ == "__main__":
    main()
