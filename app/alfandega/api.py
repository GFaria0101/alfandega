"""HTTP API. The contract is api/openapi.yaml; this module implements it."""

import hashlib
import hmac
import json
import logging
import time
from contextlib import asynccontextmanager
from enum import StrEnum
from typing import Annotated
from uuid import UUID, uuid4

import psycopg
import yaml
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool, PoolTimeout
from pydantic import BaseModel, ConfigDict, Field

from . import config
from .telemetry import setup_logging, statsd

log = logging.getLogger("alfandega.api")

COLUMNS = (
    "id, reference, origin_country, status, channel, value_cents, duty_cents, vat_cents, "
    "reasons, created_at, assessed_at"
)


class Status(StrEnum):
    RECEIVED = "RECEIVED"
    RELEASED = "RELEASED"
    HELD = "HELD"
    SEIZED = "SEIZED"


class Verdict(StrEnum):
    RELEASE = "RELEASE"
    SEIZE = "SEIZE"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Item(Strict):
    hs_code: str = Field(pattern=r"^[0-9]{6}$")
    description: str = Field(min_length=1, max_length=200)
    quantity: int = Field(ge=1, le=10_000)
    unit_value_cents: int = Field(ge=1, le=100_000_000)


class NewDeclaration(Strict):
    reference: str = Field(min_length=1, max_length=60)
    origin_country: str = Field(pattern=r"^[A-Z]{2}$")
    items: list[Item] = Field(min_length=1, max_length=50)


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Verdict
    note: str = Field(min_length=3, max_length=500)


def request_hash(body: NewDeclaration) -> str:
    return hashlib.sha256(json.dumps(body.model_dump(), sort_keys=True).encode()).hexdigest()


def require_key(request: Request, x_api_key: Annotated[str, Header()] = "") -> None:
    if not hmac.compare_digest(x_api_key.encode(), request.app.state.settings.api_key.encode()):
        raise HTTPException(401, "missing or unknown API key")


