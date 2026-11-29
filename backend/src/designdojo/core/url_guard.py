"""Anti-SSRF outbound URL validation for cloud multi-user BYOK & OpenJev endpoints."""

from __future__ import annotations

import ipaddress
import socket
from collections.abc import Callable
from typing import Literal
from urllib.parse import urlparse

from fastapi import HTTPException

ALLOWED_CLOUD_LLM_HOSTS: frozenset[str] = frozenset(
    {
        "api.openai.com",
        "openrouter.ai",
        "api.anthropic.com",
        "generativelanguage.googleapis.com",
        "api.groq.com",
    }
)

_BLOCKED_HOST_SUFFIXES: tuple[str, ...] = (
    ".local",
    ".internal",
    ".localhost",
    ".home.arpa",
    ".lan",
)


def _is_blocked_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Returns True if an IP belongs to private, loopback, metadata, or non-public space."""
    if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped is not None:
        ip_obj = ip_obj.ipv4_mapped
    return bool(
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    )


_CGNAT_NET = ipaddress.ip_network("100.64.0.0/10")


def is_private_or_local_url(
    raw_url: str,
    *,
    trusted_hosts: frozenset[str] | set[str] | None = None,
) -> bool:
    """Returns True for localhost, RFC1918 LAN/VPN, Tailscale CGNAT, or trusted private hosts.

    Used in `DEPLOYMENT_MODE=local` so remote VMs reached over VPN (e.g. `192.168.20.166:8080`)
    or SSH local port-forwards (`127.0.0.1:8080`) are treated as self-hosted local endpoints.
    """
    parsed = urlparse((raw_url or "").strip())
    hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    if not hostname:
        return False
    if trusted_hosts and hostname in {h.strip().lower() for h in trusted_hosts if h.strip()}:
        return True
    if hostname in ("localhost", "localhost.localdomain") or any(
        hostname.endswith(sfx) for sfx in (*_BLOCKED_HOST_SUFFIXES, ".ts.net")
    ):
        return True
    try:
        ip_obj = ipaddress.ip_address(hostname)
    except ValueError:
        return False
    if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped is not None:
        ip_obj = ip_obj.ipv4_mapped
    if isinstance(ip_obj, ipaddress.IPv4Address) and ip_obj in _CGNAT_NET:
        return True
    return _is_blocked_ip(ip_obj)


def resolve_host_ips(hostname: str, port: int) -> list[str]:
    """Resolves a hostname to its IPv4/IPv6 addresses via system DNS."""
    infos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    ips: list[str] = []
    for info in infos:
        sockaddr = info[4]
        if sockaddr and isinstance(sockaddr[0], str):
            ips.append(sockaddr[0])
    return ips


def validate_outbound_url(
    raw_url: str,
    *,
    deployment_mode: str = "local",
    kind: Literal["llm", "jev"] = "llm",
    provider: str | None = None,
    ip_resolver: Callable[[str, int], list[str]] | None = None,
) -> str:
    """Validates an outbound LLM or OpenJev URL, enforcing strict anti-SSRF in cloud mode."""
    cleaned = (raw_url or "").strip().rstrip("/")
    parsed = urlparse(cleaned)
    mode = (deployment_mode or "local").strip().lower()
    prov = (provider or "").strip().lower()

    if mode == "cloud" and kind == "llm" and prov == "ollama":
        raise HTTPException(
            status_code=422,
            detail=(
                "Local Ollama models cannot be reached from the cloud server. "
                "Run `uvx designdojo serve` locally to use Ollama."
            ),
        )

    if not parsed.scheme or not parsed.netloc or not parsed.hostname:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid {kind.upper()} endpoint URL. Provide a valid URL with a hostname.",
        )

    if parsed.username or parsed.password:
        raise HTTPException(
            status_code=422,
            detail="Embedded credentials in URLs are not permitted.",
        )

    if mode != "cloud":
        if parsed.scheme not in ("http", "https"):
            raise HTTPException(
                status_code=422,
                detail=f"Invalid {kind.upper()} URL scheme '{parsed.scheme}'. Use http:// or https://.",
            )
        return cleaned

    # Strict cloud anti-SSRF enforcement
    if parsed.scheme != "https":
        raise HTTPException(
            status_code=422,
            detail=(
                f"Cloud mode requires an https:// URL for custom {kind.upper()} endpoints "
                f"(received '{parsed.scheme}://')."
            ),
        )

    hostname = parsed.hostname.strip().lower().rstrip(".")
    if hostname in ("localhost", "localhost.localdomain") or any(
        hostname.endswith(sfx) for sfx in _BLOCKED_HOST_SUFFIXES
    ):
        raise HTTPException(
            status_code=422,
            detail=f"Host '{hostname}' is blocked in cloud mode (loopback/local host not allowed).",
        )

    # Check literal IPv4 / IPv6 addresses immediately before DNS resolution
    try:
        literal_ip = ipaddress.ip_address(hostname)
    except ValueError:
        literal_ip = None

    if literal_ip is not None:
        if _is_blocked_ip(literal_ip):
            raise HTTPException(
                status_code=422,
                detail=f"Target IP '{hostname}' is blocked in cloud mode (non-public address).",
            )
        return cleaned

    # Official cloud LLM provider hosts over HTTPS are explicitly allowlisted
    if kind == "llm" and hostname in ALLOWED_CLOUD_LLM_HOSTS:
        return cleaned

    # Resolve arbitrary hostnames and verify every returned IP is publicly routable
    port = parsed.port or 443
    resolver = ip_resolver or resolve_host_ips
    try:
        resolved_ips = resolver(hostname, port)
    except OSError as exc:
        raise HTTPException(
            status_code=422,
            detail=f"Could not resolve {kind.upper()} host '{hostname}' in cloud mode.",
        ) from exc

    if not resolved_ips:
        raise HTTPException(
            status_code=422,
            detail=f"Host '{hostname}' did not resolve to any valid public IP address.",
        )

    for ip_str in resolved_ips:
        try:
            ip_obj = ipaddress.ip_address(ip_str)
        except ValueError as exc:
            raise HTTPException(
                status_code=422,
                detail=f"Host '{hostname}' resolved to an invalid IP address.",
            ) from exc
        if _is_blocked_ip(ip_obj):
            raise HTTPException(
                status_code=422,
                detail=(
                    f"Host '{hostname}' resolves to a private or restricted IP address "
                    "and is blocked in cloud mode."
                ),
            )

    return cleaned
