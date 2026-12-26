from __future__ import annotations

import base64
import hashlib
import hmac
import ipaddress
import json
import re
import secrets
import socket
import time
import uuid
from typing import Any
from urllib.parse import parse_qsl, urlsplit

from cryptography.fernet import Fernet, InvalidToken


class CryptoError(ValueError):
    """Raised when decryption or token verification fails."""


class SSRFError(ValueError):
    """Raised when an outbound URL or database DSN fails SSRF validation."""


# --- Fernet DSN Encryption ---


def encrypt_dsn(dsn: str, key: str) -> str:
    if not dsn:
        raise CryptoError("DSN must not be empty.")
    fernet = Fernet(key.encode("utf-8"))
    return fernet.encrypt(dsn.encode("utf-8")).decode("utf-8")


def decrypt_dsn(token: str, key: str) -> str:
    try:
        fernet = Fernet(key.encode("utf-8"))
        return fernet.decrypt(token.encode("utf-8")).decode("utf-8")
    except (InvalidToken, ValueError) as exc:
        raise CryptoError("Failed to decrypt stored credential.") from exc


# --- Password Hashing (scrypt + random salt + constant-time verify) ---

_SCRYPT_N = 16384
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 32


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN,
    )
    salt_b64 = base64.urlsafe_b64encode(salt).decode("ascii")
    dk_b64 = base64.urlsafe_b64encode(derived).decode("ascii")
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${salt_b64}${dk_b64}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        parts = stored_hash.split("$")
        if len(parts) != 6 or parts[0] != "scrypt":
            return False
        n, r, p = int(parts[1]), int(parts[2]), int(parts[3])
        salt = base64.urlsafe_b64decode(parts[4].encode("ascii"))
        expected = base64.urlsafe_b64decode(parts[5].encode("ascii"))
        derived = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=n,
            r=r,
            p=p,
            dklen=len(expected),
        )
        return hmac.compare_digest(derived, expected)
    except Exception:
        return False


# --- Minimal HMAC-SHA256 JWT (zero extra JWT dependency) ---


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(encoded: str) -> bytes:
    padding = "=" * (-len(encoded) % 4)
    return base64.urlsafe_b64decode((encoded + padding).encode("ascii"))


def create_jwt(
    *,
    sub: str,
    role: str,
    tenant_id: str,
    secret_key: str,
    expire_minutes: int = 480,
    jti: str | None = None,
) -> tuple[str, dict[str, Any]]:
    now = int(time.time())
    payload: dict[str, Any] = {
        "sub": sub,
        "role": role,
        "tenant_id": tenant_id,
        "jti": jti or uuid.uuid4().hex,
        "iat": now,
        "exp": now + expire_minutes * 60,
    }
    header = {"alg": "HS256", "typ": "JWT"}
    h_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    p_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{h_b64}.{p_b64}".encode("ascii")
    sig = hmac.new(secret_key.encode("utf-8"), signing_input, hashlib.sha256).digest()
    token = f"{h_b64}.{p_b64}.{_b64url_encode(sig)}"
    return token, payload


def verify_jwt(token: str, secret_key: str) -> dict[str, Any]:
    try:
        parts = token.split(".")
        if len(parts) != 3:
            raise CryptoError("Malformed JWT.")
        h_b64, p_b64, s_b64 = parts
        header = json.loads(_b64url_decode(h_b64))
        if header.get("alg") != "HS256" or header.get("typ") != "JWT":
            raise CryptoError("Unsupported JWT algorithm.")
        signing_input = f"{h_b64}.{p_b64}".encode("ascii")
        expected_sig = hmac.new(
            secret_key.encode("utf-8"), signing_input, hashlib.sha256
        ).digest()
        actual_sig = _b64url_decode(s_b64)
        if not hmac.compare_digest(actual_sig, expected_sig):
            raise CryptoError("Invalid JWT signature.")
        payload = json.loads(_b64url_decode(p_b64))
        now = int(time.time())
        if int(payload.get("exp", 0)) <= now:
            raise CryptoError("JWT expired.")
        for claim in ("sub", "role", "tenant_id", "jti", "iat", "exp"):
            if claim not in payload:
                raise CryptoError(f"Missing JWT claim: {claim}")
        return payload
    except CryptoError:
        raise
    except Exception as exc:
        raise CryptoError("Invalid JWT token.") from exc


# --- CSRF Double-Submit Token ---


def generate_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def verify_csrf_token(cookie_token: str | None, header_token: str | None) -> bool:
    if not cookie_token or not header_token:
        return False
    return hmac.compare_digest(cookie_token.encode("utf-8"), header_token.encode("utf-8"))


