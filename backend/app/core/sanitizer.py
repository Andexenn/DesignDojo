"""Unicode and UTF-8 string sanitization helpers.

Prevents surrogate code points (e.g. \\ud800-\\udfff) from causing
UnicodeEncodeError during JSON serialization (httpx, json.dumps)
or SQLite storage operations in Linux/Docker environments.
"""

from __future__ import annotations

from typing import Any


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
