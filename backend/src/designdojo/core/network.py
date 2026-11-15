"""Network utilities for port discovery, availability checks, and server binding."""

from __future__ import annotations

import socket


def is_port_in_use(port: int, host: str = "127.0.0.1") -> bool:
    """Checks if a TCP port is currently occupied and unable to bind.

    Tests connecting first, and then binding on the specified host as well as loopback (127.0.0.1)
    to prevent collision with services bound exclusively to localhost.
    """
    hosts_to_test = {host, "127.0.0.1"} if host not in ("0.0.0.0", "::") else {host}
    for h in hosts_to_test:
        # Check if already actively listening
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(0.2)
                if s.connect_ex((h, port)) == 0:
                    return True
        except OSError:
            pass

        # Check if port cannot be bound
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.bind((h, port))
        except OSError:
            return True
    return False


def find_available_port(
    start_port: int = 8000,
    host: str = "127.0.0.1",
    max_attempts: int = 100,
) -> int:
    """Finds the first available port starting from start_port up to start_port + max_attempts."""
    for candidate_port in range(start_port, start_port + max_attempts):
        if not is_port_in_use(candidate_port, host):
            return candidate_port
    raise RuntimeError(
        f"Unable to find an available port in range {start_port}–{start_port + max_attempts}."
    )
