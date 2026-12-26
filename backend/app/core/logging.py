from __future__ import annotations

import json
import logging
import re
import sys
from datetime import UTC, datetime
from typing import Any

# Ordered redaction rules applied to strings before emission.
_REDACTION_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    # Database DSNs with credentials: scheme://user:pass@host
    (
        re.compile(
            r"\b((?:postgres(?:ql)?|mysql|mariadb|sqlite|redis|rediss|mongodb)(?:\+[a-z0-9_]+)?"
            r"://)[^:\s/@]+:[^@\s]+@",
            re.IGNORECASE,
        ),
        r"\1[REDACTED]:[REDACTED]@",
    ),
    # Standalone JWTs (three base64url segments starting with eyJ)
    (
        re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"),
        "[REDACTED_JWT]",
    ),
    # Bearer / Basic authorization tokens
    (re.compile(r"\b(Bearer|Basic)\s+[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE), r"\1 [REDACTED]"),
    # Cookie / session token values in headers or key=value strings
    (
        re.compile(
            r"(?i)(cookie|set-cookie|sentinel_session|csrf_token|x-csrf-token)"
            r"(\s*[:=]\s*)([^\s;,]+)"
        ),
        r"\1\2[REDACTED]",
    ),
    # Common API key formats (OpenAI, Anthropic, Google AI, generic sk-/pk-)
    (re.compile(r"\b(sk-[A-Za-z0-9_\-]{16,}|AIza[0-9A-Za-z_\-]{20,}|ghp_[A-Za-z0-9]{20,})"), "[REDACTED_API_KEY]"),
    # Named sensitive fields in query strings, JSON, or key=value logs
    (
        re.compile(
            r"(?i)(['\"]?(?:password|passwd|pwd|secret|api[_-]?key|access[_-]?token|"
            r"refresh[_-]?token|token|jwt[_-]?secret|encryption[_-]?key|dsn|connection[_-]?string)['\"]?"
            r"\s*[:=]\s*['\"]?)([^'\",\s}]+)"
        ),
        r"\1[REDACTED]",
    ),
    # Email addresses
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
    # Payment card-like digit sequences (13-19 digits, optionally grouped)
    (re.compile(r"\b(?:\d[ -]?){13,19}\b"), "[REDACTED_CARD]"),
]

_SENSITIVE_KEYS = frozenset(
    {
        "password",
        "passwd",
        "secret",
        "token",
        "access_token",
        "refresh_token",
        "authorization",
        "cookie",
        "set-cookie",
        "api_key",
        "apikey",
        "dsn",
        "connection_string",
        "jwt_secret_key",
        "credentials_encryption_key",
        "csrf_token",
        "encrypted_dsn",
    }
)


def redact_sensitive(value: str) -> str:
    """Redact credentials, DSNs, tokens, cookies, API keys, emails, and card numbers."""
    text = value
    for pattern, replacement in _REDACTION_PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def _redact_obj(obj: Any, depth: int = 0) -> Any:
    if depth > 6:
        return "[TRUNCATED]"
    if isinstance(obj, str):
        return redact_sensitive(obj)
    if isinstance(obj, dict):
        cleaned: dict[str, Any] = {}
        for k, v in obj.items():
            key_str = str(k)
            if key_str.lower() in _SENSITIVE_KEYS:
                cleaned[key_str] = "[REDACTED]"
            else:
                cleaned[key_str] = _redact_obj(v, depth + 1)
        return cleaned
    if isinstance(obj, (list, tuple)):
        return [_redact_obj(item, depth + 1) for item in obj]
    return obj


class JSONRedactingFormatter(logging.Formatter):
    """Structured JSON formatter that redacts sensitive fields before writing."""

    _SKIP_ATTRS = frozenset(
        {
            "name",
            "msg",
            "args",
            "levelname",
            "levelno",
            "pathname",
            "filename",
            "module",
            "exc_info",
            "exc_text",
            "stack_info",
            "lineno",
            "funcName",
            "created",
            "msecs",
            "relativeCreated",
            "thread",
            "threadName",
            "processName",
            "process",
            "taskName",
        }
    )

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_sensitive(record.getMessage()),
        }
        extras = {
            k: _redact_obj(v)
            for k, v in record.__dict__.items()
            if k not in self._SKIP_ATTRS and not k.startswith("_")
        }
        if extras:
            payload["extra"] = extras
        if record.exc_info:
            payload["exception"] = redact_sensitive(self.formatException(record.exc_info))
        return json.dumps(payload, default=str, ensure_ascii=False)


def configure_logging(level: str = "INFO") -> None:
    """Configure root logger with structured JSON redacting output."""
    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JSONRedactingFormatter())
    root.handlers.clear()
    root.addHandler(handler)
    # Quiet noisy third-party access loggers
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
