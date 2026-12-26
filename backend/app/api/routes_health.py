from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import AppContainer, get_container

router = APIRouter(prefix="/api/v1/health", tags=["health"])


@router.get("")
async def health_live(container: AppContainer = Depends(get_container)) -> dict[str, object]:
    s = container.settings
    return {
        "status": "ok",
        "service": "sentinelsql-backend",
        "environment": s.app_env,
        "demo_auth_enabled": s.enable_demo_auth,
        "default_llm_provider": s.default_llm_provider,
        "cache_backend": container.cache.stats().backend,
    }


@router.get("/ready")
async def health_ready(container: AppContainer = Depends(get_container)) -> dict[str, object]:
    state_ok = await container.state.ping()
    demo_ok = await container.demo_adapter.ping()
    if not (state_ok and demo_ok):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="One or more database dependencies are unavailable.",
        )
    return {
        "status": "ready",
        "state_db": "ok",
        "demo_db": "ok",
        "cache_backend": container.cache.stats().backend,
    }
