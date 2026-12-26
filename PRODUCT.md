# SentinelSQL — Product Truth

> Explicit-brief assumptions labeled below because the user authorized autonomous end-to-end execution without interactive interviews.

- **Product Name:** SentinelSQL
- **Purpose:** Production-oriented Text-to-SQL AI Agent with deterministic, defense-in-depth security guardrails, safe read-only SQL execution, and an enterprise business analytics web workbench.
- **Primary Users (Operate mode):**
  - Business Analysts asking natural-language questions against enterprise sales, product, inventory, customer, HR, and finance data.
  - Security / Data Engineers inspecting AST validation, RBAC filtering, tenant isolation, prompt-injection detections, query cost plans, and audit trails.
  - Platform Administrators managing database connections, permissions, LLM providers, usage costs, and security policies.
- **Mode:** Operate (workbench/analytics dashboard — clarity, precision, scanability, density, restraint; light-first daylight enterprise theme with full dark mode).
- **Explicit Demo Disclosure:** Because no external LLM API key is configured in the local environment, the application defaults to an explicitly labeled **Demo Mode (Deterministic Engine)** backed by a real SQLite synthetic business database (`acme_global` and `nordic_retail` tenants). Live LLM providers (`openai`, `anthropic`, `gemini`, `ollama` / OpenAI-compatible) are supported natively via environment variables and never simulated as live calls.
- **Non-Goals:** No arbitrary write/DDL SQL execution, no unauthenticated DB access, no speculative multi-agent LLM swarms at runtime, no paid cloud provisioning.
