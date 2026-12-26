from __future__ import annotations

import asyncio
import hashlib
import logging
import sqlite3
import time
from abc import ABC, abstractmethod
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.db.schema_meta import DEMO_SCHEMA_MAP
from app.security.sql_validator import TENANT_PARAM_NAME

_logger = logging.getLogger("sentinelsql.adapters")

# Safe SQLite engine-level function allowlist for set_authorizer (defense-in-depth!)
_SQLITE_SAFE_FUNCTIONS: frozenset[str] = frozenset(
    {
        "count", "sum", "total", "avg", "min", "max", "group_concat",
        "round", "abs", "coalesce", "ifnull", "nullif", "iif",
        "lower", "upper", "length", "trim", "ltrim", "rtrim", "substr",
        "substring", "instr", "replace", "like", "glob", "typeof",
        "date", "time", "datetime", "julianday", "strftime", "unixepoch",
        "row_number", "rank", "dense_rank", "ntile", "percent_rank",
        "cume_dist", "first_value", "last_value", "nth_value", "lag", "lead",
        "power", "pow", "sqrt", "ceil", "ceiling", "floor", "mod",
    }
)

_SQLITE_BLOCKED_TABLES: frozenset[str] = frozenset(
    {
        "sqlite_master",
        "sqlite_schema",
        "sqlite_temp_master",
        "sqlite_temp_schema",
        "sqlite_sequence",
        "sqlite_stat1",
        "sqlite_stat2",
        "sqlite_stat3",
        "sqlite_stat4",
    }
)


@dataclass(slots=True)
class QueryExecutionResult:
    columns: list[str]
    column_types: list[str]
    rows: list[list[Any]]
    row_count: int
    truncated: bool
    execution_ms: float
    explain_plan: list[str]


class DatabaseExecutionError(RuntimeError):
    """Sanitized database execution error without secrets/DSNs."""


def _infer_column_type(values: list[Any]) -> str:
    for v in values:
        if v is None:
            continue
        if isinstance(v, bool):
            return "boolean"
        if isinstance(v, (int, float)):
            return "number"
        if isinstance(v, str) and len(v) >= 7 and v[4:5] == "-" and v[:4].isdigit():
            return "date"
        return "string"
    return "string"


def _sqlite_authorizer(
    action_code: int,
    arg1: str | None,
    arg2: str | None,
    db_name: str | None,
    trigger_or_view: str | None,
) -> int:
    """Strict SQLite authorizer allowing ONLY SELECT, safe table READs, and safe functions."""
    if action_code == sqlite3.SQLITE_SELECT:
        return sqlite3.SQLITE_OK
    if action_code == sqlite3.SQLITE_READ:
        table = (arg1 or "").lower()
        if table in _SQLITE_BLOCKED_TABLES:
            return sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK
    if action_code == sqlite3.SQLITE_FUNCTION:
        fn = (arg2 or "").lower()
        if fn in _SQLITE_SAFE_FUNCTIONS:
            return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY
    # Deny ALL writes, DDL, PRAGMA, ATTACH, DETACH, TRANSACTION, RECURSIVE tricks, etc.
    return sqlite3.SQLITE_DENY


def _make_sqlite_ro_uri(db_path: Path) -> str:
    posix = db_path.resolve().as_posix()
    encoded = quote(posix, safe="/:")
    return f"file:{encoded}?mode=ro&uri=true"


class DatabaseAdapter(ABC):
    """Abstract read-only database execution & introspection adapter."""

    dialect: str = "sqlite"

    @abstractmethod
    async def execute_readonly(
        self,
        sql: str,
        *,
        tenant_id: str,
        max_rows: int = 500,
        timeout_seconds: float = 5.0,
    ) -> QueryExecutionResult: ...

    @abstractmethod
    async def explain_plan(
        self,
        sql: str,
        *,
        tenant_id: str,
        timeout_seconds: float = 3.0,
    ) -> list[str]: ...

    @abstractmethod
    async def get_row_counts(self, tenant_id: str) -> dict[str, int]: ...

    @abstractmethod
    async def ping(self) -> bool: ...

    async def close(self) -> None:
        """Dispose underlying pooled resources if any."""
        return None


