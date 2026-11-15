from __future__ import annotations

import socket

import pytest

from designdojo.core.network import find_available_port, is_port_in_use


def test_is_port_in_use_on_free_port():
    # Bind an ephemeral port, close it, and test
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        free_port = s.getsockname()[1]

    # Now that socket is closed, port should be free
    assert is_port_in_use(free_port, "127.0.0.1") is False


def test_is_port_in_use_on_busy_port():
    # Keep socket actively bound and listening
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("127.0.0.1", 0))
        s.listen(1)
        busy_port = s.getsockname()[1]

        # Port should be detected as in use
        assert is_port_in_use(busy_port, "127.0.0.1") is True


def test_find_available_port_skips_busy_port():
    # Reserve an ephemeral port
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("127.0.0.1", 0))
        s.listen(1)
        busy_port = s.getsockname()[1]

        # Searching starting from busy_port should return a different port > busy_port
        available = find_available_port(start_port=busy_port, host="127.0.0.1", max_attempts=10)
        assert available > busy_port
        assert is_port_in_use(available, "127.0.0.1") is False


def test_find_available_port_raises_on_exhaustion():
    # Max attempts = 0 should immediately raise RuntimeError
    with pytest.raises(RuntimeError, match="Unable to find an available port"):
        find_available_port(start_port=8000, host="127.0.0.1", max_attempts=0)


def test_cli_cmd_web_switches_when_port_busy(monkeypatch):
    import argparse
    from unittest.mock import patch

    from designdojo.cli import cmd_web

    # Occupy port 8000
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("127.0.0.1", 0))
        s.listen(1)
        busy_port = s.getsockname()[1]

        args = argparse.Namespace(host="127.0.0.1", port=busy_port, no_browser=True)
        with patch("uvicorn.run") as mock_uvicorn:
            cmd_web(args)
            _, kwargs = mock_uvicorn.call_args
            assert kwargs["port"] > busy_port
            assert kwargs["host"] == "127.0.0.1"
