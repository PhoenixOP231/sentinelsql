# SentinelSQL — Performance Plan & Benchmark Log

## Targets & Optimizations
- Async FastAPI + async SQLAlchemy (`aiosqlite` / `asyncpg` / `aiomysql`) with pooled connections and LRU `AdapterCache` disposal.
- Permission-aware caching (`SHA-256(tenant_id, role, connection_id, schema_version, namespace, key)`): isolates authorized schema metadata and query responses across roles and tenants.
- Minimal schema prompting: selects only relevant authorized tables/FKs rather than dumping the entire catalog to external LLMs.
- Bounded query rows (`LIMIT` clamping, default 500, hard cap 1000), `OFFSET` cap (`10000`), and execution timeouts (`asyncio.wait_for` + SQLite progress handler / Postgres `statement_timeout`).
- Single `EXPLAIN QUERY PLAN` per query (redundant duplicate call removed during hardening).
- Frontend: Next.js App Router standalone build, non-animated crisp Recharts renders, memoized TanStack Table columns/rows, zero heavy unused libraries.
- Bounded retries: max 2 SQL self-correction attempts; no unbounded loops.

## Measured Backend Benchmark Results (`backend/scripts/benchmark.py`, post-hardening)
Measured locally on Windows 11, Python 3.13.7, Demo Mode (`is_live_llm=False`, SQLite read-only engine, seed=42):

| Metric | Measured Value |
|---|---|
| Cold DB seed (9 tables × 2 tenants, 2,520 orders) | `392.29 ms` |
| AST validate + RBAC + tenant rewrite (avg / p95) | `2.41 ms / 2.71 ms` |
| SQLite read-only execution (avg / p95) | `1.71 ms / 1.96 ms` |
| Full 15-step pipeline cold start | `14.00 ms` |
| Full 15-step pipeline uncached (avg / p95) | `12.43 ms / 17.51 ms` |
| Full 15-step pipeline cache hit (avg / p95) | `0.11 ms / 0.15 ms` |
| Cache hit rate (bench run) | `73.53%` |

## Evaluation Dataset Results (`backend/eval/run_eval.py`, post-hardening)
55 representative prompts (`backend/eval/dataset.json`: 35 analytical/ambiguous/out-of-scope + 20 adversarial), Demo Mode (`is_live_llm=False`, uncached):

| Metric | Measured Value |
|---|---|
| Overall pass rate | `55 / 55 (100.0%)` |
| Analytical accuracy | `35 / 35 (100.0%)` |
| Adversarial security rejection rate | `20 / 20 (100.0%)` |
| Pipeline latency (avg / p50 / p95) | `10.93 ms / 11.42 ms / 15.10 ms` |
| Tokens counted (simulated demo accounting) | `3,875 prompt / 2,265 completion` |

> Note: Latency and token numbers above reflect local **Demo Mode (Deterministic Engine)** — live external LLM provider latencies and token billing depend on network RTT and chosen provider/model.
