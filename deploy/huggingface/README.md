---
title: SentinelSQL API
emoji: 🛡️
colorFrom: teal
colorTo: gray
sdk: docker
app_port: 7860
pinned: false
short_description: Guardrailed Text-to-SQL AI Agent API (FastAPI + SQLGlot)
---

# SentinelSQL API (Hugging Face Docker Space)

FastAPI backend for **SentinelSQL** — a Text-to-SQL AI agent with deterministic `sqlglot` AST validation, column-level RBAC, tenant isolation rewriting, prompt-injection scanning, and read-only SQLite/PostgreSQL/MySQL execution.

## Demo Sandbox Notice
With no LLM API key set, this Space runs in **Demo Mode (Deterministic Engine)** against a synthetic 9-table SQLite database (`seed=42`, two isolated tenants: `acme_global` and `nordic_retail`). Never connect real production databases when `ENABLE_DEMO_AUTH=true`.

## Required Space Secrets / Variables
Configure these under **Settings → Variables and secrets** in your Hugging Face Space (never commit secrets):

- `JWT_SECRET_KEY` *(Secret)*: 48+ random chars (`python -c "import secrets; print(secrets.token_urlsafe(48))"`)
- `CREDENTIALS_ENCRYPTION_KEY` *(Secret)*: Fernet key (`python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`)
- `APP_ENV`: `development` *(required only for synthetic demo-auth sandbox; use `production` + `ENABLE_DEMO_AUTH=false` for real data)*
- `ENABLE_DEMO_AUTH`: `true` *(synthetic demo accounts only)*
- `COOKIE_SECURE`: `true` *(HF Spaces & Vercel both serve HTTPS)*
- `CORS_ALLOWED_ORIGINS`: `https://<your-project>.vercel.app`
- `ALLOWED_DB_HOSTS`: *(leave empty so custom external DB connections fail closed)*
- Optional live LLM secrets: `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` / `GEMINI_API_KEY` + `DEFAULT_LLM_PROVIDER`

## Health Check
`GET /api/v1/health`
