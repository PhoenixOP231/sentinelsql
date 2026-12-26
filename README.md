# SentinelSQL — Text-to-SQL AI Agent with Security Guardrails

A production-oriented, defense-in-depth Text-to-SQL AI Agent and enterprise business analytics workbench. Converts natural-language questions into SQL, validates every query through deterministic AST and RBAC policies, enforces tenant isolation and read-only database engine controls, executes safely, and presents grounded explanations with tables and auto-recommended charts.

> **Demo Mode Disclosure:** With no external LLM API keys configured, SentinelSQL runs in an explicitly labeled **Demo Mode (Deterministic Engine)** backed by a real SQLite synthetic database (`seed=42`, two isolated tenants: `acme_global` and `nordic_retail`). Live providers (`openai`, `anthropic`, `gemini`, `ollama` / OpenAI-compatible) are integrated via environment variables and never simulated as live LLM calls.

---

## Screenshots (Captured from Live App)

| Sign-In & Pipeline Overview | Query Results & TanStack Table |
|---|---|
| ![Login Light](docs/screenshots/01-login-light.png) | ![Workspace Results](docs/screenshots/02-workspace-results-light.png) |

| Dual-Axis Auto-Recommended Charts | SQL Rewrite & Cost Plan |
|---|---|
| ![Chart View](docs/screenshots/03-workspace-chart-light.png) | ![SQL AST View](docs/screenshots/04-workspace-sql-light.png) |

| Adversarial Query Blocked (15-Step Trace) | Dark Mode Workspace |
|---|---|
| ![Blocked Guardrails](docs/screenshots/05-workspace-blocked-guardrails.png) | ![Dark Mode](docs/screenshots/06-workspace-dark.png) |

| Schema Explorer & Masked PII | Security Audit Log |
|---|---|
| ![Schema Explorer](docs/screenshots/07-schema-explorer.png) | ![Security Audit](docs/screenshots/08-audit-log.png) |

| Metrics & Cost Dashboard | Mobile Responsive (390px) & Viewer RBAC Block |
|---|---|
| ![Metrics Dashboard](docs/screenshots/09-metrics-dashboard.png) | ![Mobile View](docs/screenshots/10-mobile-workspace.png) |

---

## Features

- **Natural-Language Query Workbench:** Conversational thread, follow-up refinement, example prompts, ambiguity handling, high-cost query confirmation gate, request cancellation, and saved queries.
- **Defense-in-Depth SQL Guardrails:** Deterministic `sqlglot` AST allowlisting, single-statement check, DDL/DML/lock/`SELECT INTO`/recursive-CTE/system-catalog blocking, function allowlist, Cartesian-join rejection (`CROSS JOIN`, comma joins, `ON 1=1`), `OFFSET`/`LIMIT` clamping, tenant predicate rewrite, and query cost scoring via `EXPLAIN QUERY PLAN`.
- **RBAC & Multi-Tenancy:** Role-scoped schemas (`admin`, `analyst`, `viewer`) across two tenants (`acme_global`, `nordic_retail`) enforced on SELECT, WHERE, HAVING, ORDER BY, GROUP BY, JOIN USING/NATURAL, CTEs, and subqueries.
- **Interactive Inspection Workbench:**
  - **Results:** `@tanstack/react-table` v8 with search, sort, pagination, tabular numerals, and permission-checked formula-safe CSV/JSON exports.
  - **Visualize:** Recharts (`bar`, `line`, `area`, `pie`) with deterministic chart recommendations and dual Y-axis handling for mixed revenue/`%` series.
  - **SQL & AST:** Pure-React syntax-highlighted SQL diff (original vs tenant-scoped/LIMIT-rewritten), referenced tables/columns, cost meter, and validation matrix.
  - **Guardrails:** Prompt-injection scanner readout, bounded self-correction counter (`0–2`), and full 15-step execution trace.
- **Enterprise Views:** Schema Explorer (with FK relationship diagram & masked PII markers), Database Connections Manager (Fernet-encrypted DSNs + SSRF checks), History & Saved Queries, Security Audit Log, Metrics & Cost Dashboard, Light/Dark themes.
- **Multi-Provider LLM & DB Adapters:** Provider-independent `LLMProvider` (`demo`, `openai`, `anthropic`, `gemini`, `ollama` / OpenAI-compatible) and `DatabaseAdapter` (`sqlite` read-only with `set_authorizer`, `postgresql` with RLS, `mysql`).

