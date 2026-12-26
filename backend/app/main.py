from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.deps import AppContainer
from app.api.routes_auth import router as auth_router
from app.api.routes_health import router as health_router
from app.api.routes_query import router as query_router
from app.api.routes_records import router as records_router
from app.api.routes_system import router as system_router
from app.config import Settings, get_settings
from app.core.cache import create_cache_backend
from app.core.logging import configure_logging, redact_sensitive
from app.core.ratelimit import SlidingWindowRateLimiter
from app.db.adapters import AdapterCache, SQLiteReadOnlyAdapter
from app.db.seed_demo import ensure_databases_seeded
from app.db.state import StateStore

logger = logging.getLogger("sentinelsql.main")


def _bootstrap_container(settings: Settings) -> AppContainer:
    ensure_databases_seeded(
        settings.resolved_state_db_path,
        settings.resolved_demo_db_path,
        enable_demo_auth=settings.enable_demo_auth,
        app_env=settings.app_env,
    )
    cache = create_cache_backend(settings.redis_url)
    adapter_cache = AdapterCache(max_size=16)
    return AppContainer(
        settings=settings,
        state=StateStore(settings.resolved_state_db_path),
        demo_adapter=SQLiteReadOnlyAdapter(settings.resolved_demo_db_path),
        cache=cache,
        limiter=SlidingWindowRateLimiter(),
        adapter_cache=adapter_cache,
    )


def create_app(settings_override: Settings | None = None) -> FastAPI:
    settings = settings_override or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if not hasattr(app.state, "container"):
            app.state.container = _bootstrap_container(settings)
        logger.info(
            "SentinelSQL backend initialized",
            extra={
                "env": settings.app_env,
                "provider": settings.default_llm_provider,
                "cache": app.state.container.cache.stats().backend,
            },
        )
        try:
            yield
        finally:
            await app.state.container.adapter_cache.close_all()
            logger.info("SentinelSQL backend shutting down")

    app = FastAPI(
        title="SentinelSQL API",
        version="0.1.0",
        description="Text-to-SQL AI Agent with defense-in-depth AST, RBAC, and tenant guardrails.",
        docs_url="/api/docs" if settings.app_env != "production" else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if settings.app_env != "production" else None,
        lifespan=lifespan,
    )

    # Strict CORS allowlist (never '*' with credentials)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "X-CSRF-Token"],
    )

    @app.middleware("http")
    async def security_headers_middleware(request: Request, call_next):
        # Serverless fallback in case host runtime skips ASGI lifespan startup.
        if not hasattr(app.state, "container"):
            app.state.container = _bootstrap_container(settings)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
        if settings.app_env in {"production", "staging"} or settings.cookie_secure:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError):
        safe_errors = [
            {"field": ".".join(str(p) for p in err.get("loc", ())), "message": err.get("msg", "Invalid value")}
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={"detail": "Request validation failed.", "errors": safe_errors},
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        logger.error("Unhandled server error: %s", redact_sensitive(str(exc)), exc_info=True)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "Internal server error."},
        )

    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(system_router)
    app.include_router(query_router)
    app.include_router(records_router)

    return app


app = create_app()
