from __future__ import annotations

from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.agent.orchestrator import AuthenticatedUser
from app.agent.providers import list_providers
from app.api.deps import (
    AppContainer,
    enforce_rate_limit,
    get_container,
    get_current_user,
    require_admin,
)
from app.api.schemas import CreateConnectionRequest
from app.core.cache import build_scoped_cache_key
from app.db.adapters import create_adapter
from app.db.schema_meta import SCHEMA_VERSION, get_authorized_schema
from app.security.crypto import (
    CryptoError,
    SSRFError,
    decrypt_dsn,
    encrypt_dsn,
    validate_db_dsn_ssrf,
)

router = APIRouter(prefix="/api/v1", tags=["system"])


@router.get("/providers")
async def get_providers(
    user: AuthenticatedUser = Depends(get_current_user),
    container: AppContainer = Depends(get_container),
) -> dict:
    return {
        "default_provider": container.settings.default_llm_provider,
        "providers": list_providers(container.settings),
    }


@router.get("/connections")
async def list_connections(
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    container: AppContainer = Depends(get_container),
) -> dict:
    await enforce_rate_limit(
        request,
        identity=f"user:{user.id}",
        bucket="connections",
        limit=container.settings.rate_limit_per_minute,
    )
    conns = await container.state.list_connections(user.tenant_id)
    # Never return encrypted_dsn or secrets
    return {"connections": conns}


@router.post("/connections", status_code=status.HTTP_201_CREATED)
async def create_connection(
    body: CreateConnectionRequest,
    user: AuthenticatedUser = Depends(require_admin),
    container: AppContainer = Depends(get_container),
) -> dict:
    settings = container.settings
    try:
        validated_dsn = validate_db_dsn_ssrf(
            body.dsn,
            allowed_hosts=settings.allowed_db_hosts_set,
            allow_private=settings.allow_private_db_hosts,
            resolve_dns=True,
            expected_engine=body.engine,
        )
    except SSRFError as exc:
        await container.state.log_audit(
            tenant_id=user.tenant_id,
            user_id=user.id,
            user_email=user.email,
            user_role=user.role,
            event_type="ssrf_blocked",
            severity="high",
            action="create_connection",
            outcome="blocked",
            reason=str(exc),
        )
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    parsed = urlsplit(validated_dsn)
    host_display = f"{parsed.hostname}:{parsed.port}" if parsed.port else (parsed.hostname or "")
    db_name = parsed.path.lstrip("/") or "default"
    enc_dsn = encrypt_dsn(validated_dsn, settings.effective_encryption_key)

    conn_summary = await container.state.create_connection(
        tenant_id=user.tenant_id,
        name=body.name.strip(),
        engine=body.engine,
        host_display=host_display,
        database_name=db_name,
        encrypted_dsn=enc_dsn,
        created_by=user.email,
    )
    await container.state.log_audit(
        tenant_id=user.tenant_id,
        user_id=user.id,
        user_email=user.email,
        user_role=user.role,
        event_type="connection_created",
        severity="info",
        action="create_connection",
        outcome="allowed",
        reason=f"Added {body.engine} connection '{body.name}'",
        metadata={"connection_id": conn_summary["id"], "host": host_display},
    )
    return {"connection": conn_summary}


@router.delete("/connections/{connection_id}")
async def delete_connection(
    connection_id: str,
    user: AuthenticatedUser = Depends(require_admin),
    container: AppContainer = Depends(get_container),
) -> dict:
    outcome = await container.state.delete_connection(connection_id, user.tenant_id)
    if outcome == "not_found":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connection not found.")
    if outcome == "demo_protected":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The built-in demo connection cannot be deleted.",
        )
    await container.adapter_cache.evict_connection(connection_id)
    await container.state.log_audit(
        tenant_id=user.tenant_id,
        user_id=user.id,
        user_email=user.email,
        user_role=user.role,
        event_type="connection_deleted",
        severity="info",
        action="delete_connection",
        outcome="allowed",
        reason=f"Deleted connection {connection_id}",
    )
    return {"status": "deleted", "id": connection_id}


@router.post("/connections/{connection_id}/test")
async def test_connection(
    connection_id: str,
    user: AuthenticatedUser = Depends(require_admin),
    container: AppContainer = Depends(get_container),
) -> dict:
    conn = await container.state.get_connection(connection_id, user.tenant_id)
    if not conn:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connection not found.")

    if conn["is_demo"]:
        ok = await container.demo_adapter.ping()
        await container.state.update_connection_status(
            connection_id, user.tenant_id, "connected" if ok else "error"
        )
        return {"id": connection_id, "ok": ok, "status": "connected" if ok else "error", "engine": "sqlite"}

    adapter = None
    try:
        dsn = decrypt_dsn(conn["encrypted_dsn"], container.settings.effective_encryption_key)
        validate_db_dsn_ssrf(
            dsn,
            allowed_hosts=container.settings.allowed_db_hosts_set,
            allow_private=container.settings.allow_private_db_hosts,
            resolve_dns=True,
            expected_engine=conn["engine"],
        )
        adapter = create_adapter(conn["engine"], dsn=dsn)
        ok = await adapter.ping()
        await container.state.update_connection_status(
            connection_id, user.tenant_id, "connected" if ok else "unreachable"
        )
        return {"id": connection_id, "ok": ok, "status": "connected" if ok else "unreachable", "engine": conn["engine"]}
    except (CryptoError, SSRFError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception:
        await container.state.update_connection_status(connection_id, user.tenant_id, "unreachable")
        return {"id": connection_id, "ok": False, "status": "unreachable", "engine": conn["engine"]}
    finally:
        if adapter is not None:
            await adapter.close()


@router.get("/schema")
async def get_schema(
    request: Request,
    connection_id: str | None = Query(default=None),
    user: AuthenticatedUser = Depends(get_current_user),
    container: AppContainer = Depends(get_container),
) -> dict:
    await enforce_rate_limit(
        request,
        identity=f"user:{user.id}",
        bucket="schema",
        limit=container.settings.rate_limit_per_minute,
    )
    conn_id = connection_id or f"conn_demo_sqlite_{user.tenant_id}"
    conn = await container.state.get_connection(conn_id, user.tenant_id)
    if not conn:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Database connection not found for active tenant.",
        )
    cache_key = build_scoped_cache_key(
        tenant_id=user.tenant_id,
        role=user.role,
        connection_id=conn_id,
        schema_version=SCHEMA_VERSION,
        namespace="schema_full",
        key="v1",
    )
    cached = await container.cache.get(cache_key)
    if cached is not None:
        return {**cached, "cache_hit": True}

    row_counts = await container.demo_adapter.get_row_counts(user.tenant_id)
    schema = get_authorized_schema(user.policy, row_counts=row_counts)
    schema["connection_id"] = conn_id
    await container.cache.set(cache_key, schema, ttl_seconds=container.settings.cache_ttl_seconds)
    return {**schema, "cache_hit": False}