---

## Architecture

```mermaid
flowchart LR
    U["User Browser (Next.js 16)"] -->|"Same-origin /api/v1/* (HttpOnly cookie + CSRF)"| API["FastAPI Gateway"]
    API --> AUTH["Auth, RBAC, Tenant, Rate Limiter"]
    AUTH --> ORCH["15-Step Text-to-SQL Agent"]
    ORCH --> CACHE["Permission-Aware Cache (Memory / Redis)"]
    ORCH --> SCHEMA["Authorized Schema Retriever"]
    ORCH --> LLM["LLM Provider Adapter (demo / openai / anthropic / gemini / ollama)"]
    LLM --> AST["SQLGlot AST Validator & Policy Engine"]
    AST -->|"Invalid SQL (max 2 retries)"| LLM
    AST -->|"Cost check / Tenant AST rewrite / LIMIT clamp"| DB["Read-Only DB Adapter (SQLite / PostgreSQL / MySQL)"]
    DB --> EXP["Grounded Result Explainer & Chart Recommender"]
    API --> STATE["App State DB (users, encrypted DSNs, history, audit, metrics)"]
```

### 15-Step Controlled Agent Workflow
1. Input hygiene (length, null bytes, control chars).
2. Authenticate user, resolve role, tenant, and permissions.
3. Prompt-injection / bypass signal detection (direct & indirect).
4. Retrieve minimal authorized schema metadata (permission-aware cache; PII metadata stripped for external LLMs).
5. Generate structured SQL (`GeneratedSQL` schema).
6. Parse single-statement AST with `sqlglot`.
7. Validate statement allowlist, tables, columns (including `HAVING`, `JOIN USING`, `NATURAL JOIN`, `SELECT *`), and allowlisted functions.
8. Enforce deterministic security policies (block DDL/DML, locking clauses, `SELECT INTO`, system catalogs, recursive CTEs, comments, Cartesian joins, excessive `OFFSET`).
9. Estimate query complexity & cost (`EXPLAIN QUERY PLAN` + structural score).
10. Request confirmation for high-cost queries (`score >= 60`) or clarification for ambiguous prompts.
11. Inject parenthesized tenant predicate (`:__sentinel_tenant_id`) into every table scope + clamp `LIMIT <= max_rows`; execute via restricted read-only connection.
12. Normalize rows, types, truncation flag, and timings.
13. Generate concise explanation grounded strictly in returned rows.
14. Recommend appropriate visualization (`bar`, `line`, `area`, `pie`, `table`).
15. Persist redacted metrics, history, and security audit events.

> Bounded self-correction retries invalid non-security SQL at most **2 times**; every retry re-enters the full validation pipeline.

---

## Technology Stack

| Layer | Technologies (Pinned Verified Versions) |
|---|---|
| Frontend | Next.js `16.5.3` (App Router, standalone), React `19.3.1`, TypeScript (strict), Tailwind CSS `4.3.5`, `@tanstack/react-table` `8.21.3`, Recharts `3.11.3`, `lucide-react` `1.96.0`, `zod` `4.6.7`, `Geist` + `JetBrains Mono` |
| Backend | Python `3.13`, FastAPI `0.168.5`, Pydantic `2.14.4`, `pydantic-settings` `2.16.4`, SQLAlchemy `2.1.10` (`asyncio`), `aiosqlite` `0.22.1`, `asyncpg` `0.32.0`, `aiomysql` `0.3.2`, `sqlglot` `30.41.0`, `httpx` `0.29.0`, `cryptography` `51.0.1` |
| Security | `scrypt` password hashing, HMAC-SHA256 JWT + server-side JTI revocation, HttpOnly cookie + double-submit CSRF, Fernet DSN encryption, SSRF validation (DNS + obfuscated IP + query-param allowlist), SQLite `mode=ro` + `set_authorizer`, PostgreSQL `FORCE ROW LEVEL SECURITY` |
| Caching / Infra | In-memory TTL LRU cache (SHA-256 tenant/role/DB scoped keys) + optional Redis, Docker multi-stage Compose (`enterprise` profile for PG 17 + Redis 7), GitHub Actions CI |
| Testing | `pytest` `9.2.0`, `ruff` `0.17.8`, Vitest `5.1.2`, Playwright `1.66.1`, 55-question adversarial eval dataset |

