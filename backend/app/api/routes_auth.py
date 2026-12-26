from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from app.agent.orchestrator import AuthenticatedUser
from app.agent.providers import list_providers
from app.api.deps import (
    AppContainer,
    clear_auth_cookies,
    enforce_rate_limit,
    get_client_ip,
    get_container,
    get_current_user,
    set_auth_cookies,
)
from app.api.schemas import DemoLoginRequest, LoginRequest
from app.security.crypto import create_jwt, generate_csrf_token, hash_password, verify_password
from app.security.rbac import get_role_policy

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

# Precomputed scrypt hash for constant-work verification on unknown login emails (L-3)
_DUMMY_PASSWORD_HASH = hash_password("sentinelsql-timing-dummy-password-do-not-use")


def _serialize_user(user_row: dict, container: AppContainer) -> dict:
    policy = get_role_policy(user_row["role"])
    providers = list_providers(container.settings)
    active_provider = next(
        (p for p in providers if p["id"] == container.settings.default_llm_provider),
        providers[0],
    )
    return {
        "id": user_row["id"],
        "email": user_row["email"],
        "name": user_row["name"],
        "role": user_row["role"],
        "tenant_id": user_row["tenant_id"],
        "tenant_name": user_row["tenant_name"],
        "permissions": policy.to_permissions_dict(),
        "llm_mode": {
            "provider": active_provider["id"],
            "model": active_provider["model"],
            "is_live_llm": active_provider["is_live_llm"],
        },
    }


@router.get("/demo-accounts")
async def demo_accounts(
    request: Request,
    container: AppContainer = Depends(get_container),
) -> dict:
    ip = get_client_ip(request)
    await enforce_rate_limit(
        request,
        identity=f"ip:{ip}",
        bucket="demo_accounts",
        limit=container.settings.rate_limit_per_minute,
    )
    if not container.settings.enable_demo_auth:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Demo authentication is disabled.",
        )
    accounts = await container.state.list_demo_accounts()
    # Explicitly NEVER return passwords or password hashes!
    return {"enabled": True, "accounts": accounts}


@router.post("/login")
async def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    container: AppContainer = Depends(get_container),
) -> dict:
    ip = get_client_ip(request)
    await enforce_rate_limit(
        request,
        identity=f"ip:{ip}",
        bucket="auth_login",
        limit=20,
    )
    user_row = await container.state.get_user_by_email(body.email)
    password_ok = verify_password(
        body.password,
        user_row["password_hash"] if user_row else _DUMMY_PASSWORD_HASH,
    )
    if not user_row or not password_ok:
        await container.state.log_audit(
            tenant_id=user_row["tenant_id"] if user_row else "unknown",
            user_email=body.email,
            event_type="auth_login",
            severity="medium",
            action="login",
            outcome="blocked",
            reason="Invalid email or password",
            metadata={"ip": ip},
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    token, payload = create_jwt(
        sub=user_row["id"],
        role=user_row["role"],
        tenant_id=user_row["tenant_id"],
        secret_key=container.settings.jwt_secret_key,
        expire_minutes=container.settings.jwt_expire_minutes,
    )
    csrf_token = generate_csrf_token()
    set_auth_cookies(response, jwt_token=token, csrf_token=csrf_token, settings=container.settings)

    await container.state.log_audit(
        tenant_id=user_row["tenant_id"],
        user_id=user_row["id"],
        user_email=user_row["email"],
        user_role=user_row["role"],
        event_type="auth_login",
        severity="info",
        action="login",
        outcome="allowed",
        reason="Authenticated with credentials",
        metadata={"jti": payload["jti"]},
    )
    return {
        "user": _serialize_user(user_row, container),
        "csrf_token": csrf_token,
        "access_token": token,
    }


@router.post("/demo-login")
async def demo_login(
    body: DemoLoginRequest,
    request: Request,
    response: Response,
    container: AppContainer = Depends(get_container),
) -> dict:
    if not container.settings.enable_demo_auth:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo login is disabled in this environment.",
        )
    ip = get_client_ip(request)
    await enforce_rate_limit(request, identity=f"ip:{ip}", bucket="demo_login", limit=30)

    user_row = await container.state.get_demo_user(body.role, body.tenant_id)
    if not user_row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Demo account not found for selected role and tenant.",
        )

    token, payload = create_jwt(
        sub=user_row["id"],
        role=user_row["role"],
        tenant_id=user_row["tenant_id"],
        secret_key=container.settings.jwt_secret_key,
        expire_minutes=container.settings.jwt_expire_minutes,
    )
    csrf_token = generate_csrf_token()
    set_auth_cookies(response, jwt_token=token, csrf_token=csrf_token, settings=container.settings)

    await container.state.log_audit(
        tenant_id=user_row["tenant_id"],
        user_id=user_row["id"],
        user_email=user_row["email"],
        user_role=user_row["role"],
        event_type="auth_demo_login",
        severity="info",
        action="demo_login",
        outcome="allowed",
        reason=f"Synthetic demo login ({body.role}/{body.tenant_id})",
        metadata={"jti": payload["jti"]},
    )
    return {
        "user": _serialize_user(user_row, container),
        "csrf_token": csrf_token,
        "access_token": token,
    }


@router.post("/logout")
async def logout(
    request: Request,
    response: Response,
    user: AuthenticatedUser = Depends(get_current_user),
    container: AppContainer = Depends(get_container),
) -> dict:
    payload = request.state.jwt_payload
    await container.state.revoke_token(payload["jti"], int(payload["exp"]))
    clear_auth_cookies(response, container.settings)
    await container.state.log_audit(
        tenant_id=user.tenant_id,
        user_id=user.id,
        user_email=user.email,
        user_role=user.role,
        event_type="auth_logout",
        severity="info",
        action="logout",
        outcome="allowed",
        reason="Session revoked",
    )
    return {"status": "logged_out"}


@router.get("/me")
async def me(
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    container: AppContainer = Depends(get_container),
) -> dict:
    user_row = await container.state.get_user_by_id(user.id)
    assert user_row is not None
    return {
        "user": _serialize_user(user_row, container),
        "csrf_token": request.cookies.get("sentinel_csrf"),
    }