def create_app(settings: config.Settings | None = None) -> FastAPI:
    settings = settings or config.Settings()
    if not settings.api_key:
        raise SystemExit("environment variable API_KEY is required")
    pool = ConnectionPool(
        settings.database_url,
        min_size=1,
        max_size=10,
        timeout=3,
        open=False,
        check=ConnectionPool.check_connection,
        kwargs={"row_factory": dict_row},
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        pool.open()
        yield
        pool.close()

    app = FastAPI(title="Alfândega API", lifespan=lifespan, redoc_url=None)
    app.state.settings = settings
    contract = yaml.safe_load(config.CONTRACT.read_text(encoding="utf-8"))
    app.openapi = lambda: contract

    @app.middleware("http")
    async def observe(request: Request, call_next):
        started = time.perf_counter()
        code = 500
        try:
            response = await call_next(request)
            code = response.status_code
            return response
        finally:
            elapsed = time.perf_counter() - started
            route = getattr(request.scope.get("route"), "path", "unmatched")
            if route not in ("/healthz", "/readyz"):
                tags = [f"route:{route}", f"method:{request.method}", f"status:{code}"]
                statsd.increment("http.requests", tags=tags)
                statsd.distribution("http.duration", elapsed, tags=tags)
                log.info(
                    "request",
                    extra={"http": {"method": request.method, "route": route, "status_code": code},
                           "duration_ms": round(elapsed * 1000, 1)},
                )

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, error: RequestValidationError):
        problems = "; ".join(
            f"{'.'.join(str(part) for part in item['loc'])}: {item['msg']}" for item in error.errors()
        )
        return JSONResponse({"detail": problems}, 422)

    @app.exception_handler(psycopg.OperationalError)
    @app.exception_handler(PoolTimeout)
    async def unavailable(_: Request, error: Exception):
        log.error("database unavailable", extra={"reason": str(error)})
        return JSONResponse({"detail": "database unavailable"}, 503)

    @app.get("/healthz")
    def liveness():
        return {"status": "ok", "version": config.VERSION}

    @app.get("/readyz")
    def readiness():
        with pool.connection() as connection:
            connection.execute("SELECT 1")
        return {"status": "ok", "version": config.VERSION}

    secured = [Depends(require_key)]

    @app.post("/v1/declarations", status_code=202, dependencies=secured)
    def create(
        body: NewDeclaration,
        idempotency_key: Annotated[str, Header(min_length=8, max_length=100)],
    ):
        digest = request_hash(body)
        with pool.connection() as connection:
            row = connection.execute(
                f"INSERT INTO declarations "  # noqa: S608 - COLUMNS is a constant
                f"(id, idempotency_key, request_hash, reference, origin_country, value_cents) "
                f"VALUES (%s, %s, %s, %s, %s, %s) "
                f"ON CONFLICT (idempotency_key) DO NOTHING RETURNING {COLUMNS}",
                (uuid4(), idempotency_key, digest, body.reference, body.origin_country,
                 sum(item.quantity * item.unit_value_cents for item in body.items)),
            ).fetchone()
            if row is None:
                original = connection.execute(
                    f"SELECT request_hash, {COLUMNS} FROM declarations WHERE idempotency_key = %s",  # noqa: S608
                    (idempotency_key,),
                ).fetchone()
                if original.pop("request_hash") != digest:
                    raise HTTPException(409, "this Idempotency-Key was used with a different request")
                return original
            with connection.cursor() as cursor:
                cursor.executemany(
                    "INSERT INTO declaration_items VALUES (%s, %s, %s, %s, %s, %s)",
                    [(row["id"], position, item.hs_code, item.description, item.quantity,
                      item.unit_value_cents) for position, item in enumerate(body.items, 1)],
                )
            connection.execute(
                "INSERT INTO declaration_events (declaration_id, status) VALUES (%s, 'RECEIVED')", (row["id"],)
            )
            connection.execute("INSERT INTO outbox (declaration_id) VALUES (%s)", (row["id"],))
        statsd.increment("declarations.accepted")
        log.info("declaration accepted", extra={"declaration_id": row["id"]})
        return row

    @app.get("/v1/declarations", dependencies=secured)
    def newest(status: Status | None = None, limit: Annotated[int, Query(ge=1, le=100)] = 20):
        condition = "WHERE status = %(status)s" if status else ""
        with pool.connection() as connection:
            return connection.execute(
                f"SELECT {COLUMNS} FROM declarations {condition} "  # noqa: S608 - both are constants
                f"ORDER BY created_at DESC LIMIT %(limit)s",
                {"status": status, "limit": limit},
            ).fetchall()

    @app.get("/v1/declarations/{declaration_id}", dependencies=secured)
    def read(declaration_id: UUID):
        with pool.connection() as connection:
            row = connection.execute(
                f"SELECT {COLUMNS} FROM declarations WHERE id = %s", (declaration_id,)  # noqa: S608
            ).fetchone()
        if row is None:
            raise HTTPException(404, "declaration not found")
        return row

    @app.post("/v1/declarations/{declaration_id}/decision", dependencies=secured)
    def decide(declaration_id: UUID, body: Decision):
        status = "RELEASED" if body.decision is Verdict.RELEASE else "SEIZED"
        with pool.connection() as connection:
            # The condition on the status makes two simultaneous decisions impossible.
            row = connection.execute(
                f"UPDATE declarations SET status = %s "  # noqa: S608
                f"WHERE id = %s AND status = 'HELD' RETURNING {COLUMNS}",
                (status, declaration_id),
            ).fetchone()
            if row is None:
                exists = connection.execute("SELECT 1 FROM declarations WHERE id = %s", (declaration_id,))
                if exists.fetchone() is None:
                    raise HTTPException(404, "declaration not found")
                raise HTTPException(409, "only a held declaration can be decided")
            connection.execute(
                "INSERT INTO declaration_events (declaration_id, status, note) VALUES (%s, %s, %s)",
                (declaration_id, status, body.note),
            )
        statsd.increment("declarations.decided", tags=[f"result:{status.lower()}"])
        log.info("declaration decided", extra={"declaration_id": declaration_id, "result": status})
        return row

    @app.get("/v1/reports/daily", dependencies=secured)
    def daily():
        with pool.connection() as connection:
            return connection.execute("SELECT * FROM daily_figures ORDER BY day DESC LIMIT 30").fetchall()

    return app


def main() -> None:
    import uvicorn

    setup_logging()
    uvicorn.run(create_app(), host="0.0.0.0", port=8000, log_config=None)  # noqa: S104 - container


if __name__ == "__main__":
    main()
