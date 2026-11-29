"""Unicode and UTF-8 string sanitization helpers.

Prevents surrogate code points (e.g. \\ud800-\\udfff) from causing
UnicodeEncodeError during JSON serialization (httpx, json.dumps)
or SQLite storage operations in Linux/Docker environments.
"""

from __future__ import annotations

import re
from typing import Any

_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    # OpenRouter, Anthropic, OpenAI, Groq, Google Gemini keys
    (re.compile(r"\bsk-or-v1-[A-Za-z0-9_-]{8,}\b"), "[REDACTED_KEY]"),
    (re.compile(r"\bsk-ant-[A-Za-z0-9_-]{8,}\b"), "[REDACTED_KEY]"),
    (re.compile(r"\bsk-(?:proj-|svcacct-|test-|user-)?[A-Za-z0-9_-]{12,}\b"), "[REDACTED_KEY]"),
    (re.compile(r"\bAIza[A-Za-z0-9_-]{20,}\b"), "[REDACTED_KEY]"),
    (re.compile(r"\bgsk_[A-Za-z0-9_-]{12,}\b"), "[REDACTED_KEY]"),
    # Authorization / Bearer headers and query-string keys (?key=...)
    (re.compile(r"(?i)(Bearer\s+)[A-Za-z0-9._~+/=-]{6,}"), r"\1[REDACTED]"),
    (re.compile(r"(?i)([?&](?:api_?key|key|token)=)[^&\s\"']+"), r"\1[REDACTED]"),
    (
        re.compile(r"(?i)((?:x-api-key|x-llm-api-key|x-jev-api-key|api[_-]?key)\s*[:=]\s*)([^\s,\"'}]+)"),
        r"\1[REDACTED]",
    ),
)


def redact_secrets(val: Any) -> str:
    """Strips API keys, Bearer tokens, and secret query parameters from text."""
    text = sanitize_str(val)
    for pattern, replacement in _SECRET_PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def redact_secrets_in_obj(obj: Any) -> Any:
    """Recursively redacts secrets from strings inside nested collections."""
    if isinstance(obj, str):
        return redact_secrets(obj)
    if isinstance(obj, dict):
        return {redact_secrets_in_obj(k): redact_secrets_in_obj(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [redact_secrets_in_obj(item) for item in obj]
    if isinstance(obj, tuple):
        return tuple(redact_secrets_in_obj(item) for item in obj)
    if isinstance(obj, set):
        return {redact_secrets_in_obj(item) for item in obj}
    return obj


def sanitize_str(val: Any) -> str:
    """Sanitizes a string to ensure it is valid UTF-8 and contains no lone surrogates."""
    if not isinstance(val, str):
        val = str(val) if val is not None else ""
    try:
        # If the string was decoded with 'surrogateescape', re-encoding can recover valid UTF-8
        return val.encode("utf-8", "surrogateescape").decode("utf-8")
    except Exception:
        # Otherwise, replace any unencodable or lone surrogate characters with '?'
        return val.encode("utf-8", "replace").decode("utf-8")


def sanitize_unicode(obj: Any) -> Any:
    """Recursively sanitizes strings inside collections (dict, list, tuple, set)
    and scalar values.
    """
    if isinstance(obj, str):
        return sanitize_str(obj)
    elif isinstance(obj, dict):
        return {sanitize_unicode(k): sanitize_unicode(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [sanitize_unicode(item) for item in obj]
    elif isinstance(obj, tuple):
        return tuple(sanitize_unicode(item) for item in obj)
    elif isinstance(obj, set):
        return {sanitize_unicode(item) for item in obj}
    return obj
