"""Managed local-only SSH port-forwarding tunnel for reaching remote VM LLMs/OpenJev.

Supports `~/.ssh/config` aliases (e.g. `Host counting-server`) as well as explicit
`user@host`, port, and identity file overrides. Strictly disabled in `cloud` mode.
"""

from __future__ import annotations

import logging
import re
import shutil
import socket
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from fastapi import HTTPException

logger = logging.getLogger("designdojo.ssh_tunnel")

_SAFE_HOST_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:@-]{0,127}$")
_SAFE_USER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_SAFE_REMOTE_HOST_RE = re.compile(r"^[A-Za-z0-9\[][A-Za-z0-9._:\[\]-]{0,127}$")


@dataclass(frozen=True, slots=True)
class SshTunnelConfig:
    """Validated parameters for a local SSH `-L` port-forward."""

    host: str
    local_port: int = 8080
    remote_host: str = "127.0.0.1"
    remote_port: int = 8080
    user: str = ""
    port: int | None = None
    identity_file: str = ""


def list_ssh_config_hosts(config_path: Path | None = None) -> list[str]:
    """Reads non-wildcard `Host` aliases from `~/.ssh/config` (never reads private keys)."""
    path = config_path if config_path is not None else (Path.home() / ".ssh" / "config")
    if not path.is_file():
        return []
    hosts: list[str] = []
    seen: set[str] = set()
    try:
        for raw_line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = raw_line.split("#", 1)[0].strip()
            if not line:
                continue
            parts = line.split()
            if len(parts) < 2 or parts[0].lower() != "host":
                continue
            for token in parts[1:]:
                if any(ch in token for ch in ("*", "?", "!")):
                    continue
                if _SAFE_HOST_RE.match(token) and token not in seen:
                    seen.add(token)
                    hosts.append(token)
    except OSError:
        return []
    return hosts


def validate_ssh_tunnel_config(cfg: SshTunnelConfig) -> SshTunnelConfig:
    """Validates SSH tunnel parameters against argument injection and invalid port ranges."""
    host = (cfg.host or "").strip()
    if not host or host.startswith("-") or not _SAFE_HOST_RE.match(host):
        raise HTTPException(
            status_code=422,
            detail="Invalid SSH host. Use a ~/.ssh/config alias (e.g. counting-server) or user@ip.",
        )

    user = (cfg.user or "").strip()
    if user and (user.startswith("-") or not _SAFE_USER_RE.match(user)):
        raise HTTPException(status_code=422, detail="Invalid SSH username.")

    remote_host = (cfg.remote_host or "127.0.0.1").strip()
    if remote_host.startswith("-") or not _SAFE_REMOTE_HOST_RE.match(remote_host):
        raise HTTPException(status_code=422, detail="Invalid remote forward host.")

    for label, port_val in (("local_port", cfg.local_port), ("remote_port", cfg.remote_port)):
        if not isinstance(port_val, int) or not (1 <= port_val <= 65535):
            raise HTTPException(status_code=422, detail=f"Invalid {label}: must be 1..65535.")

    if cfg.port is not None and (not isinstance(cfg.port, int) or not (1 <= cfg.port <= 65535)):
        raise HTTPException(status_code=422, detail="Invalid SSH port: must be 1..65535.")

    identity = (cfg.identity_file or "").strip()
    if identity:
        if identity.startswith("-") or "\n" in identity or "\r" in identity:
            raise HTTPException(status_code=422, detail="Invalid SSH identity file path.")

    return SshTunnelConfig(
        host=host,
        local_port=cfg.local_port,
        remote_host=remote_host,
        remote_port=cfg.remote_port,
        user=user,
        port=cfg.port,
        identity_file=identity,
    )


def build_ssh_command(cfg: SshTunnelConfig, ssh_binary: str = "ssh") -> list[str]:
    """Constructs a shell-free OpenSSH local-forward argv list (`-L 127.0.0.1:...`)."""
    validated = validate_ssh_tunnel_config(cfg)
    cmd = [
        ssh_binary,
        "-N",
        "-o",
        "BatchMode=yes",
        "-o",
        "ExitOnForwardFailure=yes",
        "-o",
        "ServerAliveInterval=30",
        "-o",
        "ServerAliveCountMax=3",
    ]
    if validated.identity_file:
        expanded = str(Path(validated.identity_file).expanduser())
        cmd.extend(["-o", "IdentitiesOnly=yes", "-i", expanded])
    if validated.port is not None:
        cmd.extend(["-p", str(validated.port)])

    cmd.extend(
        [
            "-L",
            f"127.0.0.1:{validated.local_port}:{validated.remote_host}:{validated.remote_port}",
        ]
    )

    target = (
        f"{validated.user}@{validated.host}"
        if validated.user and "@" not in validated.host
        else validated.host
    )
    cmd.append(target)
    return cmd


