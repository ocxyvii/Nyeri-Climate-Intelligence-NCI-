"""Shared PostgreSQL connection management for the NCI computation service.

One place owns the connection string, the pool and the health check so request
handlers and CLI stores cannot silently drift into per-request connections.

Rules enforced here:

* the DSN comes from ``NCI_DATABASE_URL`` (or ``DATABASE_URL`` for local tools);
* a missing or malformed DSN raises ``DatabaseConfigError`` with the variable
  name in the message and never echoes a password;
* every pool has bounded size, a connect timeout and a statement timeout;
* health results contain the endpoint and connection role, never credentials.

Set ``NCI_DB_POOL_MIN``, ``NCI_DB_POOL_MAX``, ``NCI_DB_TIMEOUT`` (seconds),
``NCI_DB_CONNECT_TIMEOUT`` (seconds) and ``NCI_DB_STATEMENT_TIMEOUT_MS`` to tune
the defaults. The Supabase Session pooler is the intended hosted endpoint; a
direct ``db.<ref>.supabase.co`` host is not resolvable on many networks.
"""

from __future__ import annotations

import atexit
import os
import re
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Dict, Iterator, Mapping, Optional

import psycopg
from psycopg import conninfo
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

__all__ = [
    "DatabaseConfig",
    "DatabaseConfigError",
    "close_all",
    "connection",
    "get_pool",
    "health",
    "open_pool",
    "pool_stats",
]


class DatabaseConfigError(RuntimeError):
    """Configuration is absent or cannot be used. The message is safe to log."""


