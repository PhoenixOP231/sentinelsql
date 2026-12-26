# SentinelSQL — Implementation Plan

## Goal
Build and verify a complete, production-oriented Text-to-SQL AI Agent with defense-in-depth security guardrails, a multi-table synthetic enterprise database, a FastAPI backend, a Next.js App Router enterprise workbench, Docker/CI configs, adversarial evaluation dataset (55+ questions), benchmarks, and portfolio-quality documentation.

## Technology Choices (Verified Latest Stable)
- **Backend:** Python 3.13 (`uv`), FastAPI `0.168.5`, Pydantic `2.14.4`, pydantic-settings `2.16.4`, SQLAlchemy `2.1.10`, `aiosqlite 0.22.1`, `asyncpg 0.32.0`, `aiomysql 0.3.2`, `sqlglot 30.41.0`, `httpx 0.29.0`, `cryptography 51.0.1`, `pytest 9.2.0`, `pytest-asyncio 1.5.0`, `ruff 0.17.8`.
- **Frontend:** Next.js `16.5.3` (App Router), React `19.3.1`, TypeScript (strict), Tailwind CSS `4.3.5`, `@tanstack/react-table 8.21.3` (pinned v8 stable API verified via Context7), `recharts 3.11.3`, `lucide-react 1.96.0`, `zod 4.6.7`, `clsx 2.1.1`, `tailwind-merge 3.7.3`, `vitest 5.1.2`, `@playwright/test 1.66.1`.
- **Orchestration:** Lightweight custom 15-step async state machine (zero LangChain/LangGraph bloat).
- **Caching / Rate Limit:** `CacheBackend` ABC with in-memory TTL LRU default + optional Redis adapter via `REDIS_URL`.

## Workstreams & Non-Overlapping Multi-Agent Ownership
1. **Lead Architect (Main Session):** Env inspection, docs, locked API contract, integration, Playwright E2E + screenshots, Impeccable visual audit, final review, README, git commits.
2. **Backend + AI + Security + Testing Agent (`backend/`):**
   - Config, Fernet credential encryption, scrypt + HMAC-SHA256 JWT + CSRF auth, RBAC + multi-tenant policy engine.
   - Synthetic 9-table analytics DB seeder (`acme_global`, `nordic_retail`) + App State DB + `DatabaseAdapter` (`sqlite`, `postgresql`, `mysql`) with SQLite `mode=ro` + `PRAGMA query_only=ON` + `set_authorizer`.
   - `sqlglot` AST validator (allowlist-first functions, block DDL/DML/multi-statement/locking/system schemas/Cartesian joins/CTEs writing data/recursive CTEs), RBAC column/table enforcement, tenant predicate AST injection, LIMIT enforcement, query cost estimator + `EXPLAIN QUERY PLAN`.
   - Prompt-injection detector (direct + indirect), untrusted schema delimiters, PII scrubbing before external LLMs.
   - Provider-independent LLM layer (`demo`, `openai`, `anthropic`, `gemini`, `ollama`) with bounded 2-retry self-correction and full re-validation on every retry.
   - All `/api/v1/*` FastAPI endpoints, CSV formula-safe & JSON export, audit logging, usage metrics, redacting structured JSON logging, rate limiter, permission-aware cache.
   - `pytest` unit + integration + adversarial security suite + 55-question reproducible evaluation dataset + latency/token benchmark script.
3. **Frontend Agent (`frontend/`):**
   - Next.js App Router, Tailwind v4 tokens (`#F8F9FA`/`#FFFFFF`/`#0F4C5C` light, `#0B0F14`/`#11161D`/`#14B8A6` dark), `Geist` + `JetBrains Mono`.
   - Auth login screen (explicitly labeled 1-click demo role buttons backed by `/auth/demo-login`, plus standard email/password).
   - Main Query Workspace (chat thread, example prompts, ambiguity/confirmation cards, tabbed Workbench: TanStack Table results, Recharts auto-recommended charts, SQL/AST syntax-highlighted diff & EXPLAIN plan, 15-step Guardrail trace).
   - Dedicated views: Schema Explorer, Database Connections Manager, History & Saved Queries, Security Audit Log, Metrics & Cost Dashboard.
   - CSV/JSON export, dark/light theme, responsive mobile drawer, Vitest tests, strict TypeScript + ESLint + production build.
4. **DevOps Agent (`docker-compose.yml`, `backend/Dockerfile`, `frontend/Dockerfile`, `postgres/init/`, `.github/workflows/ci.yml`, `docs/DEPLOYMENT.md`):**
   - Reproducible container configs, PostgreSQL least-privilege read-only role + RLS init SQL, CI workflow (ruff, pytest, tsc, lint, vitest, next build, pip-audit/npm audit), deployment guide.
5. **Independent Security Reviewer Agent (Post-Implementation):**
   - Read-only adversarial audit of actual `backend/` and `frontend/` code against `SECURITY.md` before final sign-off.

## Phases
- **Phase 1 — Working MVP:** Demo DB, AST guardrails, demo + live LLM providers, FastAPI routes, Next.js workspace.
- **Phase 2 — Security & Reliability:** Auth, RBAC, tenant isolation, CSRF, SSRF protection, rate limit, audit logs, adversarial tests, independent security audit.
- **Phase 3 — Advanced Features:** Charts, history, saved queries, DB adapters, multi-provider LLM selector, usage/cost metrics, caching.
- **Phase 4 — Production Readiness:** 55-question eval, perf benchmarks, Docker/CI/CD, Playwright E2E + live screenshots, README, final verification.