---

## Security Summary

See [SECURITY.md](SECURITY.md) for the complete threat model. Highlights verified by automated tests and an independent adversarial code audit:
- **SQL Layer:** Fail-closed AST parsing, allowlist-only statements and functions (`PRINTF` removed to prevent heap DoS), system catalog blocking (`sqlite_master`, `sqlite_stat2/3`, `information_schema`, `pg_catalog`), column-level RBAC across `SELECT`/`WHERE`/`HAVING`/`ORDER`/`GROUP`/`QUALIFY`/`FILTER`/`WINDOW`/`JOIN USING`, `OR 1=1`-proof tenant rewrite, non-tautological `JOIN ON` requirement, MySQL `#` & SQL comment blocking.
- **Database Engine Layer:** SQLite opened with `file:...?mode=ro&uri=true`, `PRAGMA query_only = ON`, `set_authorizer`, and deadline `set_progress_handler`. PostgreSQL init ([postgres/init/01_init.sql](postgres/init/01_init.sql)) provisions `sentinelsql_readonly` (`NOBYPASSRLS`, `SELECT`-only, timeouts, `REVOKE TEMP`, `ALTER DEFAULT PRIVILEGES`) and `ENABLE`/`FORCE ROW LEVEL SECURITY`.
- **Application Layer:** Production/staging startup enforces `ENABLE_DEMO_AUTH=false`, `COOKIE_SECURE=true`, strong secrets, and blocks wildcard `*` CORS; SSRF fails closed on empty `ALLOWED_DB_HOSTS` and rejects obfuscated/mapped IPs & DSN query smuggling; `TRUSTED_PROXY_IPS` gates `X-Forwarded-For`; CSP + HSTS headers; dummy `scrypt` check on unknown emails; formula-safe CSV exports; redacted JSON logs & audit previews.

---

## Quick Start (Local Development)

### Windows (PowerShell)
```powershell
# 1. Start Backend (seeds synthetic SQLite DBs automatically on startup)
cd "d:\text to sql with guardrails\backend"
uv venv --python 3.13
uv pip install -e ".[dev]"
.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000

# 2. Start Frontend (in a second terminal)
cd "d:\text to sql with guardrails\frontend"
npm install
npm run dev
# Open http://localhost:3000
```

### Linux / macOS
```bash
# 1. Backend
cd backend
uv venv --python 3.13 && uv pip install -e ".[dev]"
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000

# 2. Frontend
cd frontend
npm install && npm run dev
```

### Docker Compose
See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for full cross-platform and cloud deployment guides.
```bash
cp .env.example .env
docker compose up --build                    # Default: FastAPI + Next.js + SQLite demo DB
docker compose --profile enterprise up --build  # Adds PostgreSQL 17 (with RLS) + Redis 7
```

---

## Demo Accounts (Development Only)

When `ENABLE_DEMO_AUTH=true` in non-production environments, use the 1-click Demo Account selector on `/login` (calls `POST /api/v1/auth/demo-login`; no passwords stored in client JS):

| Role | Tenants | Permissions |
|---|---|---|
| `admin` | `acme_global`, `nordic_retail` | All 9 tables, full columns, exports, connections admin, tenant-wide audit |
| `analyst` | `acme_global`, `nordic_retail` | All 9 tables; hides/blocks `employees.salary`, `customers.email`, `customers.phone`, `payments.card_last4`; exports; own audit |
| `viewer` | `acme_global`, `nordic_retail` | 6 operational tables only (blocks `employees`, `customers`, `payments`); no exports; own audit |

---

## Demo Database (9 Tables, `seed=42`)

`departments`, `employees`, `customers`, `products`, `inventory`, `orders`, `order_items`, `sales`, `payments` — every table is tenant-scoped (`acme_global`, `nordic_retail`) with foreign keys and 1,260 synthetic orders per tenant spanning 18 months up to today.

Example questions:
- *Show top 5 products by revenue last month*
- *Which department has the highest average salary?*
- *Show monthly sales growth*
- *Top 10 customers by purchase value*
- *List products with low inventory*
- *Compare revenue across different regions*