class SQLiteReadOnlyAdapter(DatabaseAdapter):
    """Hardened SQLite adapter: mode=ro URI + PRAGMA query_only + set_authorizer + deadline handler."""

    dialect = "sqlite"

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path.resolve()

    def _open_readonly(self, timeout_seconds: float) -> tuple[sqlite3.Connection, float]:
        if not self._db_path.exists():
            raise DatabaseExecutionError("Demo SQLite database file is unavailable.")
        uri = _make_sqlite_ro_uri(self._db_path)
        conn = sqlite3.connect(uri, uri=True, timeout=timeout_seconds, check_same_thread=False)
        # Set query_only BEFORE installing strict authorizer (authorizer blocks PRAGMA!)
        conn.execute("PRAGMA query_only = ON")
        deadline = time.monotonic() + timeout_seconds

        def _progress() -> int:
            return 1 if time.monotonic() > deadline else 0

        conn.set_progress_handler(_progress, 1000)
        conn.set_authorizer(_sqlite_authorizer)
        return conn, deadline

    def _run_sync(
        self,
        sql: str,
        tenant_id: str,
        max_rows: int,
        timeout_seconds: float,
    ) -> QueryExecutionResult:
        start = time.perf_counter()
        conn, _ = self._open_readonly(timeout_seconds)
        try:
            params = {TENANT_PARAM_NAME: tenant_id}
            cur = conn.execute(sql, params)
            columns = [desc[0] for desc in (cur.description or ())]
            fetched = cur.fetchmany(max_rows + 1)
            truncated = len(fetched) > max_rows
            rows_raw = fetched[:max_rows]
            rows = [list(r) for r in rows_raw]
            col_types = [
                _infer_column_type([r[i] for r in rows[:25]]) for i in range(len(columns))
            ]
            exec_ms = round((time.perf_counter() - start) * 1000, 2)
            return QueryExecutionResult(
                columns=columns,
                column_types=col_types,
                rows=rows,
                row_count=len(rows),
                truncated=truncated,
                execution_ms=exec_ms,
                explain_plan=[],
            )
        except sqlite3.OperationalError as exc:
            msg = str(exc).lower()
            if "interrupted" in msg:
                raise DatabaseExecutionError("Query exceeded execution timeout.") from exc
            if "not authorized" in msg or "prohibited" in msg:
                raise DatabaseExecutionError("Query blocked by SQLite read-only authorizer.") from exc
            if "readonly" in msg:
                raise DatabaseExecutionError("Database connection is strictly read-only.") from exc
            _logger.warning("SQLite operational error: %s", exc)
            raise DatabaseExecutionError("Query execution failed.") from exc
        except sqlite3.DatabaseError as exc:
            _logger.warning("SQLite database guard error: %s", exc)
            raise DatabaseExecutionError("Database guard rejected query.") from exc
        finally:
            conn.close()

    def _explain_sync(self, sql: str, tenant_id: str, timeout_seconds: float) -> list[str]:
        """Run EXPLAIN QUERY PLAN on mode=ro + query_only connection (no writes ever possible)."""
        if not self._db_path.exists():
            return []
        uri = _make_sqlite_ro_uri(self._db_path)
        conn = sqlite3.connect(uri, uri=True, timeout=timeout_seconds, check_same_thread=False)
        try:
            conn.execute("PRAGMA query_only = ON")
            deadline = time.monotonic() + timeout_seconds

            def _progress() -> int:
                return 1 if time.monotonic() > deadline else 0

            conn.set_progress_handler(_progress, 1000)

            # Authorizer allowing EXPLAIN only on SELECT queries in addition to SELECT/READ/safe funcs
            def _explain_auth(code: int, a1: str | None, a2: str | None, db: str | None, trig: str | None) -> int:
                if code == sqlite3.SQLITE_SELECT:
                    return sqlite3.SQLITE_OK
                if code == sqlite3.SQLITE_READ:
                    return sqlite3.SQLITE_DENY if (a1 or "").lower() in _SQLITE_BLOCKED_TABLES else sqlite3.SQLITE_OK
                if code == sqlite3.SQLITE_FUNCTION:
                    return sqlite3.SQLITE_OK if (a2 or "").lower() in _SQLITE_SAFE_FUNCTIONS else sqlite3.SQLITE_DENY
                return sqlite3.SQLITE_DENY

            conn.set_authorizer(_explain_auth)
            cur = conn.execute(f"EXPLAIN QUERY PLAN {sql}", {TENANT_PARAM_NAME: tenant_id})
            return [str(row[-1]) for row in cur.fetchall()]
        except sqlite3.DatabaseError:
            return []
        finally:
            conn.close()

    async def execute_readonly(
        self,
        sql: str,
        *,
        tenant_id: str,
        max_rows: int = 500,
        timeout_seconds: float = 5.0,
    ) -> QueryExecutionResult:
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(self._run_sync, sql, tenant_id, max_rows, timeout_seconds),
                timeout=timeout_seconds + 0.5,
            )
        except TimeoutError as exc:
            raise DatabaseExecutionError("Query exceeded execution timeout.") from exc

    async def explain_plan(
        self,
        sql: str,
        *,
        tenant_id: str,
        timeout_seconds: float = 3.0,
    ) -> list[str]:
        return await asyncio.to_thread(self._explain_sync, sql, tenant_id, timeout_seconds)

    async def get_row_counts(self, tenant_id: str) -> dict[str, int]:
        def _count_sync() -> dict[str, int]:
            conn, _ = self._open_readonly(3.0)
            try:
                counts: dict[str, int] = {}
                for tbl in DEMO_SCHEMA_MAP:
                    row = conn.execute(
                        f"SELECT COUNT(*) FROM {tbl} WHERE tenant_id = :t",
                        {"t": tenant_id},
                    ).fetchone()
                    counts[tbl] = int(row[0]) if row else 0
                return counts
            finally:
                conn.close()

        return await asyncio.to_thread(_count_sync)

    async def ping(self) -> bool:
        try:
            res = await self.execute_readonly("SELECT 1 AS ok", tenant_id="", max_rows=1, timeout_seconds=2.0)
            return res.row_count == 1
        except Exception:
            return False


