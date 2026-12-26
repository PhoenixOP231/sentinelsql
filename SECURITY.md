# SentinelSQL — Security Architecture & Threat Model

## Defense-in-Depth Principle
**The LLM is never trusted as a security boundary.** Every query—generated or corrected—must pass deterministic validation, policy enforcement, tenant rewriting, and database-engine read-only controls before returning data.

## 1. SQL Security Controls
1. **Strict Single-Statement Parsing (`sqlglot`):** Reject empty queries, >10 KB payloads, null bytes, and multi-statement strings (`len(expressions) != 1`). Fail closed on any `ParseError` or unresolved scope.
2. **Statement Allowlist:** Top-level AST must be `exp.Select`, `exp.Union`, `exp.Intersect`, or `exp.Except`. Reject all DDL/DML/DCL/admin nodes (`Insert`, `Update`, `Delete`, `Drop`, `Alter`, `Create`, `TruncateTable`, `Command`, `Grant`, `Revoke`, `Merge`, `Replace`, `Copy`, `Set`, `Use`, `Pragma`, `Attach`, `Detach`, `Vacuum`, `Reindex`, `Analyze`, `Lock`, `Into`, `Transaction`, `Call`, `Execute`, `Raw`, etc.).
3. **CTE Hardening:** Permit read-only CTEs only. Reject data-modifying CTEs and `RECURSIVE` CTEs (DoS prevention). Cap CTE count and nesting depth.
4. **Function Allowlist (Fail-Closed):** Only explicitly approved analytical/scalar functions (`COUNT`, `SUM`, `AVG`, `MIN`, `MAX`, `ROUND`, `ABS`, `COALESCE`, `IFNULL`, `NULLIF`, `LOWER`, `UPPER`, `LENGTH`, `TRIM`, `SUBSTR`, `SUBSTRING`, `CONCAT`, `CAST`, `DATE`, `STRFTIME`, `DATE_TRUNC`, `EXTRACT`, `YEAR`, `MONTH`, `DAY`, `JULIANDAY`, `LAG`, `LEAD`, `ROW_NUMBER`, `RANK`, `DENSE_RANK`, `NTILE`, `FIRST_VALUE`, `LAST_VALUE`, `PERCENT_RANK`, `CUME_DIST`, `POWER`, `SQRT`, `CEIL`, `FLOOR`, `MOD`, `IFF`, `CASE`). Unknown functions (`PG_SLEEP`, `SLEEP`, `BENCHMARK`, `LOAD_EXTENSION`, `PG_READ_FILE`, `RANDOMBLOB`, `SQLITE_VERSION`, `DBLINK`, etc.) fail closed.
5. **System Catalog Blocking:** Deny access to `information_schema`, `pg_catalog`, `pg_toast`, `mysql`, `performance_schema`, `sys`, `sqlite_master`, `sqlite_schema`, `sqlite_temp_master`.
6. **Table & Column RBAC:** Resolve aliases and CTEs using `sqlglot.optimizer.scope.build_scope` / `traverse_scope`. Verify every physical table against `role.allowed_tables` and every column (including `SELECT *` against tables containing denied columns) against schema and `role.denied_columns`.
7. **Cartesian Join Prevention:** Block `CROSS JOIN` and comma/implicit joins without joining equality predicates.
8. **Query Cost & Resource Controls:** Score complexity + run `EXPLAIN QUERY PLAN` (SQLite) / `EXPLAIN` (PostgreSQL). Require explicit user confirmation for high-cost queries (`score >= 60`). Enforce `LIMIT <= max_rows` (default 500, cap 1000) and execution timeouts (`asyncio.wait_for` + SQLite progress handler / Postgres `statement_timeout`).
9. **Tenant Isolation AST Rewrite:** Inject parameterized `tenant_id = :__sentinel_tenant_id` into every `SELECT` scope referencing a tenant-scoped physical table. Re-serialize strictly from the mutated AST (`ast.sql(dialect=...)`), never passing raw strings to the DB driver.
10. **Database-Layer Isolation:**
    - SQLite: `file:...?mode=ro&uri=true`, `PRAGMA query_only = ON`, Python `sqlite3` `set_authorizer` allowing ONLY `SQLITE_SELECT`, `SQLITE_READ` (denying `sqlite_master`/`sqlite_schema`), and `SQLITE_FUNCTION` (safe subset).
    - PostgreSQL (`postgres/init/01_init.sql`): Dedicated `sentinelsql_readonly` role with `SELECT` only, no `CREATE`/`USAGE` on mutations, `statement_timeout`, `idle_in_transaction_session_timeout`, and Row-Level Security (`current_setting('app.tenant_id', true)`).

## 2. AI Security Controls
- Untrusted user input and schema/data blocks delimited inside explicit tags (`<untrusted_user_question>`, `<untrusted_data>`).
- Deterministic prompt-injection detector scores override attempts, secret/system-prompt exfiltration, SQL smuggling, and policy-bypass phrasing; logs events to `security_audit_events`.
- External LLM requests exclude denied tables/columns and redact sensitive values/patterns (emails, phone numbers, API keys, card-like digits) before transmission.
- Explainer receives summarized untrusted data and can never override `validation.passed` or `status`.
- Bounded self-correction (`max_correction_attempts = 2`); every retry re-enters the full validation pipeline.

## 3. Application Security Controls
- **Passwords:** `hashlib.scrypt` with random per-user salt, verified via `hmac.compare_digest`.
- **Sessions:** HMAC-SHA256 signed JWTs (`exp`, `jti`, `sub`, `role`, `tenant_id`) with server-side JTI revocation table on logout. HttpOnly + `SameSite=Lax` (+ `Secure` in prod) cookies.
- **CSRF:** Double-submit CSRF token (`X-CSRF-Token` matching cookie) + `Origin`/`Referer` validation on state-changing cookie-authenticated endpoints.
- **SSRF Protection:** Strict outbound validation for custom DB connections and local LLM URLs: allowlist `ALLOWED_DB_HOSTS` (empty = local demo SQLite only), block link-local metadata (`169.254.0.0/16`), loopback/private IPs unless explicitly allowlisted, and non-approved schemes.
- **Credential Encryption:** Fernet (`cryptography`) encryption at rest for user-added DB DSNs.
- **XSS & Export Safety:** React escaping (no `dangerouslySetInnerHTML`), strict security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, CSP), CSV formula-injection neutralization (`'`).
- **Rate Limiting:** Sliding-window per-user/IP limits with `429` + `Retry-After`.
- **Log Redaction:** Structured JSON logger redacting DSNs, API keys, Bearer tokens, cookies, passwords, emails, and secrets.
- **CORS:** Explicit allowlist (`CORS_ALLOWED_ORIGINS`), never `*` with credentials.
