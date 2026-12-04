"""Regression tests for the eval runner's console encoding handling (#47)."""

from __future__ import annotations

import io
import os
import subprocess
import sys
from pathlib import Path

from designdojo.core.console import configure_console_encoding

REPO_ROOT = Path(__file__).resolve().parents[2]
BOX_ART = "🥋 ──── ════"


class _EncodingLockedStream:
    """Mimics a wrapper that accepts a new error mode but not a new encoding."""

    def __init__(self) -> None:
        self.calls: list[dict[str, str]] = []

    def reconfigure(self, **kwargs: str) -> None:
        self.calls.append(kwargs)
        if "encoding" in kwargs:
            raise ValueError("encoding is fixed")


class _PlainStream:
    """Mimics a stream (or test double) without a ``reconfigure`` hook."""

    def write(self, text: str) -> int:
        return len(text)


class _BrokenStream:
    """Mimics a closed or otherwise unusable stream."""

    def reconfigure(self, **kwargs: str) -> None:
        raise OSError("stream is closed")


def test_cp1252_stream_is_reconfigured_to_utf8():
    buffer = io.BytesIO()
    stream = io.TextIOWrapper(buffer, encoding="cp1252")

    configured = configure_console_encoding(stream)

    assert configured == ["TextIOWrapper"]
    assert stream.encoding == "utf-8"
    stream.write(BOX_ART)
    stream.flush()
    assert buffer.getvalue().decode("utf-8") == BOX_ART


def test_falls_back_to_replace_when_encoding_cannot_change():
    stream = _EncodingLockedStream()

    configured = configure_console_encoding(stream)

    assert configured == ["_EncodingLockedStream"]
    assert stream.calls == [
        {"encoding": "utf-8", "errors": "replace"},
        {"errors": "replace"},
    ]


def test_streams_without_reconfigure_are_ignored():
    assert configure_console_encoding(_PlainStream(), object(), None) == []


def test_broken_stream_never_raises():
    assert configure_console_encoding(_BrokenStream()) == []


def test_frozen_runner_survives_a_cp1252_console(tmp_path):
    """The runner repairs a legacy console itself; the caller sets no UTF-8 opt-in."""
    env = os.environ.copy()
    env["LLM_PROVIDER"] = "mock"
    # Emulate a stock Windows console even when the host locale is UTF-8.
    env["PYTHONIOENCODING"] = "cp1252"
    env["PYTHONUTF8"] = "0"

    result = subprocess.run(
        [
            sys.executable,
            str(REPO_ROOT / "scripts" / "run_evals.py"),
            "--suite",
            "frozen",
            "--case",
            "MOD-001",
            "--output",
            str(tmp_path / "eval.json"),
        ],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        timeout=180,
        check=False,
    )

    stderr = result.stderr.decode("utf-8", errors="replace")
    assert result.returncode == 0, stderr
    assert "UnicodeEncodeError" not in stderr

    stdout = result.stdout.decode("utf-8")
    assert "MOD-001" in stdout
    assert "═" in stdout