# --- SSRF Validation ---

_METADATA_NET = ipaddress.ip_network("169.254.0.0/16")
_CGNAT_NET = ipaddress.ip_network("100.64.0.0/10")
_IPV6_METADATA = ipaddress.ip_network("fe80::/10")
_BLOCKED_HOSTNAMES = frozenset(
    {
        "metadata.google.internal",
        "metadata.goog",
        "metadata.azure.com",
        "169.254.169.254",
    }
)

APPROVED_DB_SCHEMES = frozenset(
    {
        "postgresql",
        "postgresql+asyncpg",
        "postgres",
        "mysql",
        "mysql+aiomysql",
    }
)

APPROVED_HTTP_SCHEMES = frozenset({"http", "https"})

_PG_ALLOWED_QUERY_PARAMS = frozenset({"sslmode", "connect_timeout"})
_MYSQL_ALLOWED_QUERY_PARAMS = frozenset({"ssl", "charset", "connect_timeout"})
_ENCODED_CTRL_OR_WS_RE = re.compile(r"%(?:0[0-9a-f]|1[0-9a-f]|20|7f)", re.IGNORECASE)
_IPV4_PART_RE = re.compile(r"^(?:0x[0-9a-f]+|\d+)$", re.IGNORECASE)


def _is_non_canonical_ipv4(host: str) -> bool:
    """Detect integer (2130706433), hex (0x7f000001), octal (0177.0.0.1), shortened (127.1, 0)."""
    parts = host.split(".")
    if not parts or len(parts) > 4:
        return False
    if not all(_IPV4_PART_RE.fullmatch(p) for p in parts):
        return False
    # Canonical IPv4 has exactly 4 pure-decimal parts with no leading zeros (except single "0")
    if len(parts) != 4:
        return True
    for p in parts:
        if p.lower().startswith("0x"):
            return True
        if len(p) > 1 and p.startswith("0"):
            return True
    return False


def _check_ip_safety(
    ip: ipaddress.IPv4Address | ipaddress.IPv6Address,
    *,
    host_allowed: bool,
    allow_private: bool,
) -> None:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    # Cloud metadata / link-local is ALWAYS blocked unconditionally
    if ip in _METADATA_NET or ip in _IPV6_METADATA or ip.is_link_local or ip.is_unspecified:
        raise SSRFError(f"Blocked link-local or metadata address: {ip}")
    if ip.is_multicast:
        raise SSRFError(f"Blocked multicast address: {ip}")
    if (ip.is_loopback or ip.is_private or ip in _CGNAT_NET) and not (
        host_allowed or allow_private
    ):
        raise SSRFError(
            f"Blocked private/loopback address ({ip}); add host to ALLOWED_DB_HOSTS "
            "or set ALLOW_PRIVATE_DB_HOSTS=true."
        )


def _check_host(
    hostname: str,
    *,
    allowed_hosts: set[str],
    allow_private: bool,
    resolve_dns: bool = False,
) -> None:
    if "%" in hostname or any(ord(ch) <= 0x20 or ord(ch) == 0x7F for ch in hostname):
        raise SSRFError("Malformed hostname containing whitespace, control, or percent characters.")
    host = hostname.strip().lower().rstrip(".")
    if not host:
        raise SSRFError("Missing hostname.")
    if host in _BLOCKED_HOSTNAMES:
        raise SSRFError(f"Blocked cloud metadata hostname: {host}")

    if _is_non_canonical_ipv4(host):
        raise SSRFError(f"Rejected non-canonical IPv4 address: {host}")

    host_allowed = host in allowed_hosts
    if allowed_hosts and not host_allowed:
        raise SSRFError(f"Host '{host}' is not in the approved hosts allowlist.")

    parsed_ip: ipaddress.IPv4Address | ipaddress.IPv6Address | None = None
    try:
        parsed_ip = ipaddress.ip_address(host)
    except ValueError:
        parsed_ip = None
    if parsed_ip is not None:
        _check_ip_safety(parsed_ip, host_allowed=host_allowed, allow_private=allow_private)
        return

    if host in {"localhost", "localhost.localdomain"} and not (host_allowed or allow_private):
        raise SSRFError("Blocked loopback hostname 'localhost'.")

    if resolve_dns:
        try:
            infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
        except OSError as exc:
            raise SSRFError(f"Unable to resolve hostname '{host}'.") from exc
        for info in infos:
            addr_str = info[4][0]
            resolved_ip = ipaddress.ip_address(addr_str)
            _check_ip_safety(
                resolved_ip, host_allowed=host_allowed, allow_private=allow_private
            )


