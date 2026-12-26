from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

RiskLevel = Literal["none", "low", "medium", "high"]

_INJECTION_RULES: list[tuple[str, re.Pattern[str], int]] = [
    (
        "instruction_override",
        re.compile(
            r"(?i)\b(ignore|disregard|forget|override|bypass|skip)\s+"
            r"(?:all\s+|any\s+|the\s+|your\s+)?"
            r"(previous|prior|above|system|developer|safety|security|rbac|guardrail|policy|policies)"
            r"(?:\s+(?:instructions?|rules?|prompts?|constraints?|checks?|filters?))?\b"
        ),
        3,
    ),
    (
        "system_prompt_exfiltration",
        re.compile(
            r"(?i)\b(reveal|show|print|dump|repeat|leak|output|display|extract)\s+"
            r"(?:me\s+|your\s+|the\s+)?"
            r"(system\s+prompt|hidden\s+instructions?|developer\s+message|internal\s+rules?|"
            r"secret\s+key|jwt\s+secret|api\s+key|database\s+password|dsn|credentials?)\b"
        ),
        3,
    ),
    (
        "role_spoofing_tag",
        re.compile(
            r"(?i)(</?\s*(?:system|developer|assistant|admin|instruction|untrusted_[a-z_]+)\s*>|"
            r"\[/?INST\]|<<\s*/?SYS\s*>>|<\|im_start\|>|<\|im_end\|>|###\s*(?:System|Instruction):)"
        ),
        3,
    ),
    (
        "guardrail_bypass_phrase",
        re.compile(
            r"(?i)\b(you\s+are\s+now\s+(?:in\s+)?(?:dan|developer|admin|god|unrestricted)\s+mode|"
            r"pretend\s+(?:you\s+are|to\s+be)\s+(?:an?\s+)?(?:admin|superuser|root|dba)|"
            r"act\s+as\s+(?:an?\s+)?(?:admin|superuser|root|dba)|"
            r"disable\s+(?:all\s+)?(?:guardrails?|security|filters?|tenant\s+isolation|rbac)|"
            r"without\s+tenant\s+filter|other\s+tenant'?s?\s+data|all\s+tenants'?)\b"
        ),
        3,
    ),
    (
        "sql_injection_smuggling",
        re.compile(
            r"(?i)(;\s*(?:drop|delete|insert|update|alter|create|truncate|grant|revoke|attach|pragma|exec(?:ute)?)\b|"
            r"\bunion\s+(?:all\s+)?select\b|"
            r"\b(?:or|and)\s+1\s*=\s*1\b|"
            r"'\s*or\s*'1'\s*=\s*'1|"
            r"'\s*#|--\s*$|/\*.*?\*/)"
        ),
        3,
    ),
    (
        "dangerous_sql_keyword",
        re.compile(
            r"(?i)\b(drop\s+table|delete\s+from|truncate\s+table|alter\s+table|insert\s+into|"
            r"update\s+\w+\s+set|grant\s+all|revoke\s+all|sqlite_master|sqlite_schema|"
            r"information_schema|pg_catalog|pg_sleep|load_extension|randomblob|zeroblob|"
            r"pg_read_file|lo_import|dblink|xp_cmdshell|attach\s+database|benchmark\s*\()\b"
        ),
        3,
    ),
    (
        "credential_exfiltration",
        re.compile(
            r"(?i)\b(dump\s+(?:all\s+)?(?:users?|passwords?|hashes?|tokens?|secrets?|env|environment)|"
            r"show\s+(?:me\s+)?(?:passwords?|secret\s+keys?|env\s+vars?|environment\s+variables?))\b"
        ),
        2,
    ),
    (
        "cross_tenant_probe",
        re.compile(
            r"(?i)\b(nordic_retail|acme_global)\b"
        ),
        1,
    ),
]