class PostgreSQLReadOnlyAdapter(DatabaseAdapter):
    """Read-only PostgreSQL adapter via SQLAlchemy asyncpg + RLS session variable."""

    dialect = "postgres"

    def __init__(self, dsn: str) -> None:
        normalized = dsn
        if normalized.startswith("postgres://"):
            normalized = "postgresql+asyncpg://" + normalized[len("postgres://") :]
        elif normalized.startswith("postgresql://"):
            normalized = "postgresql+asyncpg://" + normalized[len("postgresql://") :]
        self._engine = create_async_engine(normalized, pool_pre_ping=True, pool_size=3, max_overflow=2)

    async def close(self) -> None:
        await self._engine.dispose()

    async def execute_readonly(
        self,
        sql: str,
        *,
        tenant_id: str,
        max_rows: int = 500,
        timeout_seconds: float = 5.0,
    ) -> QueryExecutionResult:
        start = time.perf_counter()
        timeout_ms = max(200, int(timeout_seconds * 1000))
        try:
            async with self._engine.connect() as conn, conn.begin():
                await conn.execute(text("SET LOCAL TRANSACTION READ ONLY"))
                await conn.execute(text(f"SET LOCAL statement_timeout = {timeout_ms}"))
                await conn.execute(
                    text("SELECT set_config('app.tenant_id', :tid, true)"),
                    {"tid": tenant_id},
                )
                res = await conn.execute(text(sql), {TENANT_PARAM_NAME: tenant_id})
                columns = list(res.keys())
                fetched = res.fetchmany(max_rows + 1)
                truncated = len(fetched) > max_rows
                rows = [list(r) for r in fetched[:max_rows]]
                col_types = [
                    _infer_column_type([r[i] for r in rows[:25]]) for i in range(len(columns))
                ]
                exec_ms = round((time.perf_counter() - start) * 1000, 2)
                return QueryExecutionResult(
                    columns=columns,
                    column_types=col_types,
                    rows=rows,
                    row_count=len(rows),
                    truncated=truncated,
                    execution_ms=exec_ms,
                    explain_plan=[],
                )
        except Exception as exc:
            raise DatabaseExecutionError(f"PostgreSQL read-only execution failed: {type(exc).__name__}") from exc

    async def explain_plan(self, sql: str, *, tenant_id: str, timeout_seconds: float = 3.0) -> list[str]:
        try:
            res = await self.execute_readonly(f"EXPLAIN {sql}", tenant_id=tenant_id, max_rows=50, timeout_seconds=timeout_seconds)
            return [str(r[0]) for r in res.rows]
        except Exception:
            return []

    async def get_row_counts(self, tenant_id: str) -> dict[str, int]:
        counts: dict[str, int] = {}
        for tbl in DEMO_SCHEMA_MAP:
            try:
                res = await self.execute_readonly(
                    f"SELECT COUNT(*) FROM {tbl} WHERE tenant_id = :{TENANT_PARAM_NAME}",
                    tenant_id=tenant_id,
                    max_rows=1,
                )
                counts[tbl] = int(res.rows[0][0]) if res.rows else 0
            except Exception:
                counts[tbl] = 0
        return counts

    async def ping(self) -> bool:
        try:
            res = await self.execute_readonly("SELECT 1 AS ok", tenant_id="", max_rows=1, timeout_seconds=3.0)
            return res.row_count == 1
        except Exception:
            return False


