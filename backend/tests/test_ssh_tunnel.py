"""Tests for local/VPN private host classification and managed SSH port-forwarding."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
from designdojo.config import Settings
from designdojo.core.dependencies import get_config_service, get_settings
from designdojo.core.ssh_tunnel import (
    SshTunnelConfig,
    build_ssh_command,
    list_ssh_config_hosts,
    validate_ssh_tunnel_config,
)
from designdojo.core.url_guard import is_private_or_local_url
from designdojo.llm.client import UniversalLLMClient
from designdojo.main import create_app
from designdojo.services.config_service import ConfigService
from fastapi import HTTPException


def test_is_private_or_local_url_classifies_vpn_and_ssh_hosts() -> None:
    """Private LAN/VPN VMs, Tailscale CGNAT, and SSH localhost forwards are treated as local."""
    assert is_private_or_local_url("http://192.168.20.166:8080/v1") is True
    assert is_private_or_local_url("http://127.0.0.1:8080/v1") is True
    assert is_private_or_local_url("http://localhost:11434/v1") is True
    assert is_private_or_local_url("http://10.0.2.15:8080/v1") is True
    assert is_private_or_local_url("http://100.88.12.5:8010") is True
    assert is_private_or_local_url("http://ryan-a1.ts.net:8010") is True
    assert (
        is_private_or_local_url(
            "http://counting-server:8080/v1", trusted_hosts=frozenset({"counting-server"})
        )
        is True
    )
    assert is_private_or_local_url("https://api.openai.com/v1") is False
    assert is_private_or_local_url("https://openrouter.ai/api/v1") is False


def test_llm_client_keyless_on_vpn_or_ssh_but_strict_on_public_cloud() -> None:
    """Self-hosted VPN / SSH OpenAI-compatible hosts work without an API key."""
    vpn_client = UniversalLLMClient(
        provider="openai",
        api_key="",
        base_url="http://192.168.20.166:8080/v1",
        model="qwen3.5:4b",
    )
    assert vpn_client.api_key == "local"

    ssh_client = UniversalLLMClient(
        provider="openai",
        api_key="",
        base_url="http://127.0.0.1:8080/v1",
        model="qwen3.5:4b",
    )
    assert ssh_client.api_key == "local"

    cloud_client = UniversalLLMClient(
        provider="openai",
        api_key="",
        base_url="https://api.openai.com/v1",
        model="gpt-4o-mini",
    )
    with pytest.raises(ValueError, match="API key missing"):
        cloud_client.generate([{"role": "user", "content": "Hello"}])


def test_ssh_config_host_parser_reads_aliases_and_skips_wildcards(tmp_path: Path) -> None:
    """Parses real `~/.ssh/config` aliases (like counting-server) while ignoring wildcards."""
    cfg = tmp_path / "ssh_config"
    cfg.write_text(
        """
# Team GPU / CPU VM over VPN
Host counting-server
  HostName 192.168.20.166
  User counting
  Port 22
  IdentityFile ~/.ssh/id_ed25519_cus
  IdentitiesOnly yes

Host ryan-a1 backup-vm
  HostName 100.64.0.5

Host *
  ServerAliveInterval 60
""",
        encoding="utf-8",
    )
    assert list_ssh_config_hosts(cfg) == ["counting-server", "ryan-a1", "backup-vm"]


def test_build_ssh_command_and_argument_injection_guards() -> None:
    """Constructs safe shell-free OpenSSH argv and blocks flag injection."""
    cmd_alias = build_ssh_command(
        SshTunnelConfig(host="counting-server", local_port=8080, remote_port=8080),
        ssh_binary="ssh",
    )
    assert cmd_alias[:4] == ["ssh", "-N", "-o", "BatchMode=yes"]
    assert "-L" in cmd_alias
    assert "127.0.0.1:8080:127.0.0.1:8080" in cmd_alias
    assert cmd_alias[-1] == "counting-server"
    assert "-i" not in cmd_alias

    cmd_explicit = build_ssh_command(
        SshTunnelConfig(
            host="192.168.20.166",
            user="counting",
            port=2222,
            identity_file="~/.ssh/id_ed25519_cus",
            local_port=18080,
            remote_host="127.0.0.1",
            remote_port=8080,
        ),
        ssh_binary="ssh",
    )
    assert "-p" in cmd_explicit and "2222" in cmd_explicit
    assert "-i" in cmd_explicit
    assert "IdentitiesOnly=yes" in cmd_explicit
    assert "127.0.0.1:18080:127.0.0.1:8080" in cmd_explicit
    assert cmd_explicit[-1] == "counting@192.168.20.166"

    for bad_cfg in [
        SshTunnelConfig(host="-oProxyCommand=calc"),
        SshTunnelConfig(host="counting-server", identity_file="-i/etc/passwd"),
        SshTunnelConfig(host="counting-server", local_port=0),
        SshTunnelConfig(host="counting-server", remote_port=70000),
        SshTunnelConfig(host="counting-server", remote_host="-oBad"),
    ]:
        with pytest.raises(HTTPException) as exc_info:
            validate_ssh_tunnel_config(bad_cfg)
        assert exc_info.value.status_code == 422


@pytest.mark.asyncio
async def test_ssh_endpoints_gated_strictly_to_local_mode(tmp_path: Path) -> None:
    """All `/api/config/ssh/*` routes return 403 in cloud mode and 200 status in local mode."""
    cloud_settings = Settings(_env_file=None, deployment_mode="cloud", llm_provider="mock")
    cloud_svc = ConfigService(settings=cloud_settings, config_path=tmp_path / "cloud.json")
    cloud_app = create_app(custom_settings=cloud_settings)
    cloud_app.dependency_overrides[get_settings] = lambda: cloud_settings
    cloud_app.dependency_overrides[get_config_service] = lambda: cloud_svc

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=cloud_app), base_url="http://test"
    ) as client:
        caps = (await client.get("/api/config/capabilities")).json()
        assert caps["ssh_tunnel_supported"] is False
        assert (await client.get("/api/config/ssh/status")).status_code == 403
        assert (
            await client.post("/api/config/ssh/connect", json={"host": "counting-server"})
        ).status_code == 403
        assert (await client.post("/api/config/ssh/disconnect")).status_code == 403

    local_settings = Settings(_env_file=None, deployment_mode="local", llm_provider="mock")
    local_svc = ConfigService(settings=local_settings, config_path=tmp_path / "local.json")
    local_app = create_app(custom_settings=local_settings)
    local_app.dependency_overrides[get_settings] = lambda: local_settings
    local_app.dependency_overrides[get_config_service] = lambda: local_svc

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=local_app), base_url="http://test"
    ) as client:
        caps = (await client.get("/api/config/capabilities")).json()
        assert caps["ssh_tunnel_supported"] is True
        st = await client.get("/api/config/ssh/status")
        assert st.status_code == 200
        assert "connected" in st.json()
        assert "config_hosts" in st.json()
