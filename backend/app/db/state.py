from __future__ import annotations

import json
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import aiosqlite


def _utc_now() -> str:
    return datetime.now(tz=UTC).isoformat()


class StateStore:
    """Async repository over the App State SQLite database."""

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path

    async def ping(self) -> bool:
        async with aiosqlite.connect(str(self._db_path)) as db:
            cur = await db.execute("SELECT 1")
            row = await cur.fetchone()
            return bool(row and row[0] == 1)

    # --- Users ---

    async def get_user_by_email(self, email: str) -> dict[str, Any] | None:
        async with aiosqlite.connect(str(self._db_path)) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute(
                "SELECT * FROM users WHERE lower(email) = lower(?)", (email.strip(),)
            )
            row = await cur.fetchone()
            return dict(row) if row else None

    async def get_user_by_id(self, user_id: str) -> dict[str, Any] | None:
        async with aiosqlite.connect(str(self._db_path)) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute("SELECT * FROM users WHERE id = ?", (user_id,))
            row = await cur.fetchone()
            return dict(row) if row else None

    async def get_demo_user(self, role: str, tenant_id: str) -> dict[str, Any] | None:
        async with aiosqlite.connect(str(self._db_path)) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute(
                "SELECT * FROM users WHERE is_demo = 1 AND lower(role) = lower(?) AND lower(tenant_id) = lower(?)",
                (role.strip(), tenant_id.strip()),
            )
            row = await cur.fetchone()
            return dict(row) if row else None

    async def list_demo_accounts(self) -> list[dict[str, Any]]:
        async with aiosqlite.connect(str(self._db_path)) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute(
                "SELECT id, email, name, role, tenant_id, tenant_name FROM users WHERE is_demo = 1 ORDER BY tenant_id, role"
            )
            rows = await cur.fetchall()
            return [dict(r) for r in rows]

    # --- JWT Revocation ---

    async def revoke_token(self, jti: str, expires_at: int) -> None:
        now_ts = int(time.time())
        async with aiosqlite.connect(str(self._db_path)) as db:
            await db.execute(
                "INSERT OR REPLACE INTO revoked_tokens (jti, expires_at, revoked_at) VALUES (?, ?, ?)",
                (jti, expires_at, _utc_now()),
            )
            await db.execute("DELETE FROM revoked_tokens WHERE expires_at < ?", (now_ts,))
            await db.commit()

    async def is_token_revoked(self, jti: str) -> bool:
        async with aiosqlite.connect(str(self._db_path)) as db:
            cur = await db.execute("SELECT 1 FROM revoked_tokens WHERE jti = ?", (jti,))
            return (await cur.fetchone()) is not None

    # --- Connections ---

    async def list_connections(self, tenant_id: str) -> list[dict[str, Any]]:
        async with aiosqlite.connect(str(self._db_path)) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute(
                """SELECT id, tenant_id, name, engine, host_display, database_name,
                          is_demo, is_read_only, status, created_by, created_at
                   FROM db_connections WHERE tenant_id = ? ORDER BY is_demo DESC, created_at DESC""",
                (tenant_id,),
            )
            return [dict(r) for r in await cur.fetchall()]

    async def get_connection(self, connection_id: str, tenant_id: str) -> dict[str, Any] | None:
        async with aiosqlite.connect(str(self._db_path)) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute(
                "SELECT * FROM db_connections WHERE id = ? AND tenant_id = ?",
                (connection_id, tenant_id),
            )
            row = await cur.fetchone()
            return dict(row) if row else None

    async def create_connection(
        self,
        *,
        tenant_id: str,
        name: str,
        engine: str,
        host_display: str,
        database_name: str,
        encrypted_dsn: str,
        created_by: str,
    ) -> dict[str, Any]:
        conn_id = f"conn_{uuid.uuid4().hex[:12]}"
        created_at = _utc_now()
        async with aiosqlite.connect(str(self._db_path)) as db:
            await db.execute(
                """INSERT INTO db_connections
                   (id, tenant_id, name, engine, host_display, database_name, encrypted_dsn,
                    is_demo, is_read_only, status, created_by, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, 0, 1, 'configured', ?, ?)""",
                (
                    conn_id,
                    tenant_id,
                    name,
                    engine,
                    host_display,
                    database_name,
                    encrypted_dsn,
                    created_by,
                    created_at,
                ),
            )
            await db.commit()
        return {
            "id": conn_id,
            "tenant_id": tenant_id,
            "name": name,
            "engine": engine,
            "host_display": host_display,
            "database_name": database_name,
            "is_demo": False,
            "is_read_only": True,
            "status": "configured",
            "created_by": created_by,
            "created_at": created_at,
        }

    async def delete_connection(self, connection_id: str, tenant_id: str) -> str:
        """Delete a non-demo connection. Returns 'deleted' | 'demo_protected' | 'not_found'."""
        async with aiosqlite.connect(str(self._db_path)) as db:
            cur = await db.execute(
                "SELECT is_demo FROM db_connections WHERE id = ? AND tenant_id = ?",
                (connection_id, tenant_id),
            )
            row = await cur.fetchone()
            if row is None:
                return "not_found"
            if row[0]:
                return "demo_protected"
            await db.execute(
                "DELETE FROM db_connections WHERE id = ? AND tenant_id = ?",
                (connection_id, tenant_id),
            )
            await db.commit()
            return "deleted"

    async def update_connection_status(self, connection_id: str, tenant_id: str, status: str) -> None:
        async with aiosqlite.connect(str(self._db_path)) as db:
            await db.execute(
                "UPDATE db_connections SET status = ? WHERE id = ? AND tenant_id = ?",
                (status, connection_id, tenant_id),
            )
            await db.commit()

    # --- Query History ---

    async def save_history(self, record: dict[str, Any]) -> None:
        async with aiosqlite.connect(str(self._db_path)) as db:
            await db.execute(
                """INSERT INTO query_history
                   (id, tenant_id, user_id, user_role, connection_id, question, status,
                    provider, model, is_live_llm, generated_sql, rewritten_sql,
                    row_count, execution_ms, total_ms, prompt_tokens, completion_tokens,
                    estimated_cost_usd, cache_hit, cost_level, cost_score, result_json, created_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    record["id"],
                    record["tenant_id"],
                    record["user_id"],
                    record["user_role"],
                    record["connection_id"],
                    record["question"],
                    record["status"],
                    record["provider"],
                    record["model"],
                    1 if record["is_live_llm"] else 0,
                    record.get("generated_sql"),
                    record.get("rewritten_sql"),
                    record.get("row_count", 0),
                    record.get("execution_ms", 0.0),
                    record.get("total_ms", 0.0),
                    record.get("prompt_tokens", 0),
                    record.get("completion_tokens", 0),
                    record.get("estimated_cost_usd", 0.0),
                    1 if record.get("cache_hit") else 0,
                    record.get("cost_level"),
                    record.get("cost_score"),
                    json.dumps(record["result"], default=str),
                    record.get("created_at") or _utc_now(),
                ),
            )
            await db.commit()

    async def list_history(
        self,
        *,
        tenant_id: str,
        user_id: str,
        is_admin: bool,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        async with aiosqlite.connect(str(self._db_path)) as db:
            db.row_factory = aiosqlite.Row
            if is_admin:
                cur = await db.execute(
                    """SELECT id, tenant_id, user_id, user_role, connection_id, question, status,
                              provider, model, is_live_llm, generated_sql, row_count, execution_ms,
                              total_ms, prompt_tokens, completion_tokens, estimated_cost_usd,
                              cache_hit, cost_level, cost_score, created_at
                       FROM query_history WHERE tenant_id = ? ORDER BY created_at DESC LIMIT ?""",
                    (tenant_id, min(limit, 200)),
                )
            else:
                cur = await db.execute(
                    """SELECT id, tenant_id, user_id, user_role, connection_id, question, status,
                              provider, model, is_live_llm, generated_sql, row_count, execution_ms,
                              total_ms, prompt_tokens, completion_tokens, estimated_cost_usd,
                              cache_hit, cost_level, cost_score, created_at
                       FROM query_history WHERE tenant_id = ? AND user_id = ?
                       ORDER BY created_at DESC LIMIT ?""",
                    (tenant_id, user_id, min(limit, 200)),
                )
            rows = await cur.fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["is_live_llm"] = bool(d["is_live_llm"])
                d["cache_hit"] = bool(d["cache_hit"])
                out.append(d)
            return out

    async def get_history_item(
        self,
        *,
        history_id: str,
        tenant_id: str,
        user_id: str,
        is_admin: bool,
    ) -> dict[str, Any] | None:
        async with aiosqlite.connect(str(self._db_path)) as db:
            db.row_factory = aiosqlite.Row
            if is_admin:
                cur = await db.execute(
                    "SELECT * FROM query_history WHERE id = ? AND tenant_id = ?",
                    (history_id, tenant_id),
                )
            else:
                cur = await db.execute(
                    "SELECT * FROM query_history WHERE id = ? AND tenant_id = ? AND user_id = ?",
                    (history_id, tenant_id, user_id),
                )
            row = await cur.fetchone()
            if not row:
                return None
            data = dict(row)
            data["is_live_llm"] = bool(data["is_live_llm"])
            data["cache_hit"] = bool(data["cache_hit"])
            data["result"] = json.loads(data.pop("result_json"))
            return data

    # --- Saved Queries ---

    async def list_saved_queries(self, tenant_id: str, user_id: str) -> list[dict[str, Any]]:
        async with aiosqlite.connect(str(self._db_path)) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute(
                """SELECT id, tenant_id, user_id, title, question, sql_text, tags_json, created_at
                   FROM saved_queries WHERE tenant_id = ? AND user_id = ?
                   ORDER BY created_at DESC""",
                (tenant_id, user_id),
            )
            out = []
            for r in await cur.fetchall():
                d = dict(r)
                d["tags"] = json.loads(d.pop("tags_json"))
                out.append(d)
            return out

    async def create_saved_query(
        self,
        *,
        tenant_id: str,
        user_id: str,
        title: str,
        question: str,
        sql_text: str,
        tags: list[str],
    ) -> dict[str, Any]:
        sid = f"sq_{uuid.uuid4().hex[:12]}"
        created_at = _utc_now()
        async with aiosqlite.connect(str(self._db_path)) as db:
            await db.execute(
                """INSERT INTO saved_queries (id, tenant_id, user_id, title, question, sql_text, tags_json, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (sid, tenant_id, user_id, title, question, sql_text, json.dumps(tags), created_at),
            )
            await db.commit()
        return {
            "id": sid,
            "tenant_id": tenant_id,
            "user_id": user_id,
            "title": title,
            "question": question,
            "sql_text": sql_text,
            "tags": tags,
            "created_at": created_at,
        }

    async def delete_saved_query(self, saved_id: str, tenant_id: str, user_id: str) -> bool:
        async with aiosqlite.connect(str(self._db_path)) as db:
            cur = await db.execute(
                "DELETE FROM saved_queries WHERE id = ? AND tenant_id = ? AND user_id = ?",
                (saved_id, tenant_id, user_id),
            )
            await db.commit()
            return cur.rowcount > 0

    # --- Security Audit Log ---

    async def log_audit(
        self,
        *,
        tenant_id: str,
        event_type: str,
        severity: str,
        action: str,
        outcome: str,
        reason: str,
        user_id: str | None = None,
        user_email: str | None = None,
        user_role: str | None = None,
        signals: list[str] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        async with aiosqlite.connect(str(self._db_path)) as db:
            await db.execute(
                """INSERT INTO security_audit_events
                   (id, tenant_id, user_id, user_email, user_role, event_type, severity,
                    action, outcome, reason, signals_json, metadata_json, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    f"aud_{uuid.uuid4().hex[:12]}",
                    tenant_id,
                    user_id,
                    user_email,
                    user_role,
                    event_type,
                    severity,
                    action,
                    outcome,
                    reason[:500],
                    json.dumps(signals or []),
                    json.dumps(metadata or {}, default=str),
                    _utc_now(),
                ),
            )
            await db.commit()

    async def list_audit_events(
        self,
        *,
        tenant_id: str,
        user_id: str,
        scope: str,
        severity: str | None = None,
        outcome: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        clauses = ["tenant_id = ?"]
        params: list[Any] = [tenant_id]
        if scope != "tenant":
            clauses.append("user_id = ?")
            params.append(user_id)
        if severity:
            clauses.append("severity = ?")
            params.append(severity)
        if outcome:
            clauses.append("outcome = ?")
            params.append(outcome)
        params.append(min(limit, 300))

        sql = (
            "SELECT id, tenant_id, user_id, user_email, user_role, event_type, severity, "
            "action, outcome, reason, signals_json, metadata_json, created_at "
            f"FROM security_audit_events WHERE {' AND '.join(clauses)} "
            "ORDER BY created_at DESC LIMIT ?"
        )
        async with aiosqlite.connect(str(self._db_path)) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute(sql, tuple(params))
            out = []
            for r in await cur.fetchall():
                d = dict(r)
                d["signals"] = json.loads(d.pop("signals_json"))
                d["metadata"] = json.loads(d.pop("metadata_json"))
                out.append(d)
            return out

    # --- Usage Metrics ---

    async def record_metric(
        self,
        *,
        tenant_id: str,
        user_id: str,
        provider: str,
        model: str,
        prompt_tokens: int,
        completion_tokens: int,
        estimated_cost_usd: float,
        latency_ms: float,
        cache_hit: bool,
        status: str,
    ) -> None:
        async with aiosqlite.connect(str(self._db_path)) as db:
            await db.execute(
                """INSERT INTO usage_metrics
                   (id, tenant_id, user_id, provider, model, prompt_tokens, completion_tokens,
                    estimated_cost_usd, latency_ms, cache_hit, status, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    f"met_{uuid.uuid4().hex[:12]}",
                    tenant_id,
                    user_id,
                    provider,
                    model,
                    prompt_tokens,
                    completion_tokens,
                    estimated_cost_usd,
                    latency_ms,
                    1 if cache_hit else 0,
                    status,
                    _utc_now(),
                ),
            )
            await db.commit()

    async def get_metrics_summary(
        self,
        *,
        tenant_id: str,
        user_id: str,
        is_admin: bool,
    ) -> dict[str, Any]:
        async with aiosqlite.connect(str(self._db_path)) as db:
            db.row_factory = aiosqlite.Row
            where = "tenant_id = ?" if is_admin else "tenant_id = ? AND user_id = ?"
            params: tuple[Any, ...] = (tenant_id,) if is_admin else (tenant_id, user_id)

            cur = await db.execute(
                f"""SELECT provider, model, prompt_tokens, completion_tokens,
                           estimated_cost_usd, latency_ms, cache_hit, status, created_at
                    FROM usage_metrics WHERE {where} ORDER BY created_at DESC LIMIT 1000""",
                params,
            )
            rows = [dict(r) for r in await cur.fetchall()]

            audit_cur = await db.execute(
                f"SELECT COUNT(*) AS cnt FROM security_audit_events WHERE {where} AND outcome = 'blocked'",
                params,
            )
            blocked_events = int((await audit_cur.fetchone())["cnt"])

            reasons_cur = await db.execute(
                f"""SELECT reason, COUNT(*) AS cnt
                    FROM security_audit_events
                    WHERE {where} AND outcome = 'blocked'
                    GROUP BY reason
                    ORDER BY cnt DESC
                    LIMIT 10""",
                params,
            )
            top_blocked_reasons = [
                {"reason": str(rr["reason"])[:120], "count": int(rr["cnt"])}
                for rr in await reasons_cur.fetchall()
            ]

        total = len(rows)
        latencies = sorted(float(r["latency_ms"]) for r in rows)
        cache_hits = sum(1 for r in rows if r["cache_hit"])
        blocked_queries = sum(1 for r in rows if r["status"] == "blocked")
        succeeded = sum(1 for r in rows if r["status"] == "succeeded")
        errors = sum(1 for r in rows if r["status"] == "error")
        prompt_tokens = sum(int(r["prompt_tokens"]) for r in rows)
        completion_tokens = sum(int(r["completion_tokens"]) for r in rows)
        total_cost = round(sum(float(r["estimated_cost_usd"]) for r in rows), 6)

        def _pct(vals: list[float], p: float) -> float:
            if not vals:
                return 0.0
            idx = min(len(vals) - 1, int(round((p / 100.0) * (len(vals) - 1))))
            return round(vals[idx], 2)

        by_status: dict[str, int] = {}
        by_provider: dict[str, dict[str, Any]] = {}
        by_day: dict[str, dict[str, Any]] = {}
        for r in rows:
            st = r["status"]
            by_status[st] = by_status.get(st, 0) + 1
            prov = r["provider"]
            bucket = by_provider.setdefault(
                prov,
                {"provider": prov, "queries": 0, "tokens": 0, "cost_usd": 0.0},
            )
            bucket["queries"] += 1
            bucket["tokens"] += int(r["prompt_tokens"]) + int(r["completion_tokens"])
            bucket["cost_usd"] = round(bucket["cost_usd"] + float(r["estimated_cost_usd"]), 6)

            day = str(r["created_at"])[:10]
            dbucket = by_day.setdefault(
                day,
                {
                    "date": day,
                    "total": 0,
                    "succeeded": 0,
                    "blocked": 0,
                    "ambiguous": 0,
                    "error": 0,
                    "other": 0,
                },
            )
            dbucket["total"] += 1
            if st == "succeeded":
                dbucket["succeeded"] += 1
            elif st == "blocked":
                dbucket["blocked"] += 1
            elif st in {"ambiguous", "cannot_answer"}:
                dbucket["ambiguous"] += 1
            elif st == "error":
                dbucket["error"] += 1
            else:
                dbucket["other"] += 1

        return {
            "total_queries": total,
            "succeeded_queries": succeeded,
            "blocked_queries": blocked_queries,
            "blocked_security_events": blocked_events,
            "error_queries": errors,
            "cache_hits": cache_hits,
            "cache_hit_rate": round(cache_hits / total, 4) if total else 0.0,
            "avg_latency_ms": round(sum(latencies) / total, 2) if total else 0.0,
            "p50_latency_ms": _pct(latencies, 50),
            "p95_latency_ms": _pct(latencies, 95),
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
            "estimated_cost_usd": total_cost,
            "status_breakdown": by_status,
            "provider_breakdown": list(by_provider.values()),
            "queries_by_day": [by_day[d] for d in sorted(by_day)],
            "top_blocked_reasons": top_blocked_reasons,
        }