def _is_local_port_open(port: int, timeout: float = 0.25) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout):
            return True
    except OSError:
        return False


class SshTunnelManager:
    """Thread-safe lifecycle manager for one managed local SSH port-forward process."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._proc: subprocess.Popen[str] | None = None
        self._config: SshTunnelConfig | None = None
        self._last_error: str | None = None

    def _refresh_process_state_locked(self) -> bool:
        if self._proc is None:
            return False
        rc = self._proc.poll()
        if rc is None:
            return True
        # Process exited unexpectedly; collect stderr
        stderr_text = ""
        try:
            if self._proc.stderr is not None:
                stderr_text = (self._proc.stderr.read() or "").strip()
        except Exception:
            pass
        self._last_error = stderr_text or f"SSH tunnel exited with code {rc}."
        self._proc = None
        return False

    def status(self, *, ssh_config_path: Path | None = None) -> dict[str, object]:
        """Returns current tunnel state, forwarded local URL, and discovered SSH host aliases."""
        with self._lock:
            connected = self._refresh_process_state_locked()
            cfg = self._config
            pid = self._proc.pid if connected and self._proc is not None else None
            err = self._last_error

        local_port = cfg.local_port if cfg else 8080
        return {
            "connected": connected,
            "pid": pid,
            "host": cfg.host if cfg else "",
            "user": cfg.user if cfg else "",
            "port": cfg.port if cfg else None,
            "identity_file": cfg.identity_file if cfg else "",
            "local_port": local_port,
            "remote_host": cfg.remote_host if cfg else "127.0.0.1",
            "remote_port": cfg.remote_port if cfg else 8080,
            "local_base_url": f"http://127.0.0.1:{local_port}/v1" if connected else "",
            "local_origin_url": f"http://127.0.0.1:{local_port}" if connected else "",
            "error": err,
            "ssh_available": shutil.which("ssh") is not None,
            "config_hosts": list_ssh_config_hosts(ssh_config_path),
        }

    def connect(self, cfg: SshTunnelConfig, *, wait_seconds: float = 6.0) -> dict[str, object]:
        """Starts (or restarts) a managed local SSH tunnel and waits until the port listens."""
        validated = validate_ssh_tunnel_config(cfg)
        ssh_bin = shutil.which("ssh")
        if not ssh_bin:
            raise HTTPException(
                status_code=503,
                detail="OpenSSH client (`ssh`) was not found in PATH on this machine.",
            )

        with self._lock:
            self._disconnect_locked()
            self._last_error = None
            cmd = build_ssh_command(validated, ssh_binary=ssh_bin)
            logger.info(
                "Starting local SSH tunnel: 127.0.0.1:%d -> %s:%d via %s",
                validated.local_port,
                validated.remote_host,
                validated.remote_port,
                validated.host,
            )
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
            )
            self._proc = proc
            self._config = validated

        deadline = time.monotonic() + max(0.5, wait_seconds)
        while time.monotonic() < deadline:
            with self._lock:
                if not self._refresh_process_state_locked():
                    err = self._last_error or "SSH tunnel terminated before opening."
                    raise HTTPException(status_code=502, detail=err)
            if _is_local_port_open(validated.local_port):
                return self.status()
            time.sleep(0.15)

        with self._lock:
            if not self._refresh_process_state_locked():
                err = self._last_error or "SSH tunnel failed to connect."
                raise HTTPException(status_code=502, detail=err)
            # Process is still alive but local port never opened within timeout
            self._disconnect_locked()
            self._last_error = (
                f"Timed out waiting for SSH tunnel on 127.0.0.1:{validated.local_port}. "
                "Verify key auth (`BatchMode=yes`) and VPN connectivity."
            )
            raise HTTPException(status_code=504, detail=self._last_error)

    def _disconnect_locked(self) -> None:
        if self._proc is None:
            return
        try:
            self._proc.terminate()
            self._proc.wait(timeout=3.0)
        except Exception:
            try:
                self._proc.kill()
                self._proc.wait(timeout=2.0)
            except Exception:
                pass
        finally:
            if self._proc.stderr is not None:
                try:
                    self._proc.stderr.close()
                except Exception:
                    pass
            self._proc = None

    def disconnect(self) -> dict[str, object]:
        """Cleanly terminates the managed SSH tunnel child process if running."""
        with self._lock:
            self._disconnect_locked()
            self._last_error = None
        return self.status()


ssh_tunnel_manager = SshTunnelManager()