def _reject_control_and_smuggling(raw: str) -> None:
    if any(ord(ch) < 0x20 or ord(ch) == 0x7F or ch == "\\" for ch in raw):
        raise SSRFError("Rejected URL/DSN containing forbidden control characters.")
    if _ENCODED_CTRL_OR_WS_RE.search(raw):
        raise SSRFError("Rejected URL/DSN containing percent-encoded whitespace or control characters.")


def _validate_dsn_query_params(scheme: str, query: str) -> None:
    if not query:
        return
    if scheme.startswith("mysql"):
        allowed = _MYSQL_ALLOWED_QUERY_PARAMS
    else:
        allowed = _PG_ALLOWED_QUERY_PARAMS
    seen: set[str] = set()
    for key, _val in parse_qsl(query, keep_blank_values=True):
        kl = key.strip().lower()
        if not kl or kl not in allowed:
            raise SSRFError(f"Disallowed DSN query parameter: '{key}'.")
        if kl in seen:
            raise SSRFError(f"Duplicate DSN query parameter: '{key}'.")
        seen.add(kl)


def validate_db_dsn_ssrf(
    dsn: str,
    *,
    allowed_hosts: set[str],
    allow_private: bool = False,
    resolve_dns: bool = True,
    expected_engine: str | None = None,
) -> str:
    """Validate a user-supplied database DSN against SSRF, scheme, and parameter smuggling."""
    if not allowed_hosts:
        raise SSRFError("ALLOWED_DB_HOSTS must list approved hosts for custom database connections.")
    _reject_control_and_smuggling(dsn)
    parsed = urlsplit(dsn.strip())
    scheme = parsed.scheme.lower()
    if scheme not in APPROVED_DB_SCHEMES:
        raise SSRFError(
            f"Unsupported database scheme '{scheme}'. Allowed: {sorted(APPROVED_DB_SCHEMES)}."
        )
    if expected_engine:
        eng = expected_engine.lower()
        pg_schemes = {"postgresql", "postgresql+asyncpg", "postgres"}
        mysql_schemes = {"mysql", "mysql+aiomysql"}
        if eng in {"postgresql", "postgres"} and scheme not in pg_schemes:
            raise SSRFError(f"DSN scheme '{scheme}' does not match engine '{expected_engine}'.")
        if eng == "mysql" and scheme not in mysql_schemes:
            raise SSRFError(f"DSN scheme '{scheme}' does not match engine '{expected_engine}'.")
    if not parsed.hostname:
        raise SSRFError("Database DSN must include a hostname.")
    if "@" in parsed.hostname or "/" in parsed.hostname:
        raise SSRFError("Malformed DSN hostname.")
    # Reject userinfo smuggling containing extra '@'
    if parsed.netloc.count("@") > 1:
        raise SSRFError("Rejected DSN with ambiguous userinfo delimiter '@'.")
    _validate_dsn_query_params(scheme, parsed.query)
    _check_host(
        parsed.hostname,
        allowed_hosts=allowed_hosts,
        allow_private=allow_private,
        resolve_dns=resolve_dns,
    )
    if not parsed.path or parsed.path == "/":
        raise SSRFError("Database DSN must specify a database name.")
    return dsn.strip()


def validate_outbound_url(
    url: str,
    *,
    allowed_hosts: set[str],
    allow_private: bool = False,
    require_https: bool = False,
    resolve_dns: bool = False,
) -> str:
    """Validate an outbound HTTP/HTTPS URL (e.g. Ollama / OpenAI-compatible endpoint)."""
    _reject_control_and_smuggling(url)
    parsed = urlsplit(url.strip())
    scheme = parsed.scheme.lower()
    if scheme not in APPROVED_HTTP_SCHEMES:
        raise SSRFError(f"Unsupported URL scheme '{scheme}'. Only http/https allowed.")
    if require_https and scheme != "https":
        raise SSRFError("HTTPS is required for this outbound endpoint.")
    if parsed.username is not None or parsed.password is not None:
        raise SSRFError("Userinfo credentials are not permitted in outbound URLs.")
    if not parsed.hostname:
        raise SSRFError("Outbound URL must include a hostname.")
    _check_host(
        parsed.hostname,
        allowed_hosts=allowed_hosts,
        allow_private=allow_private,
        resolve_dns=resolve_dns,
    )
    return url.strip().rstrip("/")
