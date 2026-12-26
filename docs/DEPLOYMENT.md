# SentinelSQL — Deployment & Operations Guide

Zero-purchase deployment instructions covering local dev (Windows, Linux, macOS), Docker Compose (SQLite demo mode and optional PostgreSQL 17 + Redis 7 enterprise profile), Row-Level Security (RLS), CI/CD, secret rotation, and production hardening.

## 1. Modes Overview

| Mode | Command / Config | Data Store | Cache |
|---|---|---|---|
| **SQLite Demo (default)** | `docker compose up --build` (no extra flags) | Embedded SQLite (`backend_data:/app/data`) | In-memory TTL LRU |
| **Enterprise Profile** | `docker compose --profile enterprise up --build` | PostgreSQL 17 (`sentinelsql_readonly` + RLS) | Redis 7 (`allkeys-lru`) |

> **Frontend standalone build note:** `frontend/Dockerfile` expects Next.js `output: "standalone"` in `frontend/next.config.*` and bakes `BACKEND_INTERNAL_URL` into build-time rewrites (`http://backend:8000` in Compose).

---

## 2. Local Development (Without Docker)

### Windows (PowerShell 5.1+)

```powershell
Copy-Item .env.example .env

# Backend (terminal 1)
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev,redis]"  # or: pip install -r requirements.txt (if present)
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

# Frontend (terminal 2)
cd frontend
npm ci
npm run dev
```

### Linux (bash)

```bash
cp .env.example .env

# Backend (terminal 1)
cd backend
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -e ".[dev,redis]"  # or: pip install -r requirements.txt (if present)
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

# Frontend (terminal 2)
cd frontend
npm ci
npm run dev
```

### macOS (zsh / bash)

```bash
cp .env.example .env

# Backend (terminal 1)
cd backend
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -e ".[dev,redis]"  # or: pip install -r requirements.txt (if present)
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

# Frontend (terminal 2)
cd frontend
npm ci
npm run dev
```

Open `http://localhost:3000`. Verify API health at `http://127.0.0.1:8000/api/v1/health` and readiness at `http://127.0.0.1:8000/api/v1/health/ready`. (Use `pip install -e ".[dev]"` if you do not need the optional Redis client locally.)

---

## 3. Docker Compose Deployment

### Default SQLite Demo Mode (zero extra infrastructure)

```bash
cp .env.example .env
docker compose up --build -d
docker compose ps
```

Services bind to loopback (`127.0.0.1:3000` and `127.0.0.1:8000`) by default. Both app containers run as non-root users (`appuser` / `nextjs`), drop all Linux capabilities (`cap_drop: ALL`), enforce `no-new-privileges:true`, and mount read-only root filesystems.

### Enterprise Profile (PostgreSQL 17 + Redis 7)

1. Generate strong values and add to `.env`:
   ```env
   POSTGRES_DB=sentinelsql
   POSTGRES_USER=sentinelsql_admin
   POSTGRES_PASSWORD=<generate-strong-password>
   REDIS_PASSWORD=<generate-strong-password>
   ALLOW_PRIVATE_DB_HOSTS=true
   ALLOWED_DB_HOSTS=postgres
   DATABASE_URL=postgresql+asyncpg://sentinelsql_readonly:<READONLY_PASSWORD>@postgres:5432/sentinelsql
   REDIS_URL=redis://:<REDIS_PASSWORD>@redis:6379/0
   ```
   > Keep `ALLOW_PRIVATE_DB_HOSTS=false` on public multi-tenant hosts unless explicitly allowing an isolated private VPC hostname via `ALLOWED_DB_HOSTS`.

2. Start all four services:
   ```bash
   docker compose --profile enterprise up --build -d
   ```

3. Immediately rotate the placeholder password on `sentinelsql_readonly` (see Section 4).

### Operations

```bash
docker compose logs -f backend frontend
curl -fsS http://127.0.0.1:8000/api/v1/health/ready
docker compose down          # Preserve volumes
docker compose down -v       # DESTRUCTIVE: removes backend_data, postgres_data, redis_data
```

> **Verification note:** In environments without Docker installed, validate Compose YAML with Python `pyyaml` and run full `docker compose config --quiet` + `docker compose build` checks in GitHub Actions (`.github/workflows/ci.yml`).

---

## 4. PostgreSQL 17 & Row-Level Security (RLS) Setup

`postgres/init/01_init.sql` runs automatically on the first initialization of an empty `postgres_data` volume (or apply it manually with `psql -v ON_ERROR_STOP=1 -f postgres/init/01_init.sql`).

It provisions:
- All 9 tables (`departments`, `employees`, `customers`, `products`, `inventory`, `orders`, `order_items`, `sales`, `payments`) with composite `(tenant_id, id)` foreign keys and analytics indexes.
- Dedicated least-privilege role `sentinelsql_readonly`:
  - `SELECT` only on the 9 approved tables (no `INSERT`/`UPDATE`/`DELETE`/`CREATE`/`DROP`/`TRUNCATE`).
  - `NOSUPERUSER`, `NOCREATEDB`, `NOCREATEROLE`, `NOBYPASSRLS`, `CONNECTION LIMIT 20`.
  - `default_transaction_read_only = on`, `statement_timeout = '5s'`, `idle_in_transaction_session_timeout = '10s'`, `lock_timeout = '2s'`.
- `ENABLE ROW LEVEL SECURITY` + `FORCE ROW LEVEL SECURITY` on all 9 tables, fail-closed policy requiring non-empty `current_setting('app.tenant_id', true)`.
- Tiny non-PII synthetic starter sample rows for `acme_global` and `nordic_retail` (run the backend full synthetic seeder against the admin DSN when you need the full 18-month dataset).

