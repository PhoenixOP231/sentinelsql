from __future__ import annotations

import asyncio
import json
import statistics
import sys
import tempfile
import time
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_ROOT))

from app.agent.orchestrator import AuthenticatedUser, run_guarded_query_pipeline  # noqa: E402
from app.config import Settings  # noqa: E402
from app.core.cache import InMemoryTTLCache  # noqa: E402
from app.db.adapters import SQLiteReadOnlyAdapter  # noqa: E402
from app.db.seed_demo import DEMO_CONNECTION_ID, ensure_databases_seeded  # noqa: E402
from app.db.state import StateStore  # noqa: E402
from app.security.rbac import get_role_policy  # noqa: E402
from app.security.sql_validator import validate_and_rewrite_sql  # noqa: E402


async def run_benchmarks() -> dict[str, object]:
    with tempfile.TemporaryDirectory(prefix="sentinelsql_bench_") as tmpdir:
        tmp = Path(tmpdir)
        state_db = tmp / "state.db"
        demo_db = tmp / "demo.db"

        t0 = time.perf_counter()
        ensure_databases_seeded(state_db, demo_db)
        cold_seed_ms = round((time.perf_counter() - t0) * 1000, 2)

        settings = Settings(
            app_env="test",
            state_db_path=str(state_db),
            demo_db_path=str(demo_db),
            cache_ttl_seconds=120,
        )
        state = StateStore(state_db)
        adapter = SQLiteReadOnlyAdapter(demo_db)
        cache = InMemoryTTLCache()
        policy = get_role_policy("admin")
        user = AuthenticatedUser(
            id="bench_admin",
            email="admin@acme.local",
            name="Bench Admin",
            role="admin",
            tenant_id="acme_global",
            tenant_name="Acme Global",
            policy=policy,
        )
        conn_id = f"{DEMO_CONNECTION_ID}_acme_global"

        # 1. Pure AST validation + rewrite latency (50 iterations)
        sample_sql = (
            "SELECT p.name, ROUND(SUM(s.revenue), 2) AS rev "
            "FROM sales s JOIN products p ON s.product_id = p.id "
            "GROUP BY p.id, p.name ORDER BY rev DESC LIMIT 10"
        )
        ast_times: list[float] = []
        rewritten = ""
        for _ in range(50):
            ts = time.perf_counter()
            res = validate_and_rewrite_sql(sample_sql, policy=policy, dialect="sqlite")
            ast_times.append((time.perf_counter() - ts) * 1000)
            rewritten = res.rewritten_sql or ""

        # 2. Pure SQLite read-only execution latency (30 iterations)
        db_times: list[float] = []
        for _ in range(30):
            er = await adapter.execute_readonly(rewritten, tenant_id="acme_global", max_rows=50)
            db_times.append(er.execution_ms)

        # 3. Cold pipeline vs warm cache-hit pipeline
        q = "Show top 5 products by revenue"
        cold_res = await run_guarded_query_pipeline(
            question=q,
            user=user,
            connection_id=conn_id,
            adapter=adapter,
            state=state,
            cache=cache,
            settings=settings,
        )
        warm_times: list[float] = []
        for _ in range(25):
            wr = await run_guarded_query_pipeline(
                question=q,
                user=user,
                connection_id=conn_id,
                adapter=adapter,
                state=state,
                cache=cache,
                settings=settings,
            )
            assert wr["cache_hit"] is True
            warm_times.append(float(wr["total_ms"]))

        # 4. Uncached warm pipeline (different queries)
        uncached_queries = [
            "Show total revenue and profit by region",
            "Show monthly sales growth",
            "Top 10 customers by purchase value",
            "List products with low inventory",
            "Show orders breakdown by status",
            "Show profit margin by category",
            "Show payment breakdown by method",
            "Show employee headcount by department",
        ]
        uncached_times: list[float] = []
        for uq in uncached_queries:
            ur = await run_guarded_query_pipeline(
                question=uq,
                user=user,
                connection_id=conn_id,
                adapter=adapter,
                state=state,
                cache=cache,
                settings=settings,
            )
            uncached_times.append(float(ur["total_ms"]))

        def _p95(vals: list[float]) -> float:
            ordered = sorted(vals)
            return round(ordered[min(len(ordered) - 1, int(round(0.95 * (len(ordered) - 1))))], 2)

        stats = cache.stats()
        return {
            "cold_seed_ms": cold_seed_ms,
            "ast_validate_avg_ms": round(statistics.mean(ast_times), 2),
            "ast_validate_p95_ms": _p95(ast_times),
            "sqlite_ro_exec_avg_ms": round(statistics.mean(db_times), 2),
            "sqlite_ro_exec_p95_ms": _p95(db_times),
            "pipeline_cold_ms": round(float(cold_res["total_ms"]), 2),
            "pipeline_uncached_avg_ms": round(statistics.mean(uncached_times), 2),
            "pipeline_uncached_p95_ms": _p95(uncached_times),
            "pipeline_cache_hit_avg_ms": round(statistics.mean(warm_times), 2),
            "pipeline_cache_hit_p95_ms": _p95(warm_times),
            "cache_hit_rate": stats.hit_rate,
            "cache_hits": stats.hits,
            "cache_misses": stats.misses,
        }


if __name__ == "__main__":
    print(json.dumps(asyncio.run(run_benchmarks()), indent=2))
