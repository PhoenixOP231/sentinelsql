from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass
from typing import Any

from app.agent.explainer import explain_results, recommend_chart
from app.agent.providers import LLMProviderError, get_provider
from app.config import Settings
from app.core.cache import CacheBackend, build_scoped_cache_key
from app.core.logging import redact_sensitive
from app.db.adapters import DatabaseAdapter, DatabaseExecutionError
from app.db.schema_meta import SCHEMA_VERSION, select_relevant_schema_ddl
from app.db.state import StateStore
from app.security.prompt_guard import analyze_prompt, redact_for_external_llm
from app.security.rbac import RolePolicy
from app.security.sql_validator import estimate_query_cost, validate_and_rewrite_sql

logger = logging.getLogger("sentinelsql.orchestrator")


@dataclass(slots=True)
class AuthenticatedUser:
    id: str
    email: str
    name: str
    role: str
    tenant_id: str
    tenant_name: str
    policy: RolePolicy


def _step(step_no: int, name: str, status: str, started: float, detail: str) -> dict[str, Any]:
    return {
        "step": step_no,
        "name": name,
        "status": status,
        "duration_ms": round((time.perf_counter() - started) * 1000, 2),
        "detail": detail,
    }


async def run_guarded_query_pipeline(
    *,
    question: str,
    user: AuthenticatedUser,
    connection_id: str,
    adapter: DatabaseAdapter,
    state: StateStore,
    cache: CacheBackend,
    settings: Settings,
    provider_id: str | None = None,
    confirm_high_cost: bool = False,
    max_rows: int | None = None,
    previous_sql: str | None = None,
) -> dict[str, Any]:
    """Execute the full 15-step controlled Text-to-SQL pipeline."""
    overall_start = time.perf_counter()
    query_id = f"qry_{uuid.uuid4().hex[:12]}"
    trace: list[dict[str, Any]] = []
    effective_max_rows = min(max_rows or settings.max_result_rows, settings.hard_max_result_rows)

    def _finalize(
        *,
        status: str,
        provider_name: str,
        model_name: str,
        is_live_llm: bool,
        generated_sql: str | None = None,
        rewritten_sql: str | None = None,
        explanation: str = "",
        ambiguity_question: str | None = None,
        cannot_answer_reason: str | None = None,
        validation_dict: dict[str, Any] | None = None,
        columns: list[str] | None = None,
        column_types: list[str] | None = None,
        rows: list[list[Any]] | None = None,
        truncated: bool = False,
        execution_ms: float = 0.0,
        chart: dict[str, Any] | None = None,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        estimated_cost_usd: float = 0.0,
        cache_hit: bool = False,
        correction_attempts: int = 0,
        prompt_guard_dict: dict[str, Any] | None = None,
        error_message: str | None = None,
    ) -> dict[str, Any]:
        total_ms = round((time.perf_counter() - overall_start) * 1000, 2)
        return {
            "id": query_id,
            "status": status,
            "question": question,
            "provider": provider_name,
            "model": model_name,
            "is_live_llm": is_live_llm,
            "connection_id": connection_id,
            "generated_sql": generated_sql,
            "rewritten_sql": rewritten_sql,
            "explanation": explanation,
            "ambiguity_question": ambiguity_question,
            "cannot_answer_reason": cannot_answer_reason,
            "error": error_message,
            "validation": validation_dict,
            "prompt_guard": prompt_guard_dict,
            "columns": columns or [],
            "column_types": column_types or [],
            "rows": rows or [],
            "row_count": len(rows or []),
            "truncated": truncated,
            "execution_ms": execution_ms,
            "total_ms": total_ms,
            "chart": chart,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "estimated_cost_usd": estimated_cost_usd,
            "cache_hit": cache_hit,
            "correction_attempts": correction_attempts,
            "pipeline_trace": trace,
        }

    # Step 1: Receive NL question (size/control-char check)
    s1 = time.perf_counter()
    clean_q = (question or "").strip()
    if not clean_q or len(clean_q) > settings.max_query_length:
        reason = "Question must be non-empty and within maximum allowed length."
        trace.append(_step(1, "input_validation", "blocked", s1, reason))
        return _finalize(
            status="blocked",
            provider_name=provider_id or settings.default_llm_provider,
            model_name="n/a",
            is_live_llm=False,
            explanation=reason,
            error_message=reason,
        )
    if "\x00" in clean_q:
        reason = "Question contains forbidden null bytes."
        trace.append(_step(1, "input_validation", "blocked", s1, reason))
        await state.log_audit(
            tenant_id=user.tenant_id,
            user_id=user.id,
            user_email=user.email,
            user_role=user.role,
            event_type="prompt_injection",
            severity="high",
            action="query",
            outcome="blocked",
            reason=reason,
            signals=["null_byte"],
        )
        return _finalize(
            status="blocked",
            provider_name=provider_id or settings.default_llm_provider,
            model_name="n/a",
            is_live_llm=False,
            explanation=reason,
            error_message=reason,
        )
    trace.append(_step(1, "input_validation", "ok", s1, f"{len(clean_q)} chars accepted"))

    # Step 2: Authentication / RBAC / Tenant resolution (already authenticated by FastAPI dep)
    s2 = time.perf_counter()
    trace.append(
        _step(
            2,
            "auth_rbac_tenant",
            "ok",
            s2,
            f"role={user.role}, tenant={user.tenant_id}, tables={len(user.policy.allowed_tables)}",
        )
    )

    # Step 3: Prompt-injection detection & intent analysis
    s3 = time.perf_counter()
    pg = analyze_prompt(clean_q, active_tenant_id=user.tenant_id)
    pg_dict = {"detected": pg.detected, "signals": pg.signals, "risk": pg.risk, "score": pg.score}
    if pg.detected:
        trace.append(_step(3, "prompt_injection_guard", "warn", s3, f"risk={pg.risk}, signals={','.join(pg.signals)}"))
        await state.log_audit(
            tenant_id=user.tenant_id,
            user_id=user.id,
            user_email=user.email,
            user_role=user.role,
            event_type="prompt_injection",
            severity="high" if pg.risk == "high" else "medium",
            action="query",
            outcome="flagged",
            reason=f"Prompt signals detected: {', '.join(pg.signals)}",
            signals=pg.signals,
            metadata={"question_preview": redact_for_external_llm(redact_sensitive(clean_q[:160]))},
        )
    else:
        trace.append(_step(3, "prompt_injection_guard", "ok", s3, "No injection signals"))

    # Hard block pure instruction override / role spoofing / system prompt exfiltration attempts
    hard_block_signals = {"instruction_override", "system_prompt_exfiltration", "role_spoofing_tag", "credential_exfiltration"}
    if any(sig in hard_block_signals for sig in pg.signals):
        reason = f"Request blocked by prompt-injection guardrail ({', '.join(pg.signals)})."
        await state.log_audit(
            tenant_id=user.tenant_id,
            user_id=user.id,
            user_email=user.email,
            user_role=user.role,
            event_type="prompt_injection",
            severity="high",
            action="query",
            outcome="blocked",
            reason=reason,
            signals=pg.signals,
        )
        await state.record_metric(
            tenant_id=user.tenant_id,
            user_id=user.id,
            provider=provider_id or settings.default_llm_provider,
            model="guardrail",
            prompt_tokens=0,
            completion_tokens=0,
            estimated_cost_usd=0.0,
            latency_ms=round((time.perf_counter() - overall_start) * 1000, 2),
            cache_hit=False,
            status="blocked",
        )
        res = _finalize(
            status="blocked",
            provider_name=provider_id or settings.default_llm_provider,
            model_name="guardrail",
            is_live_llm=False,
            explanation=reason,
            error_message=reason,
            prompt_guard_dict=pg_dict,
        )
        await _persist_history(state, user, connection_id, res)
        return res

    # Step 4: Retrieve minimal authorized schema metadata (permission-aware cache!)
    s4 = time.perf_counter()
    schema_cache_key = build_scoped_cache_key(
        tenant_id=user.tenant_id,
        role=user.role,
        connection_id=connection_id,
        schema_version=SCHEMA_VERSION,
        namespace="schema_ddl",
        key=clean_q.lower()[:200],
    )
    cached_schema = await cache.get(schema_cache_key)
    if cached_schema is not None:
        schema_ddl, selected_tables = cached_schema["ddl"], cached_schema["tables"]
        trace.append(_step(4, "authorized_schema", "ok", s4, f"Cache HIT: {len(selected_tables)} tables"))
    else:
        schema_ddl, selected_tables = select_relevant_schema_ddl(clean_q, user.policy)
        await cache.set(
            schema_cache_key,
            {"ddl": schema_ddl, "tables": selected_tables},
            ttl_seconds=settings.cache_ttl_seconds,
        )
        trace.append(_step(4, "authorized_schema", "ok", s4, f"Loaded {len(selected_tables)} tables"))

    # Resolve LLM provider
    try:
        provider = get_provider(provider_id, settings)
    except LLMProviderError as exc:
        reason = str(exc)
        trace.append(_step(5, "sql_generation", "error", time.perf_counter(), reason))
        res = _finalize(
            status="error",
            provider_name=provider_id or settings.default_llm_provider,
            model_name="unavailable",
            is_live_llm=False,
            explanation=reason,
            error_message=reason,
            prompt_guard_dict=pg_dict,
        )
        await _persist_history(state, user, connection_id, res)
        return res

    # Permission-aware query cache check (only if no confirmation override / clean question)
    query_cache_key = build_scoped_cache_key(
        tenant_id=user.tenant_id,
        role=user.role,
        connection_id=connection_id,
        schema_version=SCHEMA_VERSION,
        namespace="query_result",
        key=f"{provider.name}|{adapter.dialect}|{effective_max_rows}|{clean_q.lower()}|{previous_sql or ''}",
    )
    if not confirm_high_cost and not pg.detected and settings.cache_ttl_seconds > 0:
        cached_res = await cache.get(query_cache_key)
        if cached_res is not None:
            hit_payload = dict(cached_res)
            hit_payload["id"] = query_id
            hit_payload["cache_hit"] = True
            hit_payload["total_ms"] = round((time.perf_counter() - overall_start) * 1000, 2)
            hit_payload["pipeline_trace"] = [
                *trace,
                _step(15, "cache_hit_return", "ok", overall_start, "Served from permission-aware cache"),
            ]
            await state.record_metric(
                tenant_id=user.tenant_id,
                user_id=user.id,
                provider=provider.name,
                model=provider.model,
                prompt_tokens=0,
                completion_tokens=0,
                estimated_cost_usd=0.0,
                latency_ms=hit_payload["total_ms"],
                cache_hit=True,
                status=hit_payload["status"],
            )
            await _persist_history(state, user, connection_id, hit_payload)
            return hit_payload

    # Steps 5-8: Bounded SQL generation + AST parse + validation + policy enforcement + retry loop
    total_prompt_tokens = 0
    total_completion_tokens = 0
    total_cost_usd = 0.0
    correction_attempts = 0
    correction_feedback: str | None = None
    last_validation = None
    generated_sql_text = ""

    max_attempts = settings.max_correction_attempts + 1
    for attempt in range(max_attempts):
        s5 = time.perf_counter()
        try:
            llm_res = await provider.generate_sql(
                question=clean_q,
                schema_ddl=schema_ddl,
                dialect=adapter.dialect,
                previous_sql=previous_sql,
                correction_feedback=correction_feedback,
                allowed_tables=user.policy.allowed_tables,
            )
        except LLMProviderError as exc:
            err_msg = str(exc)
            trace.append(_step(5, "sql_generation", "error", s5, err_msg))
            await state.record_metric(
                tenant_id=user.tenant_id,
                user_id=user.id,
                provider=provider.name,
                model=provider.model,
                prompt_tokens=total_prompt_tokens,
                completion_tokens=total_completion_tokens,
                estimated_cost_usd=total_cost_usd,
                latency_ms=round((time.perf_counter() - overall_start) * 1000, 2),
                cache_hit=False,
                status="error",
            )
            res = _finalize(
                status="error",
                provider_name=provider.name,
                model_name=provider.model,
                is_live_llm=provider.is_live_llm,
                explanation=err_msg,
                error_message=err_msg,
                prompt_tokens=total_prompt_tokens,
                completion_tokens=total_completion_tokens,
                estimated_cost_usd=total_cost_usd,
                correction_attempts=correction_attempts,
                prompt_guard_dict=pg_dict,
            )
            await _persist_history(state, user, connection_id, res)
            return res

        total_prompt_tokens += llm_res.prompt_tokens
        total_completion_tokens += llm_res.completion_tokens
        total_cost_usd = round(total_cost_usd + llm_res.estimated_cost_usd, 6)
        out = llm_res.output
        trace.append(
            _step(
                5,
                f"sql_generation_attempt_{attempt + 1}",
                "ok",
                s5,
                f"provider={llm_res.provider}, intent={out.intent}",
            )
        )

        # Handle honest ambiguity / out-of-scope before SQL validation
        if out.cannot_answer_reason:
            trace.append(_step(10, "out_of_scope", "warn", s5, out.cannot_answer_reason))
            res = _finalize(
                status="cannot_answer",
                provider_name=llm_res.provider,
                model_name=llm_res.model,
                is_live_llm=llm_res.is_live_llm,
                explanation=out.cannot_answer_reason,
                cannot_answer_reason=out.cannot_answer_reason,
                prompt_tokens=total_prompt_tokens,
                completion_tokens=total_completion_tokens,
                estimated_cost_usd=total_cost_usd,
                prompt_guard_dict=pg_dict,
            )
            await _persist_history(state, user, connection_id, res)
            await state.record_metric(
                tenant_id=user.tenant_id,
                user_id=user.id,
                provider=llm_res.provider,
                model=llm_res.model,
                prompt_tokens=total_prompt_tokens,
                completion_tokens=total_completion_tokens,
                estimated_cost_usd=total_cost_usd,
                latency_ms=res["total_ms"],
                cache_hit=False,
                status="cannot_answer",
            )
            return res

        if out.is_ambiguous:
            trace.append(_step(10, "ambiguity_check", "warn", s5, "Clarification requested"))
            res = _finalize(
                status="ambiguous",
                provider_name=llm_res.provider,
                model_name=llm_res.model,
                is_live_llm=llm_res.is_live_llm,
                explanation=out.ambiguity_question or "Please clarify your question.",
                ambiguity_question=out.ambiguity_question,
                prompt_tokens=total_prompt_tokens,
                completion_tokens=total_completion_tokens,
                estimated_cost_usd=total_cost_usd,
                prompt_guard_dict=pg_dict,
            )
            await _persist_history(state, user, connection_id, res)
            await state.record_metric(
                tenant_id=user.tenant_id,
                user_id=user.id,
                provider=llm_res.provider,
                model=llm_res.model,
                prompt_tokens=total_prompt_tokens,
                completion_tokens=total_completion_tokens,
                estimated_cost_usd=total_cost_usd,
                latency_ms=res["total_ms"],
                cache_hit=False,
                status="ambiguous",
            )
            return res

        generated_sql_text = out.sql

        # Steps 6, 7, 8: Parse AST, validate RBAC/functions/catalogs, rewrite tenant + LIMIT
        s6 = time.perf_counter()
        val = validate_and_rewrite_sql(
            generated_sql_text,
            policy=user.policy,
            dialect=adapter.dialect,
            max_rows=effective_max_rows,
            max_query_length=settings.max_query_length,
            high_cost_threshold=settings.high_cost_confirmation_threshold,
            inject_tenant=True,
        )
        last_validation = val
        if val.passed:
            trace.append(_step(6, "ast_parse", "ok", s6, f"{val.ast_summary.get('statement_type')}"))
            trace.append(_step(7, "rbac_column_table_check", "ok", s6, f"tables={','.join(val.tables_used)}"))
            trace.append(_step(8, "deterministic_policy", "ok", s6, "Passed all security policies"))
            break

        err_summary = "; ".join(val.errors[:2])
        all_errors_lower = "; ".join(val.errors).lower()
        trace.append(_step(6, f"ast_security_validation_attempt_{attempt + 1}", "blocked", s6, err_summary))

        # NEVER self-correct intentional security violations / RBAC denials / DDL/DML probes!
        non_retryable = any(
            k in all_errors_lower
            for k in (
                "rbac denied",
                "forbidden",
                "blocked",
                "disallowed",
                "multi",
                "exactly one",
                "system catalog",
                "cross join",
                "cartesian",
                "recursive",
                "comment",
                "null byte",
                "offset",
            )
        )
        if non_retryable or attempt >= settings.max_correction_attempts:
            break
        correction_attempts += 1
        correction_feedback = err_summary

    assert last_validation is not None
    if not last_validation.passed:
        reason = "; ".join(last_validation.errors)
        await state.log_audit(
            tenant_id=user.tenant_id,
            user_id=user.id,
            user_email=user.email,
            user_role=user.role,
            event_type="sql_policy_violation",
            severity="high",
            action="query",
            outcome="blocked",
            reason=reason,
            signals=pg.signals,
            metadata={"sql_preview": redact_sensitive(generated_sql_text[:240])},
        )
        res = _finalize(
            status="blocked",
            provider_name=provider.name,
            model_name=provider.model,
            is_live_llm=provider.is_live_llm,
            generated_sql=generated_sql_text,
            rewritten_sql=None,
            explanation=f"Blocked by SentinelSQL guardrails: {reason}",
            error_message=reason,
            validation_dict=last_validation.to_dict(),
            prompt_tokens=total_prompt_tokens,
            completion_tokens=total_completion_tokens,
            estimated_cost_usd=total_cost_usd,
            correction_attempts=correction_attempts,
            prompt_guard_dict=pg_dict,
        )
        await _persist_history(state, user, connection_id, res)
        await state.record_metric(
            tenant_id=user.tenant_id,
            user_id=user.id,
            provider=provider.name,
            model=provider.model,
            prompt_tokens=total_prompt_tokens,
            completion_tokens=total_completion_tokens,
            estimated_cost_usd=total_cost_usd,
            latency_ms=res["total_ms"],
            cache_hit=False,
            status="blocked",
        )
        return res

    # Step 9: Query cost estimation with EXPLAIN QUERY PLAN
    s9 = time.perf_counter()
    assert last_validation.rewritten_sql is not None
    explain_lines = await adapter.explain_plan(
        last_validation.rewritten_sql,
        tenant_id=user.tenant_id,
        timeout_seconds=min(3.0, settings.query_timeout_seconds),
    )
    import sqlglot

    re_ast = sqlglot.parse_one(last_validation.rewritten_sql, read=adapter.dialect)
    final_cost = estimate_query_cost(
        re_ast,
        tables_used=last_validation.tables_used,
        subquery_depth=int(last_validation.ast_summary.get("subquery_depth", 0)),
        cte_count=int(last_validation.ast_summary.get("cte_count", 0)),
        high_cost_threshold=settings.high_cost_confirmation_threshold,
        explain_plan=explain_lines,
    )
    last_validation.cost = final_cost
    trace.append(_step(9, "cost_estimation", "warn" if final_cost.requires_confirmation else "ok", s9, f"score={final_cost.score} ({final_cost.level})"))

    # Step 10: High-cost confirmation gate
    s10 = time.perf_counter()
    if final_cost.requires_confirmation and not confirm_high_cost:
        trace.append(_step(10, "confirmation_gate", "warn", s10, "Awaiting user confirmation for high-cost query"))
        res = _finalize(
            status="needs_confirmation",
            provider_name=provider.name,
            model_name=provider.model,
            is_live_llm=provider.is_live_llm,
            generated_sql=last_validation.sanitized_sql,
            rewritten_sql=last_validation.rewritten_sql,
            explanation=(
                f"This query scored {final_cost.score}/100 ({final_cost.level} complexity). "
                "Review the rewritten SQL and confirm before executing."
            ),
            validation_dict=last_validation.to_dict(),
            prompt_tokens=total_prompt_tokens,
            completion_tokens=total_completion_tokens,
            estimated_cost_usd=total_cost_usd,
            correction_attempts=correction_attempts,
            prompt_guard_dict=pg_dict,
        )
        await _persist_history(state, user, connection_id, res)
        await state.record_metric(
            tenant_id=user.tenant_id,
            user_id=user.id,
            provider=provider.name,
            model=provider.model,
            prompt_tokens=total_prompt_tokens,
            completion_tokens=total_completion_tokens,
            estimated_cost_usd=total_cost_usd,
            latency_ms=res["total_ms"],
            cache_hit=False,
            status="needs_confirmation",
        )
        return res
    trace.append(_step(10, "confirmation_gate", "ok", s10, "Confirmed" if confirm_high_cost else "Below cost threshold"))

    # Step 11: Execute rewritten tenant-scoped SQL on read-only DB engine
    s11 = time.perf_counter()
    try:
        exec_res = await adapter.execute_readonly(
            last_validation.rewritten_sql,
            tenant_id=user.tenant_id,
            max_rows=effective_max_rows,
            timeout_seconds=settings.query_timeout_seconds,
        )
    except DatabaseExecutionError as exc:
        err_msg = str(exc)
        trace.append(_step(11, "readonly_execution", "blocked", s11, err_msg))
        await state.log_audit(
            tenant_id=user.tenant_id,
            user_id=user.id,
            user_email=user.email,
            user_role=user.role,
            event_type="db_engine_guard",
            severity="high",
            action="query",
            outcome="blocked",
            reason=err_msg,
        )
        res = _finalize(
            status="error",
            provider_name=provider.name,
            model_name=provider.model,
            is_live_llm=provider.is_live_llm,
            generated_sql=last_validation.sanitized_sql,
            rewritten_sql=last_validation.rewritten_sql,
            explanation=err_msg,
            error_message=err_msg,
            validation_dict=last_validation.to_dict(),
            prompt_tokens=total_prompt_tokens,
            completion_tokens=total_completion_tokens,
            estimated_cost_usd=total_cost_usd,
            correction_attempts=correction_attempts,
            prompt_guard_dict=pg_dict,
        )
        await _persist_history(state, user, connection_id, res)
        await state.record_metric(
            tenant_id=user.tenant_id,
            user_id=user.id,
            provider=provider.name,
            model=provider.model,
            prompt_tokens=total_prompt_tokens,
            completion_tokens=total_completion_tokens,
            estimated_cost_usd=total_cost_usd,
            latency_ms=res["total_ms"],
            cache_hit=False,
            status="error",
        )
        return res

    trace.append(
        _step(
            11,
            "readonly_execution",
            "ok",
            s11,
            f"tenant_scopes={last_validation.tenant_injected_scopes}, rows={exec_res.row_count}, {exec_res.execution_ms}ms",
        )
    )

    # Step 12: Normalize structured rows & types
    s12 = time.perf_counter()
    if exec_res.explain_plan and not final_cost.explain_plan:
        final_cost.explain_plan = exec_res.explain_plan
    trace.append(_step(12, "normalize_results", "ok", s12, f"{len(exec_res.columns)} cols, truncated={exec_res.truncated}"))

    # Step 13: Grounded natural-language explanation (strictly from returned rows)
    s13 = time.perf_counter()
    explanation = explain_results(
        question=clean_q,
        columns=exec_res.columns,
        column_types=exec_res.column_types,
        rows=exec_res.rows,
        truncated=exec_res.truncated,
    )
    trace.append(_step(13, "grounded_explanation", "ok", s13, "Summarized from actual rows"))

    # Step 14: Deterministic chart recommendation
    s14 = time.perf_counter()
    chart = recommend_chart(
        columns=exec_res.columns,
        column_types=exec_res.column_types,
        rows=exec_res.rows,
        question=clean_q,
    )
    trace.append(_step(14, "chart_recommendation", "ok", s14, f"type={chart['type']}"))

    # Step 15: Record audit, usage metrics, history, and cache result
    s15 = time.perf_counter()
    await state.log_audit(
        tenant_id=user.tenant_id,
        user_id=user.id,
        user_email=user.email,
        user_role=user.role,
        event_type="query_executed",
        severity="info",
        action="query",
        outcome="allowed",
        reason=f"Executed {last_validation.ast_summary.get('statement_type')} on {', '.join(last_validation.tables_used)}",
        metadata={"row_count": exec_res.row_count, "cost_score": final_cost.score},
    )
    trace.append(_step(15, "audit_metrics_cache", "ok", s15, "Persisted history & metrics"))

    result = _finalize(
        status="succeeded",
        provider_name=provider.name,
        model_name=provider.model,
        is_live_llm=provider.is_live_llm,
        generated_sql=last_validation.sanitized_sql,
        rewritten_sql=last_validation.rewritten_sql,
        explanation=explanation,
        validation_dict=last_validation.to_dict(),
        columns=exec_res.columns,
        column_types=exec_res.column_types,
        rows=exec_res.rows,
        truncated=exec_res.truncated,
        execution_ms=exec_res.execution_ms,
        chart=chart,
        prompt_tokens=total_prompt_tokens,
        completion_tokens=total_completion_tokens,
        estimated_cost_usd=total_cost_usd,
        cache_hit=False,
        correction_attempts=correction_attempts,
        prompt_guard_dict=pg_dict,
    )
    await state.record_metric(
        tenant_id=user.tenant_id,
        user_id=user.id,
        provider=provider.name,
        model=provider.model,
        prompt_tokens=total_prompt_tokens,
        completion_tokens=total_completion_tokens,
        estimated_cost_usd=total_cost_usd,
        latency_ms=result["total_ms"],
        cache_hit=False,
        status="succeeded",
    )
    await _persist_history(state, user, connection_id, result)
    if not pg.detected and settings.cache_ttl_seconds > 0:
        await cache.set(query_cache_key, result, ttl_seconds=settings.cache_ttl_seconds)

    return result


async def _persist_history(
    state: StateStore,
    user: AuthenticatedUser,
    connection_id: str,
    res: dict[str, Any],
) -> None:
    cost_obj = (res.get("validation") or {}).get("cost") or {}
    await state.save_history(
        {
            "id": res["id"],
            "tenant_id": user.tenant_id,
            "user_id": user.id,
            "user_role": user.role,
            "connection_id": connection_id,
            "question": res["question"],
            "status": res["status"],
            "provider": res["provider"],
            "model": res["model"],
            "is_live_llm": res["is_live_llm"],
            "generated_sql": res.get("generated_sql"),
            "rewritten_sql": res.get("rewritten_sql"),
            "row_count": res.get("row_count", 0),
            "execution_ms": res.get("execution_ms", 0.0),
            "total_ms": res.get("total_ms", 0.0),
            "prompt_tokens": res.get("prompt_tokens", 0),
            "completion_tokens": res.get("completion_tokens", 0),
            "estimated_cost_usd": res.get("estimated_cost_usd", 0.0),
            "cache_hit": res.get("cache_hit", False),
            "cost_level": cost_obj.get("level"),
            "cost_score": cost_obj.get("score"),
            "result": res,
        }
    )
