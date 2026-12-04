"""Console encoding helpers for scripts that print Unicode output.

Windows consoles default to a legacy code page (usually cp1252) when stdout is
redirected to a pipe. Printing box-drawing characters or emoji then raises
``UnicodeEncodeError`` and aborts the script before it can report anything.
Reconfiguring the streams at startup keeps the formatting readable where the
console supports UTF-8 and degrades gracefully where it does not.
"""

from __future__ import annotations

import sys
from typing import Any

_UTF8 = "utf-8"
_REPLACE = "replace"


def _stream_label(stream: Any) -> str:
    """Returns a short, stable label for a stream, used in the status result."""
    if stream is sys.stdout:
        return "stdout"
    if stream is sys.stderr:
        return "stderr"
    if stream is sys.stdin:
        return "stdin"
    name = getattr(stream, "name", None)
    if isinstance(name, str) and name:
        return name
    return type(stream).__name__


def _try_reconfigure(reconfigure: Any, **kwargs: str) -> bool:
    try:
        reconfigure(**kwargs)
    except Exception:
        return False
    return True


def configure_console_encoding(*streams: Any) -> list[str]:
    """Makes console streams safe for non-ASCII output.

    For every stream that exposes ``reconfigure`` this first switches to UTF-8
    with ``errors="replace"``. If the stream refuses to change encoding (some
    wrappers and test doubles do), it keeps the native encoding and only sets
    ``errors="replace"`` so unsupported characters become ``?`` instead of
    raising.

    The helper never raises: a stream that cannot be reconfigured at all is
    simply left untouched. It returns the labels of the streams it successfully
    reconfigured, which keeps it easy to assert on in tests.
    """
    configured: list[str] = []
    for stream in streams:
        reconfigure = getattr(stream, "reconfigure", None)
        if not callable(reconfigure):
            continue
        if _try_reconfigure(reconfigure, encoding=_UTF8, errors=_REPLACE):
            configured.append(_stream_label(stream))
            continue
        if _try_reconfigure(reconfigure, errors=_REPLACE):
            configured.append(_stream_label(stream))
    return configured