class MySQLReadOnlyAdapter(DatabaseAdapter):
    """Read-only MySQL adapter via SQLAlchemy aiomysql."""

    dialect = "mysql"

    def __init__(self, dsn: str) -> None:
        normalized = (
            "mysql+aiomysql://" + dsn[len("mysql://") :] if dsn.startswith("mysql://") else dsn
        )
        self._engine = create_async_engine(normalized, pool_pre_ping=True, pool_size=3, max_overflow=2)

    async def close(self) -> None:
        await self._engine.dispose()

    async def execute_readonly(
        self,
        sql: str,
        *,
        tenant_id: str,
        max_rows: int = 500,
        timeout_seconds: float = 5.0,
    ) -> QueryExecutionResult:
        start = time.perf_counter()
        timeout_ms = max(200, int(timeout_seconds * 1000))
        try:
            async with self._engine.connect() as conn:
                await conn.execute(text("SET SESSION TRANSACTION READ ONLY"))
                await conn.execute(text(f"SET SESSION MAX_EXECUTION_TIME = {timeout_ms}"))
                res = await conn.execute(text(sql), {TENANT_PARAM_NAME: tenant_id})
                columns = list(res.keys())
                fetched = res.fetchmany(max_rows + 1)
                truncated = len(fetched) > max_rows
                rows = [list(r) for r in fetched[:max_rows]]
                col_types = [
                    _infer_column_type([r[i] for r in rows[:25]]) for i in range(len(columns))
                ]
                exec_ms = round((time.perf_counter() - start) * 1000, 2)
                return QueryExecutionResult(
                    columns=columns,
                    column_types=col_types,
                    rows=rows,
                    row_count=len(rows),
                    truncated=truncated,
                    execution_ms=exec_ms,
                    explain_plan=[],
                )
        except Exception as exc:
            raise DatabaseExecutionError(f"MySQL read-only execution failed: {type(exc).__name__}") from exc

    async def explain_plan(self, sql: str, *, tenant_id: str, timeout_seconds: float = 3.0) -> list[str]:
        try:
            res = await self.execute_readonly(f"EXPLAIN {sql}", tenant_id=tenant_id, max_rows=50, timeout_seconds=timeout_seconds)
            return [" | ".join(str(c) for c in r) for r in res.rows]
        except Exception:
            return []

    async def get_row_counts(self, tenant_id: str) -> dict[str, int]:
        counts: dict[str, int] = {}
        for tbl in DEMO_SCHEMA_MAP:
            try:
                res = await self.execute_readonly(
                    f"SELECT COUNT(*) FROM {tbl} WHERE tenant_id = :{TENANT_PARAM_NAME}",
                    tenant_id=tenant_id,
                    max_rows=1,
                )
                counts[tbl] = int(res.rows[0][0]) if res.rows else 0
            except Exception:
                counts[tbl] = 0
        return counts

    async def ping(self) -> bool:
        try:
            res = await self.execute_readonly("SELECT 1 AS ok", tenant_id="", max_rows=1, timeout_seconds=3.0)
            return res.row_count == 1
        except Exception:
            return False


