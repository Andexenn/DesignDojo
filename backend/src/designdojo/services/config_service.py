"""Service managing LLM provider and OpenJev credentials and local persistence."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import urlparse

from fastapi import HTTPException

from designdojo.config import (
    PROVIDER_DEFAULTS,
    Settings,
    get_user_config_path,
    save_user_config,
)
from designdojo.core.sanitizer import redact_secrets
from designdojo.core.ssh_tunnel import SshTunnelConfig, ssh_tunnel_manager
from designdojo.core.url_guard import is_private_or_local_url, validate_outbound_url
from designdojo.llm.openjev_client import OpenJevClient, openjev_client
from designdojo.schemas.config import (
    CapabilitiesResponse,
    ConfigResponse,
    ConfigUpdateRequest,
    ConfigUpdateResponse,
    JevHealthCheckRequest,
    JevHealthCheckResponse,
    ProviderDefault,
    SshTunnelConnectRequest,
    SshTunnelStatusResponse,
)


def _mask_key(key: str) -> str:
    if len(key) > 12:
        return f"{key[:8]}...{key[-4:]}"
    return "configured" if key else ""


def _is_valid_http_url(raw_url: str) -> bool:
    parsed = urlparse(raw_url.strip())
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


class ConfigService:
    """Encapsulates runtime provider & OpenJev credentials and ~/.designdojo/config.json I/O."""

    def __init__(self, settings: Settings, config_path: Path | None = None) -> None:
        self.settings = settings
        self.config_path = get_user_config_path(config_path)
        self.config_dir = self.config_path.parent

    def _active_key_status(self) -> tuple[bool, str]:
        resolved = self.settings.resolve_provider()
        if resolved == "ollama":
            return True, "local (no key required)"
        if resolved == "mock":
            return False, ""
        key = self.settings.get_provider_api_key(resolved)
        if not key and self.settings.deployment_mode != "cloud":
            base_url = self.settings.get_provider_base_url(resolved)
            if is_private_or_local_url(
                base_url, trusted_hosts=self.settings.trusted_private_hosts_set
            ):
                return True, "local / VPN (no key required)"
        return bool(key), _mask_key(key)

    def _jev_status(self) -> tuple[bool, str, bool, str]:
        mode = self.settings.resolved_jev_mode
        enabled = mode in ("active", "shadow")
        jev_key = (self.settings.jev_api_key or "").strip()
        return enabled, mode, bool(jev_key), _mask_key(jev_key)

    def get_capabilities(self) -> CapabilitiesResponse:
        """Advertises deployment mode, BYOK persistence rules, and free-tier quotas to the UI."""
        is_cloud = self.settings.deployment_mode == "cloud"
        has_key, _ = self._active_key_status()
        free_tier_available = bool(has_key or self.settings.resolve_provider() == "mock")
        return CapabilitiesResponse(
            mode=self.settings.deployment_mode,
            config_persistence_allowed=not is_cloud,
            ollama_supported=not is_cloud,
            ssh_tunnel_supported=not is_cloud,
            free_tier_available=free_tier_available,
            openrouter_oauth=bool(self.settings.openrouter_oauth_enabled),
            free_tier_turns_per_hour=self.settings.free_tier_turns_per_hour,
            free_tier_sessions_per_hour=self.settings.free_tier_sessions_per_hour,
        )

    def get_config_status(self) -> ConfigResponse:
        """Returns the currently active LLM provider, OpenJev status, and defaults."""
        is_cloud = self.settings.deployment_mode == "cloud"
        has_key, masked = self._active_key_status()
        jev_enabled, jev_mode, jev_has_key, jev_masked_key = self._jev_status()
        defaults = {
            name: ProviderDefault(**vals)
            for name, vals in PROVIDER_DEFAULTS.items()
            if name != "mock" and (not is_cloud or name != "ollama")
        }

        resolved_provider = self.settings.resolve_provider()
        public_base_url = (
            PROVIDER_DEFAULTS.get(resolved_provider, {}).get("base_url", "")
            if is_cloud
            else self.settings.get_provider_base_url()
        )

        return ConfigResponse(
            deployment_mode=self.settings.deployment_mode,
            provider=resolved_provider if is_cloud else self.settings.llm_provider,
            model=self.settings.get_provider_model(),
            base_url=public_base_url,
            has_key=has_key,
            masked_key="" if is_cloud else masked,
            llm_disable_thinking=bool(self.settings.llm_disable_thinking),
            provider_defaults=defaults,
            jev_enabled=jev_enabled,
            jev_mode=jev_mode,
            jev_strategy=(self.settings.jev_strategy or "selective").strip().lower(),
            jev_base_url="" if is_cloud else self.settings.jev_base_url,
            jev_has_key=jev_has_key,
            jev_masked_key="" if is_cloud else jev_masked_key,
        )

    def update_config(self, payload: ConfigUpdateRequest) -> ConfigUpdateResponse:
        """Updates in-memory LLM & OpenJev settings and persists to disk.

        Disabled in `DEPLOYMENT_MODE=cloud` (HTTP 403) so public users cannot
        mutate shared server state or exfiltrate server keys.
        """
        if self.settings.deployment_mode == "cloud":
            raise HTTPException(
                status_code=403,
                detail=(
                    "Server-side config persistence is disabled in cloud mode. "
                    "Store your key in browser sessionStorage and send per-request BYOK headers."
                ),
            )
        wants_jev_on = payload.jev_enabled is True or (
            payload.jev_enabled is None
            and (payload.jev_mode or "").strip().lower() in ("active", "shadow")
        )
        if wants_jev_on:
            eff_url = (
                payload.jev_base_url
                if payload.jev_base_url is not None
                else self.settings.jev_base_url
            ).strip()
            eff_key = (
                payload.jev_api_key
                if payload.jev_api_key is not None and payload.jev_api_key.strip()
                else self.settings.jev_api_key
            ).strip()
            if not _is_valid_http_url(eff_url):
                raise HTTPException(
                    status_code=422,
                    detail=(
                        "A valid http:// or https:// OpenJev Endpoint URL is required "
                        "when OpenJev mode is enabled."
                    ),
                )
            if not eff_key:
                raise HTTPException(
                    status_code=422,
                    detail=(
                        "An OpenJev API Key / Access Token is required "
                        "when OpenJev mode is enabled."
                    ),
                )

        updates = self.settings.apply_provider_update(
            provider=payload.provider,
            api_key=payload.api_key,
            model=payload.model,
            base_url=payload.base_url,
            disable_thinking=payload.llm_disable_thinking,
        )
        jev_updates = self.settings.apply_jev_update(
            jev_enabled=payload.jev_enabled,
            jev_mode=payload.jev_mode,
            jev_strategy=payload.jev_strategy,
            jev_base_url=payload.jev_base_url,
            jev_api_key=payload.jev_api_key,
        )
        updates.update(jev_updates)

        if jev_updates:
            openjev_client.reset_circuit()

        save_user_config(updates, path=self.config_path, merge=True)

        has_key, _ = self._active_key_status()
        jev_enabled, jev_mode, jev_has_key, _ = self._jev_status()
        return ConfigUpdateResponse(
            status="updated",
            provider=self.settings.llm_provider,
            model=self.settings.get_provider_model(),
            has_key=has_key,
            llm_disable_thinking=bool(self.settings.llm_disable_thinking),
            jev_enabled=jev_enabled,
            jev_mode=jev_mode,
            jev_strategy=(self.settings.jev_strategy or "selective").strip().lower(),
            jev_base_url=self.settings.jev_base_url,
            jev_has_key=jev_has_key,
        )

    def _resolve_jev_probe_target(self, payload: JevHealthCheckRequest) -> tuple[str, str]:
        """Resolves and anti-SSRF-validates an OpenJev health probe target."""
        is_cloud = self.settings.deployment_mode == "cloud"
        if is_cloud:
            raw_url = (payload.jev_base_url or "").strip()
            eff_key = (payload.jev_api_key or "").strip()
            if not raw_url:
                raise HTTPException(
                    status_code=422,
                    detail="An https:// OpenJev Endpoint URL is required in cloud mode.",
                )
            eff_url = validate_outbound_url(raw_url, deployment_mode="cloud", kind="jev")
            return eff_url, eff_key

        eff_url = (payload.jev_base_url or self.settings.jev_base_url or "").strip()
        eff_key = (
            payload.jev_api_key
            if payload.jev_api_key is not None and payload.jev_api_key.strip()
            else self.settings.jev_api_key
        ).strip()
        return eff_url, eff_key

    def check_jev_health(self, payload: JevHealthCheckRequest) -> JevHealthCheckResponse:
        """Probes an OpenJev endpoint's `/health` route with supplied or stored credentials."""
        eff_url, eff_key = self._resolve_jev_probe_target(payload)
        if not _is_valid_http_url(eff_url):
            return JevHealthCheckResponse(
                ok=False,
                status="invalid_url",
                error="Enter a valid http:// or https:// OpenJev URL.",
            )

        probe_client = OpenJevClient(base_url=eff_url, api_key=eff_key, timeout=6.0)
        try:
            data = probe_client.health()
            return JevHealthCheckResponse(
                ok=str(data.get("status", "")).lower() == "ok",
                status=str(data.get("status", "ok")),
                device=str(data.get("device", "")),
                rss_gib=(
                    float(data["rss_gib"])
                    if isinstance(data.get("rss_gib"), int | float)
                    else None
                ),
                duration_ms=float(data.get("duration_ms", 0.0)),
            )
        except Exception as exc:
            return JevHealthCheckResponse(
                ok=False,
                status="unreachable",
                error=redact_secrets(exc),
            )

    async def acheck_jev_health(self, payload: JevHealthCheckRequest) -> JevHealthCheckResponse:
        """Asynchronously probes an OpenJev `/health` endpoint without blocking the event loop."""
        eff_url, eff_key = self._resolve_jev_probe_target(payload)
        if not _is_valid_http_url(eff_url):
            return JevHealthCheckResponse(
                ok=False,
                status="invalid_url",
                error="Enter a valid http:// or https:// OpenJev URL.",
            )

        probe_client = OpenJevClient(base_url=eff_url, api_key=eff_key, timeout=6.0)
        try:
            data = await probe_client.ahealth()
            return JevHealthCheckResponse(
                ok=str(data.get("status", "")).lower() == "ok",
                status=str(data.get("status", "ok")),
                device=str(data.get("device", "")),
                rss_gib=(
                    float(data["rss_gib"])
                    if isinstance(data.get("rss_gib"), int | float)
                    else None
                ),
                duration_ms=float(data.get("duration_ms", 0.0)),
            )
        except Exception as exc:
            return JevHealthCheckResponse(
                ok=False,
                status="unreachable",
                error=redact_secrets(exc),
            )

    def _require_local_ssh_mode(self) -> None:
        if self.settings.deployment_mode == "cloud":
            raise HTTPException(
                status_code=403,
                detail="Managed SSH tunnels are available only in local / VPN deployment mode.",
            )

    def get_ssh_tunnel_status(self) -> SshTunnelStatusResponse:
        """Returns live managed SSH tunnel state and `~/.ssh/config` host aliases."""
        self._require_local_ssh_mode()
        return SshTunnelStatusResponse(**ssh_tunnel_manager.status())

    def connect_ssh_tunnel(self, payload: SshTunnelConnectRequest) -> SshTunnelStatusResponse:
        """Opens a managed local SSH port-forward to a remote LLM or OpenJev VM."""
        self._require_local_ssh_mode()
        cfg = SshTunnelConfig(
            host=payload.host,
            local_port=payload.local_port,
            remote_host=payload.remote_host,
            remote_port=payload.remote_port,
            user=payload.user,
            port=payload.port,
            identity_file=payload.identity_file,
        )
        return SshTunnelStatusResponse(**ssh_tunnel_manager.connect(cfg))

    def disconnect_ssh_tunnel(self) -> SshTunnelStatusResponse:
        """Closes the managed local SSH tunnel if active."""
        self._require_local_ssh_mode()
        return SshTunnelStatusResponse(**ssh_tunnel_manager.disconnect())