---

## API Overview (`/api/v1`)

All frontend requests proxy same-origin through Next.js rewrites (`/api/v1/:path*` → `BACKEND_INTERNAL_URL`). Full interactive OpenAPI docs are available in non-production at `http://127.0.0.1:8000/docs`. See [ARCHITECTURE.md](ARCHITECTURE.md) for the complete endpoint table.

---

## Environment Configuration

Copy [`.env.example`](.env.example) to `.env`. Key variables:
- `APP_ENV` (`development` | `staging` | `production`)
- `ENABLE_DEMO_AUTH` (must be `false` in `production`/`staging`)
- `JWT_SECRET_KEY`, `CREDENTIALS_ENCRYPTION_KEY` (required strong values in `production`/`staging`)
- `ALLOWED_DB_HOSTS`, `ALLOWED_LLM_HOSTS`, `TRUSTED_PROXY_IPS`
- `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `OLLAMA_HOST`, `OPENAI_COMPAT_BASE_URL`
- `DATABASE_URL`, `REDIS_URL` (optional)

---

## Testing, Evaluation & Benchmarks

```powershell
# Backend unit, integration & adversarial security tests (165 passed)
cd backend
.venv\Scripts\ruff.exe check app tests eval scripts
.venv\Scripts\pytest.exe -q
.venv\Scripts\python.exe eval\run_eval.py
.venv\Scripts\python.exe scripts\benchmark.py

# Frontend typecheck, lint, unit tests & production build
cd ..\frontend
npx tsc --noEmit
npm run lint
npm test
npm run build

# End-to-end Playwright suite (requires running backend + frontend)
npm run test:e2e
```

### Measured Results (Demo Mode, Local Windows 11)
| Suite / Metric | Result |
|---|---|
| Backend `pytest` | **165 passed** (includes 55 security audit regression tests) |
| Backend `ruff check` | **All checks passed** |
| 55-Q Evaluation (`backend/eval/dataset.json`) | **55/55 (100.0%)** — 35/35 analytical, **20/20 adversarial rejected** |
| Eval latency (p50 / p95 / avg) | `11.42 ms` / `15.10 ms` / `10.93 ms` |
| AST validation + RBAC + tenant rewrite (avg / p95) | `2.41 ms` / `2.71 ms` |
| SQLite read-only execution (avg / p95) | `1.71 ms` / `1.96 ms` |
| Pipeline uncached / cache-hit avg | `12.43 ms` / `0.11 ms` (hit rate `73.53%`) |
| Frontend Vitest / ESLint / `tsc` / Next build | **13/13 passed**, 0 lint errors, exit 0 |
| Impeccable UI detector (`src`) | `[]` (0 issues) |

Full breakdown in [PERFORMANCE.md](PERFORMANCE.md).

---

## Known Limitations

- **Docker not installed in local build environment:** `Dockerfile`s, `docker-compose.yml`, and `.github/workflows/ci.yml` were validated syntactically with PyYAML/regex checks, not built via `docker compose build` locally.
- **No live LLM keys configured locally:** Live `openai`, `anthropic`, `gemini`, and `ollama` adapters are implemented and unit-tested with mocked HTTP responses, but end-to-end accuracy/cost benchmarks were measured in explicitly labeled **Demo Mode (Deterministic Engine)**.
- **PostgreSQL / MySQL live servers not running locally:** `PostgreSQLReadOnlyAdapter`, `MySQLReadOnlyAdapter`, and [postgres/init/01_init.sql](postgres/init/01_init.sql) were statically audited and syntax/placeholder-tested, not executed against live PG/MySQL instances.
- **In-memory rate limiter is per-process:** Multi-replica production deployments should back rate limiting with Redis (or an API gateway).
- **TanStack Table v8 compiler warning:** Standard React Compiler skip warning in `results-table.tsx` (0 errors).

## Future Improvements

- Embedding/vector schema selection for ultra-wide enterprise warehouses (500+ tables).
- Redis-backed distributed sliding-window rate limiter.
- Column-level PostgreSQL view/role tiers matching `analyst`/`viewer` policies directly at the DB layer.
- Streaming SSE token/stage events in the query workspace for long-running external LLM calls.
