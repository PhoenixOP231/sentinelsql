# SentinelSQL — Architecture

## System Overview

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

## Core 15-Step Controlled Execution Pipeline
1. Receive natural-language question (size/control-char check).
2. Authenticate user, resolve role, tenant, and permissions (`admin`, `analyst`, `viewer`).
3. Detect direct prompt-injection/bypass signals and identify intent & relevant tables.
4. Retrieve only authorized schema metadata (permission-aware cache, PII metadata stripped for external LLMs).
5. Generate SQL using structured output (`GeneratedSQL`: `sql`, `tables_used`, `intent`, `is_ambiguous`, `ambiguity_question`, `cannot_answer_reason`).
6. Parse SQL into SQLGlot AST (fail closed; strictly 1 statement).
7. Validate syntax, allowed statement type (`SELECT`/read-only `WITH`/set ops), tables, columns (expanding/blocking `SELECT *` if restricted cols exist), and allowlisted functions.
8. Apply deterministic security policies (block DDL/DML, locking clauses, `SELECT INTO`, system catalogs, recursive CTEs, Cartesian joins, dangerous functions).
9. Estimate query complexity/cost (`EXPLAIN QUERY PLAN` / structural score -> `low | medium | high | blocked`).
10. Return `needs_confirmation` if cost exceeds threshold and `confirm_high_cost` is false; return `ambiguous` if question needs clarification.
11. Inject deterministic tenant-isolation predicate into every table scope + clamp `LIMIT <= max_rows`, then execute on restricted read-only connection (`mode=ro`, `PRAGMA query_only=ON`, SQLite `set_authorizer`; Postgres `SET LOCAL TRANSACTION READ ONLY`, `statement_timeout`).
12. Normalize structured rows, column types, truncation flag, and execution timings.
13. Generate concise natural-language explanation grounded strictly in returned rows (wrapped as untrusted data; cannot override security status).
14. Recommend chart type (`bar`, `line`, `area`, `pie`, `table`) deterministically from column types & row cardinality.
15. Record execution metrics, usage/cost tokens, query history, and security audit events (with log redaction).

## Locked API Contract (`/api/v1`)
All frontend traffic flows through Next.js rewrite `/api/v1/:path*` -> `http://127.0.0.1:8000/api/v1/:path*` (configurable via `BACKEND_INTERNAL_URL`).

| Method | Path | Auth | Notes |
|---|---|---|---|
| GET | `/api/v1/health` | Public | Liveness + mode metadata |
| GET | `/api/v1/health/ready` | Public | State DB + Demo DB readiness |
| POST | `/api/v1/auth/login` | Public | Email/password -> HttpOnly cookie + CSRF token |
| POST | `/api/v1/auth/demo-login` | Public (`ENABLE_DEMO_AUTH=true`) | 1-click role/tenant demo login (no frontend password literals) |
| POST | `/api/v1/auth/logout` | Auth | Revokes JTI, clears cookies |
| GET | `/api/v1/auth/me` | Auth | Current user, permissions, LLM mode |
| GET | `/api/v1/auth/demo-accounts` | Public (`ENABLE_DEMO_AUTH=true`) | Synthetic demo account metadata (no passwords) |
| GET | `/api/v1/providers` | Auth | Available LLM adapters & live/demo status |
| GET | `/api/v1/connections` | Auth | Connection summaries (never DSN/secrets) |
| POST | `/api/v1/connections` | Admin | Fernet-encrypted DSN, SSRF host validation |
| DELETE | `/api/v1/connections/{id}` | Admin | Deletes non-demo connection |
| POST | `/api/v1/connections/{id}/test` | Admin | Tests read-only connection |
| GET | `/api/v1/schema` | Auth | Role-filtered schema + FK relationships |
| GET | `/api/v1/query/examples` | Auth | Role-aware curated example questions |
| POST | `/api/v1/query` | Auth | Runs 15-step guarded pipeline |
| POST | `/api/v1/query/export` | Auth (`can_export`) | Formula-safe CSV / JSON export |
| GET | `/api/v1/history` | Auth | Tenant/user-scoped history |
| GET | `/api/v1/history/{id}` | Auth | Full single execution record |
| GET | `/api/v1/saved-queries` | Auth | Saved queries scoped to user/tenant |
| POST | `/api/v1/saved-queries` | Auth | Save query |
| DELETE | `/api/v1/saved-queries/{id}` | Auth | Delete own saved query |
| GET | `/api/v1/audit` | Auth | Admin: tenant audit; others: own events |
| GET | `/api/v1/metrics/summary` | Auth | Latency, cache, token, cost, blocked stats |

## RBAC Matrix & Multi-Tenancy
Tenants: `acme_global`, `nordic_retail` (strictly isolated via AST predicate injection on every physical table scope).

| Role | Allowed Tables | Denied Columns | Export | Connections Admin | Audit Scope |
|---|---|---|---|---|---|
| `admin` | All 9 tables | None | Yes | Yes | Entire tenant |
| `analyst` | All 9 tables | `employees.salary`, `customers.email`, `customers.phone`, `payments.card_last4` | Yes | No | Own events |
| `viewer` | `departments`, `products`, `inventory`, `orders`, `order_items`, `sales` | Any HR/Customer/Payment table | No | No | Own events |

## Synthetic Demo Database (9 Tables, deterministic PRNG seed=42)
`departments`, `employees`, `customers`, `products`, `inventory`, `orders`, `order_items`, `sales`, `payments` — every table carries `tenant_id` and foreign keys, spanning 18 months ending near current date with ~1,200+ orders and ~3,000+ order items per tenant.
