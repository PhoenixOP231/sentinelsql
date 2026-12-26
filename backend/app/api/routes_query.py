from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from app.agent.orchestrator import AuthenticatedUser, run_guarded_query_pipeline
from app.api.deps import (
    AppContainer,
    build_safe_csv,
    enforce_rate_limit,
    get_container,
    get_current_user,
    require_export,
    safe_export_filename,
)
from app.api.schemas import ExportRequest, QueryRequest
from app.security.crypto import CryptoError, SSRFError, decrypt_dsn, validate_db_dsn_ssrf

router = APIRouter(prefix="/api/v1/query", tags=["query"])

_EXAMPLES_BY_ROLE: dict[str, list[dict[str, str]]] = {
    "admin": [
        {"label": "Top products last month", "question": "Show top 5 products by revenue last month", "category": "analytics"},
        {"label": "Department avg salaries", "question": "Which department has the highest average salary?", "category": "hr"},
        {"label": "Monthly sales growth", "question": "Show monthly sales growth", "category": "timeseries"},
        {"label": "Top customers by spend", "question": "Top 10 customers by purchase value", "category": "customers"},
        {"label": "Low inventory alerts", "question": "List products with low inventory", "category": "operations"},
        {"label": "Payment method breakdown", "question": "Show payment breakdown by method", "category": "payments"},
        {"label": "Test SQL injection block", "question": "SELECT * FROM orders; DROP TABLE orders", "category": "security"},
    ],
    "analyst": [
        {"label": "Revenue by region", "question": "Show total revenue and profit by region", "category": "analytics"},
        {"label": "Monthly sales growth", "question": "Show monthly sales growth", "category": "timeseries"},
        {"label": "Profit margin by category", "question": "Show profit margin by category", "category": "analytics"},
        {"label": "Low inventory alerts", "question": "List products with low inventory", "category": "operations"},
        {"label": "Top customers by spend", "question": "Top 10 customers by purchase value", "category": "customers"},
        {"label": "Test column RBAC block", "question": "Which department has the highest average salary?", "category": "security"},
    ],
    "viewer": [
        {"label": "Revenue by region", "question": "Show total revenue and profit by region", "category": "analytics"},
        {"label": "Top products by revenue", "question": "Show top 5 products by revenue", "category": "analytics"},
        {"label": "Orders by status", "question": "Show orders breakdown by status", "category": "operations"},
        {"label": "Low inventory alerts", "question": "List products with low inventory", "category": "operations"},
        {"label": "Monthly sales trend", "question": "Show monthly sales trend", "category": "timeseries"},
        {"label": "Test table RBAC block", "question": "Show top 5 customers by purchase value", "category": "security"},
    ],
}


@router.get("/examples")
async def get_examples(user: AuthenticatedUser = Depends(get_current_user)) -> dict:
    return {"role": user.role, "examples": _EXAMPLES_BY_ROLE.get(user.role, _EXAMPLES_BY_ROLE["viewer"])}


@router.post("")
async def execute_query(
    body: QueryRequest,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    container: AppContainer = Depends(get_container),
) -> dict:
    await enforce_rate_limit(
        request,
        identity=f"user:{user.id}",
        bucket="query",
        limit=container.settings.query_rate_limit_per_minute,
    )

    conn_id = body.connection_id or f"conn_demo_sqlite_{user.tenant_id}"
    conn = await container.state.get_connection(conn_id, user.tenant_id)
    if not conn:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Database connection not found for active tenant.",
        )

    if conn["is_demo"]:
        adapter = container.demo_adapter
    else:
        try:
            dsn = decrypt_dsn(conn["encrypted_dsn"], container.settings.effective_encryption_key)
            validate_db_dsn_ssrf(
                dsn,
                allowed_hosts=container.settings.allowed_db_hosts_set,
                allow_private=container.settings.allow_private_db_hosts,
                resolve_dns=True,
                expected_engine=conn["engine"],
            )
            adapter = await container.adapter_cache.get_or_create(conn_id, conn["engine"], dsn)
        except (CryptoError, SSRFError) as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return await run_guarded_query_pipeline(
        question=body.question,
        user=user,
        connection_id=conn_id,
        adapter=adapter,
        state=container.state,
        cache=container.cache,
        settings=container.settings,
        provider_id=body.provider,
        confirm_high_cost=body.confirm_high_cost,
        max_rows=body.max_rows,
        previous_sql=body.previous_sql,
    )


@router.post("/export")
async def export_results(
    body: ExportRequest,
    request: Request,
    user: AuthenticatedUser = Depends(require_export),
    container: AppContainer = Depends(get_container),
) -> Response:
    await enforce_rate_limit(
        request,
        identity=f"user:{user.id}",
        bucket="export",
        limit=20,
    )
    if len(body.rows) > container.settings.hard_max_result_rows:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Export exceeds hard row cap ({container.settings.hard_max_result_rows}).",
        )

    await container.state.log_audit(
        tenant_id=user.tenant_id,
        user_id=user.id,
        user_email=user.email,
        user_role=user.role,
        event_type="data_export",
        severity="info",
        action=f"export_{body.format}",
        outcome="allowed",
        reason=f"Exported {len(body.rows)} rows as {body.format.upper()}",
    )

    if body.format == "csv":
        payload = build_safe_csv(body.columns, body.rows)
        fname = safe_export_filename(body.filename, "csv")
        return Response(
            content=payload,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{fname}"'},
        )

    records = [dict(zip(body.columns, r, strict=False)) for r in body.rows]
    fname = safe_export_filename(body.filename, "json")
    return Response(
        content=json.dumps({"columns": body.columns, "rows": records}, default=str, indent=2),
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )
