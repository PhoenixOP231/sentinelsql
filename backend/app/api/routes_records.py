from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.agent.orchestrator import AuthenticatedUser
from app.api.deps import AppContainer, enforce_rate_limit, get_container, get_current_user
from app.api.schemas import SaveQueryRequest

router = APIRouter(prefix="/api/v1", tags=["records"])


@router.get("/history")
async def list_history(
    request: Request,
    limit: int = Query(default=50, ge=1, le=200),
    user: AuthenticatedUser = Depends(get_current_user),
    container: AppContainer = Depends(get_container),
) -> dict:
    await enforce_rate_limit(
        request,
        identity=f"user:{user.id}",
        bucket="history",
        limit=container.settings.rate_limit_per_minute,
    )
    items = await container.state.list_history(
        tenant_id=user.tenant_id,
        user_id=user.id,
        is_admin=(user.policy.audit_scope == "tenant"),
        limit=limit,
    )
    return {"items": items, "scope": user.policy.audit_scope}


@router.get("/history/{history_id}")
async def get_history_item(
    history_id: str,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    container: AppContainer = Depends(get_container),
) -> dict:
    await enforce_rate_limit(
        request,
        identity=f"user:{user.id}",
        bucket="history",
        limit=container.settings.rate_limit_per_minute,
    )
    item = await container.state.get_history_item(
        history_id=history_id,
        tenant_id=user.tenant_id,
        user_id=user.id,
        is_admin=(user.policy.audit_scope == "tenant"),
    )
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="History record not found.")
    return item


@router.get("/saved-queries")
async def list_saved_queries(
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    container: AppContainer = Depends(get_container),
) -> dict:
    await enforce_rate_limit(
        request,
        identity=f"user:{user.id}",
        bucket="saved_queries",
        limit=container.settings.rate_limit_per_minute,
    )
    items = await container.state.list_saved_queries(user.tenant_id, user.id)
    return {"items": items}


@router.post("/saved-queries", status_code=status.HTTP_201_CREATED)
async def create_saved_query(
    body: SaveQueryRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    container: AppContainer = Depends(get_container),
) -> dict:
    saved = await container.state.create_saved_query(
        tenant_id=user.tenant_id,
        user_id=user.id,
        title=body.title.strip(),
        question=body.question.strip(),
        sql_text=body.sql_text.strip(),
        tags=[t.strip()[:24] for t in body.tags if t.strip()],
    )
    return {"item": saved}


@router.delete("/saved-queries/{saved_id}")
async def delete_saved_query(
    saved_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    container: AppContainer = Depends(get_container),
) -> dict:
    deleted = await container.state.delete_saved_query(saved_id, user.tenant_id, user.id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Saved query not found.")
    return {"status": "deleted", "id": saved_id}


@router.get("/audit")
async def list_audit_events(
    request: Request,
    severity: str | None = Query(default=None),
    outcome: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=300),
    user: AuthenticatedUser = Depends(get_current_user),
    container: AppContainer = Depends(get_container),
) -> dict:
    await enforce_rate_limit(
        request,
        identity=f"user:{user.id}",
        bucket="audit",
        limit=container.settings.rate_limit_per_minute,
    )
    events = await container.state.list_audit_events(
        tenant_id=user.tenant_id,
        user_id=user.id,
        scope=user.policy.audit_scope,
        severity=severity,
        outcome=outcome,
        limit=limit,
    )
    return {"scope": user.policy.audit_scope, "events": events}


@router.get("/metrics/summary")
async def metrics_summary(
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    container: AppContainer = Depends(get_container),
) -> dict:
    await enforce_rate_limit(
        request,
        identity=f"user:{user.id}",
        bucket="metrics",
        limit=container.settings.rate_limit_per_minute,
    )
    summary = await container.state.get_metrics_summary(
        tenant_id=user.tenant_id,
        user_id=user.id,
        is_admin=(user.policy.audit_scope == "tenant"),
    )
    cstats = container.cache.stats()
    summary["cache"] = {
        "backend": cstats.backend,
        "hits": cstats.hits,
        "misses": cstats.misses,
        "size": cstats.size,
        "hit_rate": cstats.hit_rate,
    }
    return summary
