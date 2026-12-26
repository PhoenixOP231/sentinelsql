from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

from fastapi import Depends, HTTPException, Request, Response, status

from app.agent.orchestrator import AuthenticatedUser
from app.config import Settings
from app.core.cache import CacheBackend
from app.core.ratelimit import SlidingWindowRateLimiter
from app.db.adapters import AdapterCache, DatabaseAdapter
from app.db.state import StateStore
from app.security.crypto import CryptoError, verify_csrf_token, verify_jwt
from app.security.rbac import get_role_policy

SESSION_COOKIE = "sentinel_session"
CSRF_COOKIE = "sentinel_csrf"
CSRF_HEADER = "x-csrf-token"

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


@dataclass(slots=True)
class AppContainer:
    settings: Settings
    state: StateStore
    demo_adapter: DatabaseAdapter
    cache: CacheBackend
    limiter: SlidingWindowRateLimiter
    adapter_cache: AdapterCache


def get_container(request: Request) -> AppContainer:
    return request.app.state.container


def get_client_ip(request: Request) -> str:
    peer_ip = request.client.host if request.client else "unknown"
    container = getattr(request.app.state, "container", None)
    trusted = container.settings.trusted_proxy_ips_set if container else set()
    if peer_ip in trusted:
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            hops = [h.strip() for h in forwarded.split(",") if h.strip()]
            for hop in reversed(hops):
                if hop not in trusted:
                    return hop
            if hops:
                return hops[0]
    return peer_ip


def set_auth_cookies(
    response: Response,
    *,
    jwt_token: str,
    csrf_token: str,
    settings: Settings,
) -> None:
    max_age = settings.jwt_expire_minutes * 60
    response.set_cookie(
        key=SESSION_COOKIE,
        value=jwt_token,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        max_age=max_age,
        path="/",
    )
    # CSRF cookie is intentionally readable by JS for double-submit header pattern
    response.set_cookie(
        key=CSRF_COOKIE,
        value=csrf_token,
        httponly=False,
        samesite="lax",
        secure=settings.cookie_secure,
        max_age=max_age,
        path="/",
    )


def clear_auth_cookies(response: Response, settings: Settings) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/", samesite="lax", secure=settings.cookie_secure)
    response.delete_cookie(CSRF_COOKIE, path="/", samesite="lax", secure=settings.cookie_secure)


def _check_origin(request: Request, settings: Settings) -> None:
    origin = request.headers.get("origin") or request.headers.get("referer")
    if not origin:
        return
    parsed = urlsplit(origin)
    origin_base = f"{parsed.scheme}://{parsed.netloc}".lower()
    allowed = {o.lower().rstrip("/") for o in settings.cors_origins_list}
    # Always allow same-origin host matching request Host header (e.g. Next.js rewrite / test client)
    req_host = request.headers.get("host", "").lower()
    if req_host:
        allowed.add(f"http://{req_host}")
        allowed.add(f"https://{req_host}")
    if origin_base not in allowed:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-origin state-changing request rejected.",
        )


def _extract_token(request: Request) -> tuple[str | None, str]:
    auth_header = request.headers.get("authorization", "")
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
        if token:
            return token, "bearer"
    cookie_token = request.cookies.get(SESSION_COOKIE)
    if cookie_token:
        return cookie_token, "cookie"
    return None, "none"


async def enforce_rate_limit(
    request: Request,
    *,
    identity: str,
    bucket: str,
    limit: int,
) -> None:
    container = get_container(request)
    allowed, retry_after = await container.limiter.check(
        identity=identity,
        bucket=bucket,
        limit=limit,
        window_seconds=60,
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please retry later.",
            headers={"Retry-After": str(retry_after)},
        )


async def get_current_user(
    request: Request,
    container: AppContainer = Depends(get_container),
) -> AuthenticatedUser:
    token, source = _extract_token(request)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    try:
        payload = verify_jwt(token, container.settings.jwt_secret_key)
    except CryptoError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc

    # Verify CSRF double-submit + Origin for cookie-authenticated state-changing methods
    if source == "cookie" and request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        _check_origin(request, container.settings)
        csrf_cookie = request.cookies.get(CSRF_COOKIE)
        csrf_header = request.headers.get(CSRF_HEADER)
        if not verify_csrf_token(csrf_cookie, csrf_header):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid or missing CSRF token.",
            )

    if await container.state.is_token_revoked(payload["jti"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has been revoked.",
        )

    user_row = await container.state.get_user_by_id(payload["sub"])
    if not user_row:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found.",
        )

    policy = get_role_policy(user_row["role"])
    request.state.jwt_payload = payload
    return AuthenticatedUser(
        id=user_row["id"],
        email=user_row["email"],
        name=user_row["name"],
        role=user_row["role"],
        tenant_id=user_row["tenant_id"],
        tenant_name=user_row["tenant_name"],
        policy=policy,
    )


def require_admin(user: AuthenticatedUser = Depends(get_current_user)) -> AuthenticatedUser:
    if not user.policy.can_manage_connections:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin privileges required for this operation.",
        )
    return user


def require_export(user: AuthenticatedUser = Depends(get_current_user)) -> AuthenticatedUser:
    if not user.policy.can_export:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Role '{user.role}' is not permitted to export query results.",
        )
    return user


def sanitize_csv_cell(value: Any) -> str:
    """Neutralize spreadsheet formula injection (CWE-1236) in CSV exports."""
    if value is None:
        return ""
    text = str(value)
    if text and (text[0] in _FORMULA_PREFIXES or text.lstrip().startswith(("=", "+", "-", "@"))):
        return f"'{text}"
    return text


def build_safe_csv(columns: list[str], rows: list[list[Any]]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, quoting=csv.QUOTE_MINIMAL)
    writer.writerow([sanitize_csv_cell(c) for c in columns])
    for row in rows:
        writer.writerow([sanitize_csv_cell(v) for v in row])
    return buf.getvalue()


def safe_export_filename(raw: str, ext: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_\-]", "_", raw).strip("_")[:60] or "sentinelsql_export"
    return f"{cleaned}.{ext}"