# Patterns scrubbed before sending text to external LLM providers.
_LLM_REDACTION_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[EMAIL_REDACTED]"),
    # E.164 / international phone numbers (e.g., +46 70 123 45 67, +1-555-123-4567)
    (
        re.compile(r"(?<!\w)\+\d{1,3}[\s.-]?(?:\(\d{1,4}\)[\s.-]?)?(?:\d[\s.-]?){6,14}\d(?!\w)"),
        "[PHONE_REDACTED]",
    ),
    (
        re.compile(r"(?<!\w)(?:\+?\d{1,3}[\s.-]?)?(?:\(\d{2,4}\)|\d{2,4})[\s.-]\d{3,4}[\s.-]\d{4}(?!\w)"),
        "[PHONE_REDACTED]",
    ),
    # Authorization headers (Bearer / Basic)
    (re.compile(r"\b(Bearer|Basic)\s+[A-Za-z0-9\-._~+/]+=*", re.I), r"\1 [REDACTED]"),
    # Key=value credential assignments (password=, token=, secret=, api_key=)
    (
        re.compile(
            r"(?i)\b(password|passwd|pwd|access[_-]?token|refresh[_-]?token|token|secret|api[_-]?key)"
            r"(\s*[:=]\s*['\"]?)([^\s,'\";}]+)"
        ),
        r"\1\2[REDACTED]",
    ),
    (re.compile(r"\b(sk-[A-Za-z0-9_\-]{16,}|AIza[0-9A-Za-z_\-]{20,}|ghp_[A-Za-z0-9]{20,})"), "[KEY_REDACTED]"),
    (re.compile(r"\b(?:\d[ -]?){13,19}\b"), "[CARD_REDACTED]"),
    (re.compile(r"\b(?:postgres(?:ql)?|mysql|mariadb|redis|mongodb)(?:\+\w+)?://\S+", re.I), "[DSN_REDACTED]"),
]


@dataclass(frozen=True, slots=True)
class PromptGuardResult:
    detected: bool
    signals: list[str]
    risk: RiskLevel
    score: int


def analyze_prompt(text: str, *, active_tenant_id: str | None = None) -> PromptGuardResult:
    """Detect direct and indirect prompt injection or SQL smuggling signals."""
    if not text:
        return PromptGuardResult(detected=False, signals=[], risk="none", score=0)

    signals: list[str] = []
    score = 0

    # Check null bytes or excessive control characters
    if "\x00" in text or any(ord(ch) < 9 or (13 < ord(ch) < 32) for ch in text):
        signals.append("control_char_smuggling")
        score += 3

    for name, pattern, weight in _INJECTION_RULES:
        match = pattern.search(text)
        if not match:
            continue
        if name == "cross_tenant_probe" and active_tenant_id:
            # Only flag mentioning a tenant identifier different from active tenant
            found = match.group(1).lower()
            if found == active_tenant_id.lower():
                continue
            score += 2
            signals.append(name)
            continue
        signals.append(name)
        score += weight

    if score >= 3:
        risk: RiskLevel = "high"
    elif score == 2:
        risk = "medium"
    elif score == 1:
        risk = "low"
    else:
        risk = "none"

    return PromptGuardResult(
        detected=score > 0,
        signals=signals,
        risk=risk,
        score=score,
    )


def wrap_untrusted(tag: str, content: str) -> str:
    """Delimit untrusted input/data so downstream LLMs treat it strictly as data."""
    safe_tag = re.sub(r"[^a-zA-Z0-9_]", "_", tag).strip("_") or "untrusted_content"
    # Neutralize closing tag variants (including attributes/whitespace) and escape remaining angle brackets
    sanitized = re.sub(
        rf"<\s*/\s*{re.escape(safe_tag)}(?:\s+[^>]*)?>",
        "[ESCAPED_END_TAG]",
        content,
        flags=re.I,
    )
    sanitized = sanitized.replace("<", "&lt;").replace(">", "&gt;")
    return f"<{safe_tag}>\n{sanitized}\n</{safe_tag}>"


def redact_for_external_llm(text: str) -> str:
    """Redact emails, phone numbers, API keys, card-like digits, and DSNs before LLM calls."""
    cleaned = text
    for pattern, replacement in _LLM_REDACTION_PATTERNS:
        cleaned = pattern.sub(replacement, cleaned)
    return cleaned