### Rotate the Placeholder Role Password (Mandatory)

```bash
docker compose --profile enterprise exec postgres \
  psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
  -c "ALTER ROLE sentinelsql_readonly WITH PASSWORD '<NEW_STRONG_PASSWORD>';"
```

### Verify Least-Privilege & RLS

```bash
docker compose --profile enterprise exec postgres \
  psql -U sentinelsql_readonly -d "$POSTGRES_DB" <<'SQL'
-- Must return 0 rows (unset tenant fails closed)
SELECT COUNT(*) FROM orders;

-- Must return only acme_global rows
BEGIN;
SELECT set_config('app.tenant_id', 'acme_global', true);
SELECT id, tenant_id, total_amount FROM orders;
COMMIT;

-- Must fail with read-only / permission denied
DELETE FROM orders WHERE id = 1;
CREATE TABLE rls_write_check (id INT);
SQL
```

---

## 5. Redis 7 Setup

- When `REDIS_URL` is blank, SentinelSQL uses its built-in permission-aware in-memory TTL LRU cache with zero external dependencies.
- When using the `enterprise` profile, Redis runs with AOF persistence (`--appendonly yes`), password auth (`--requirepass`), `maxmemory 256mb`, and `allkeys-lru` eviction.
- In production, prefer managed Redis with TLS (`rediss://:<PASSWORD>@<host>:6380/0`), private networking, and ACL users scoped to the SentinelSQL key prefix.

---

## 6. Cloud Deployment Checklist (No External Purchases Made)

No cloud resources or paid services are provisioned by this repository. When deploying to your own account:

| Platform | Pattern | Key Settings |
|---|---|---|
| **Render / Railway / Fly.io** | Deploy `backend/Dockerfile` + `frontend/Dockerfile` as two services | Attach persistent disk at `/app/data` (SQLite) or attach managed Postgres (`01_init.sql`) + Redis; pass `BACKEND_INTERNAL_URL` as a build arg/env pointing to internal backend URL. |
| **Google Cloud Run** | Containerized `backend` + `frontend` | Use Cloud SQL PostgreSQL + Memorystore Redis (SQLite ephemeral disk is non-persistent on Cloud Run); store secrets in Secret Manager. |
| **Vercel (frontend) + Containerized Backend** | Deploy `frontend/` to Vercel; deploy `backend/Dockerfile` to Render/Fly/Cloud Run | Set `BACKEND_INTERNAL_URL=https://<backend-host>` in Vercel so Next.js `/api/v1/*` rewrites stay same-origin (preserving HttpOnly cookies & CSRF protection); set `CORS_ALLOWED_ORIGINS=https://<vercel-domain>`. |

---

## 7. Secret Generation & Rotation

Generate unique cryptographic secrets per environment:

```bash
# JWT signing secret
python -c "import secrets; print(secrets.token_urlsafe(48))"

# Fernet key for encrypting stored custom database DSNs
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"

# Database & Redis passwords
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Rotation steps:
1. **`JWT_SECRET_KEY`**: Rotate in secret manager and restart backend (invalidates active sessions; users re-authenticate).
2. **`CREDENTIALS_ENCRYPTION_KEY`**: Re-encrypt existing stored connection DSNs using the new Fernet key (`MultiFernet` transition or re-add connections) **before** retiring the old key.
3. **`sentinelsql_readonly` / `POSTGRES_PASSWORD`**: Update PostgreSQL role password, update `DATABASE_URL` in secret manager, roll backend pods/containers, verify `/api/v1/health/ready`.
4. **`REDIS_PASSWORD`**: Update Redis secret, update `REDIS_URL`, roll backend.
5. **LLM API keys** (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `OPENAI_COMPAT_API_KEY`): Rotate at provider console, update backend env, revoke old key.

---

## 8. Production Hardening Checklist

- [ ] `APP_ENV=production` and `ENABLE_DEMO_AUTH=false` (disable 1-click demo login).
- [ ] `COOKIE_SECURE=true` behind HTTPS/TLS termination (reverse proxy / load balancer).
- [ ] `JWT_SECRET_KEY` and `CREDENTIALS_ENCRYPTION_KEY` set to unique generated values (never dev defaults).
- [ ] `CORS_ALLOWED_ORIGINS` restricted to exact HTTPS origin(s); never `*`.
- [ ] `ALLOW_PRIVATE_DB_HOSTS=false`; allowlist only approved hostnames in `ALLOWED_DB_HOSTS`.
- [ ] `sentinelsql_readonly` password rotated from `CHANGE_ME_IN_PRODUCTION`; app never connects to analytics DB as superuser.
- [ ] RLS verified on all 9 tables (`unset app.tenant_id` returns 0 rows).
- [ ] Backups scheduled: snapshot `/app/data` (SQLite state DB) or `pg_dump --format=custom` (PostgreSQL), and periodically test restores.
- [ ] Health checks monitored: `/api/v1/health` (liveness) and `/api/v1/health/ready` (readiness).
- [ ] Rate limits (`RATE_LIMIT_PER_MINUTE`, `QUERY_RATE_LIMIT_PER_MINUTE`) and timeouts (`QUERY_TIMEOUT_SECONDS=5.0`) tuned for workload.
- [ ] Automated CI green (`.github/workflows/ci.yml`: Ruff, pytest, eval check, tsc, ESLint, Vitest, Next.js build, secret scan, Compose check, dependency audits).
- [ ] Structured JSON logs exported to SIEM/log sink; confirm redaction of DSNs, cookies, tokens, and PII.