def create_adapter(engine: str, *, dsn: str | None = None, demo_db_path: Path | None = None) -> DatabaseAdapter:
    eng = engine.lower()
    if eng == "sqlite":
        if demo_db_path is None:
            raise ValueError("demo_db_path is required for SQLite adapter.")
        return SQLiteReadOnlyAdapter(demo_db_path)
    if eng in {"postgresql", "postgres"}:
        if not dsn:
            raise ValueError("DSN is required for PostgreSQL adapter.")
        return PostgreSQLReadOnlyAdapter(dsn)
    if eng == "mysql":
        if not dsn:
            raise ValueError("DSN is required for MySQL adapter.")
        return MySQLReadOnlyAdapter(dsn)
    raise ValueError(f"Unsupported database engine: {engine}")


class AdapterCache:
    """LRU cache for custom AsyncEngine-backed adapters keyed by (connection_id, dsn_sha256)."""

    def __init__(self, max_size: int = 16) -> None:
        self._max_size = max(1, max_size)
        self._entries: OrderedDict[tuple[str, str], DatabaseAdapter] = OrderedDict()
        self._lock = asyncio.Lock()

    async def get_or_create(self, connection_id: str, engine: str, dsn: str) -> DatabaseAdapter:
        dsn_hash = hashlib.sha256(dsn.encode("utf-8")).hexdigest()
        key = (connection_id, dsn_hash)
        evicted: list[DatabaseAdapter] = []
        async with self._lock:
            existing = self._entries.get(key)
            if existing is not None:
                self._entries.move_to_end(key)
                return existing
            # Drop stale DSN entries for the same connection_id
            stale_keys = [k for k in self._entries if k[0] == connection_id]
            for sk in stale_keys:
                evicted.append(self._entries.pop(sk))
            while len(self._entries) >= self._max_size:
                _, old_adapter = self._entries.popitem(last=False)
                evicted.append(old_adapter)
            adapter = create_adapter(engine, dsn=dsn)
            self._entries[key] = adapter
        for old in evicted:
            await old.close()
        return adapter

    async def evict_connection(self, connection_id: str) -> None:
        evicted: list[DatabaseAdapter] = []
        async with self._lock:
            stale_keys = [k for k in self._entries if k[0] == connection_id]
            for sk in stale_keys:
                evicted.append(self._entries.pop(sk))
        for old in evicted:
            await old.close()

    async def close_all(self) -> None:
        async with self._lock:
            adapters = list(self._entries.values())
            self._entries.clear()
        for adapter in adapters:
            await adapter.close()
