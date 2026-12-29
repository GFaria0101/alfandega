"""Liveness check for the processes without an HTTP port."""

from .telemetry import heartbeat_is_fresh

if __name__ == "__main__":
    raise SystemExit(0 if heartbeat_is_fresh() else 1)