def _int_env(env: Mapping[str, str], name: str, default: int, minimum: int = 0) -> int:
    raw = (env.get(name) or "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        raise DatabaseConfigError(f"{name} must be an integer, not {raw!r}.") from None
    if value < minimum:
        raise DatabaseConfigError(f"{name} must be at least {minimum}.")
    return value


def _float_env(env: Mapping[str, str], name: str, default: float, minimum: float = 0.1) -> float:
    raw = (env.get(name) or "").strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError:
        raise DatabaseConfigError(f"{name} must be a number, not {raw!r}.") from None
    if value < minimum:
        raise DatabaseConfigError(f"{name} must be at least {minimum}.")
    return value


@dataclass(frozen=True)
class DatabaseConfig:
    dsn: str
    pool_min: int = 1
    pool_max: int = 5
    pool_timeout: float = 5.0
    connect_timeout: int = 5
    statement_timeout_ms: int = 15_000

    @classmethod
    def from_env(cls, env: Optional[Mapping[str, str]] = None) -> "DatabaseConfig":
        values = os.environ if env is None else env
        dsn = (values.get("NCI_DATABASE_URL") or values.get("DATABASE_URL") or "").strip()
        if not dsn:
            raise DatabaseConfigError(
                "No database configured: set NCI_DATABASE_URL (or DATABASE_URL) to the "
                "Supabase Session pooler PostgreSQL URI, then restart the service."
            )
        return cls.from_dsn(dsn, env=values)

    @classmethod
    def from_dsn(cls, dsn: str, env: Optional[Mapping[str, str]] = None) -> "DatabaseConfig":
        values = os.environ if env is None else env
        dsn = (dsn or "").strip()
        if not dsn:
            raise DatabaseConfigError(
                "No database configured: set NCI_DATABASE_URL to the Supabase Session "
                "pooler PostgreSQL URI."
            )
        if dsn.startswith(("http://", "https://")):
            raise DatabaseConfigError(
                "NCI_DATABASE_URL looks like a Supabase project URL, not a PostgreSQL "
                "connection string. Use the Session pooler URI from Project Settings -> "
                "Database -> Connection string."
            )
        try:
            params = conninfo.conninfo_to_dict(dsn)
        except psycopg.ProgrammingError:
            raise DatabaseConfigError(
                "NCI_DATABASE_URL is not a valid PostgreSQL connection string."
            ) from None

        scheme_host = (params.get("host") or "").strip()
        if scheme_host.startswith("http://") or scheme_host.startswith("https://"):
            raise DatabaseConfigError(
                "NCI_DATABASE_URL looks like a Supabase project URL, not a PostgreSQL "
                "connection string. Use the Session pooler URI from Project Settings -> "
                "Database -> Connection string."
            )
        if not params.get("host"):
            raise DatabaseConfigError("NCI_DATABASE_URL has no host.")
        if not params.get("dbname"):
            raise DatabaseConfigError("NCI_DATABASE_URL has no database name.")

        pool_min = _int_env(values, "NCI_DB_POOL_MIN", 1, 0)
        pool_max = _int_env(values, "NCI_DB_POOL_MAX", 5, 1)
        if pool_min > pool_max:
            raise DatabaseConfigError("NCI_DB_POOL_MIN must not exceed NCI_DB_POOL_MAX.")

        return cls(
            dsn=dsn,
            pool_min=pool_min,
            pool_max=pool_max,
            pool_timeout=_float_env(values, "NCI_DB_TIMEOUT", 5.0),
            connect_timeout=_int_env(values, "NCI_DB_CONNECT_TIMEOUT", 5, 1),
            statement_timeout_ms=_int_env(
                values, "NCI_DB_STATEMENT_TIMEOUT_MS", 15_000, 1_000
            ),
        )

    @property
    def params(self) -> Dict[str, str]:
        return conninfo.conninfo_to_dict(self.dsn)

    def target(self) -> Dict[str, Any]:
        """Non-secret endpoint description suitable for health responses and logs."""
        params = self.params
        return {
            "host": params.get("host", ""),
            "port": int(params.get("port") or 5432),
            "database": params.get("dbname", ""),
            "sslmode": params.get("sslmode") or "prefer",
        }

    def redact(self, message: str) -> str:
        """Remove a password or userinfo block from an exception message."""
        text = str(message)
        password = self.params.get("password")
        if password:
            text = text.replace(password, "[redacted]")
        return re.sub(r"(postgres(?:ql)?://)[^@\s]+@", r"\1[redacted]@", text)


# Pools are keyed by their DSN so tests and CLI tools can use more than one
# database in a process without sharing a connection. The key never leaves this
# module and is never logged.
_pools: Dict[str, ConnectionPool] = {}
_pool_lock = threading.Lock()


def get_pool(dsn: Optional[str] = None) -> ConnectionPool:
    """Return (creating on first use) the pool for this connection string."""
    config = DatabaseConfig.from_env() if dsn is None else DatabaseConfig.from_dsn(dsn)
    with _pool_lock:
        pool = _pools.get(config.dsn)
        if pool is not None:
            return pool
        pool = ConnectionPool(
            conninfo=config.dsn,
            min_size=config.pool_min,
            max_size=config.pool_max,
            timeout=config.pool_timeout,
            max_idle=300,
            max_lifetime=1_800,
            open=True,
            name="nci",
            kwargs={
                "row_factory": dict_row,
                "connect_timeout": config.connect_timeout,
                "application_name": "nci-climate-api",
                "options": f"-c statement_timeout={config.statement_timeout_ms}",
            },
        )
        _pools[config.dsn] = pool
        return pool


def open_pool(dsn: Optional[str] = None) -> ConnectionPool:
    """Open the pool and verify it can hand out a connection."""
    config = DatabaseConfig.from_env() if dsn is None else DatabaseConfig.from_dsn(dsn)
    pool = get_pool(config.dsn)
    pool.wait(timeout=config.pool_timeout)
    return pool


@contextmanager
def connection(dsn: Optional[str] = None) -> Iterator[psycopg.Connection]:
    """Checked-out pooled connection.

    The pool commits on a clean exit and rolls back on an exception, so callers
    keep the existing ``with connection() as conn:`` transaction shape.
    """
    pool = get_pool(dsn)
    with pool.connection() as conn:
        yield conn


def pool_stats(dsn: Optional[str] = None) -> Dict[str, Any]:
    try:
        stats = get_pool(dsn).get_stats()
    except Exception as exc:  # pragma: no cover - only when configuration is broken
        return {"available": False, "error": type(exc).__name__}
    return {
        "available": True,
        "min": stats.get("pool_min"),
        "max": stats.get("pool_max"),
        "size": stats.get("pool_size"),
        "idle": stats.get("pool_available"),
        "waiting": stats.get("requests_waiting"),
    }


def close_all() -> None:
    """Close every pool. Safe to call more than once."""
    with _pool_lock:
        pools = list(_pools.values())
        _pools.clear()
    for pool in pools:
        try:
            pool.close()
        except Exception:
            pass


atexit.register(close_all)


def health(dsn: Optional[str] = None, *, check_postgis: bool = True) -> Dict[str, Any]:
    """Live database health. Never raises and never returns credentials."""
    started = time.perf_counter()
    try:
        config = DatabaseConfig.from_env() if dsn is None else DatabaseConfig.from_dsn(dsn)
    except DatabaseConfigError as exc:
        return {
            "status": "not_configured",
            "configured": False,
            "connected": False,
            "error": str(exc),
        }

    result: Dict[str, Any] = {
        "status": "unavailable",
        "configured": True,
        "connected": False,
        "target": config.target(),
    }
    try:
        pool = get_pool(config.dsn)
        with pool.connection(timeout=config.pool_timeout) as conn:
            row = conn.execute(
                "select current_database() as database, current_user as role_name, "
                "version() as server_version"
            ).fetchone()
            result["database"] = row["database"]
            result["server_version"] = " ".join(str(row["server_version"]).split()[:2])
            result["role"] = row["role_name"]

            if check_postgis:
                installed = conn.execute(
                    "select extversion from pg_extension where extname = 'postgis'"
                ).fetchone()
                available = conn.execute(
                    "select default_version from pg_available_extensions where name = 'postgis'"
                ).fetchone()
                result["postgis"] = {
                    "installed": installed is not None,
                    "version": installed["extversion"] if installed else None,
                    "available": available is not None,
                    "available_version": available["default_version"] if available else None,
                }
                if installed is None:
                    result["status"] = "degraded"
                    result["error"] = (
                        "PostGIS is not installed in this database. Enable the postgis "
                        "extension in Supabase (Database -> Extensions) or run the NCI "
                        "migration that creates it; spatial queries will fail until then."
                    )
                else:
                    result["status"] = "ok"
            else:
                result["status"] = "ok"
            result["connected"] = True
        result["pool"] = pool_stats(config.dsn)
    except Exception as exc:
        result["error"] = config.redact(str(exc))[:400] or type(exc).__name__
        result["error_type"] = type(exc).__name__
    result["latency_ms"] = round((time.perf_counter() - started) * 1000, 1)
    return result
