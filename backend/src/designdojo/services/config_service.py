"""Service managing LLM provider and OpenJev credentials and local persistence."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from fastapi import HTTPException

from designdojo.config import (
    CANONICAL_TASK_ROLES,
    PROVIDER_DEFAULTS,
    Settings,
    get_user_config_path,
    infer_colocated_jev_url,
    normalize_task_role,
    save_user_config,
)
from designdojo.core.sanitizer import redact_secrets
from designdojo.core.ssh_tunnel import SshTunnelConfig, ssh_tunnel_manager
from designdojo.core.url_guard import is_private_or_local_url, validate_outbound_url
from designdojo.llm.http_pool import get_async_http_client
from designdojo.llm.openjev_client import OpenJevClient, openjev_client
from designdojo.schemas.config import (
    CapabilitiesResponse,
    ConfigResponse,
    ConfigUpdateRequest,
    ConfigUpdateResponse,
    JevHealthCheckRequest,
    JevHealthCheckResponse,
    ProviderDefault,
    ProviderModelItem,
    ProviderModelsRequest,
    ProviderModelsResponse,
    SshTunnelConnectRequest,
    SshTunnelStatusResponse,
    TaskModelConfig,
)


def _mask_key(key: str) -> str:
    if len(key) > 12:
        return f"{key[:8]}...{key[-4:]}"
    return "configured" if key else ""


def _is_valid_http_url(raw_url: str) -> bool:
    parsed = urlparse(raw_url.strip())
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def _extract_model_status(raw_status: Any) -> str:
    if isinstance(raw_status, dict):
        return str(raw_status.get("value") or "")
    if isinstance(raw_status, str):
        return raw_status
    return ""


def _parse_openai_models_payload(data: Any) -> list[ProviderModelItem]:
    items = data.get("data") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return []
    out: list[ProviderModelItem] = []
    seen: set[str] = set()
    for raw in items:
        if not isinstance(raw, dict):
            continue
        mid = str(raw.get("id") or "").strip()
        if not mid or mid in seen:
            continue
        seen.add(mid)
        ctx = raw.get("context_length")
        out.append(
            ProviderModelItem(
                id=mid,
                owned_by=str(raw.get("owned_by") or ""),
                status=_extract_model_status(raw.get("status")),
                context_length=int(ctx) if isinstance(ctx, int | float) and ctx > 0 else None,
            )
        )
    return out


def _parse_ollama_tags_payload(data: Any) -> list[ProviderModelItem]:
    items = data.get("models") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return []
    out: list[ProviderModelItem] = []
    seen: set[str] = set()
    for raw in items:
        if not isinstance(raw, dict):
            continue
        mid = str(raw.get("name") or raw.get("model") or "").strip()
        if not mid or mid in seen:
            continue
        seen.add(mid)
        out.append(ProviderModelItem(id=mid, owned_by="ollama"))
    return out


def _parse_gemini_models_payload(data: Any) -> list[ProviderModelItem]:
    items = data.get("models") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return []
    out: list[ProviderModelItem] = []
    seen: set[str] = set()
    for raw in items:
        if not isinstance(raw, dict):
            continue
        methods = raw.get("supportedGenerationMethods")
        if isinstance(methods, list) and methods and "generateContent" not in methods:
            continue
        raw_name = str(raw.get("name") or "").strip()
        mid = raw_name.removeprefix("models/")
        if not mid or mid in seen:
            continue
        seen.add(mid)
        ctx = raw.get("inputTokenLimit")
        out.append(
            ProviderModelItem(
                id=mid,
                owned_by="google",
                context_length=int(ctx) if isinstance(ctx, int | float) and ctx > 0 else None,
            )
        )
    return out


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

    def _task_models_status(self, *, is_cloud: bool) -> dict[str, TaskModelConfig]:
        """Builds sanitized per-task override status (hiding private URLs/keys in cloud)."""
        out: dict[str, TaskModelConfig] = {}
        for role in CANONICAL_TASK_ROLES:
            prov = str(getattr(self.settings, f"{role}_provider", "") or "").strip()
            model = str(getattr(self.settings, f"{role}_model", "") or "").strip()
            url = str(getattr(self.settings, f"{role}_base_url", "") or "").strip()
            key = str(getattr(self.settings, f"{role}_api_key", "") or "").strip()
            if is_cloud:
                out[role] = TaskModelConfig(
                    provider=prov,
                    model=model,
                    base_url="",
                    has_key=bool(key),
                    masked_key="",
                )
            else:
                out[role] = TaskModelConfig(
                    provider=prov,
                    model=model,
                    base_url=url,
                    has_key=bool(key),
                    masked_key=_mask_key(key),
                )
        return out

    def get_capabilities(self) -> CapabilitiesResponse:
        """Advertises deployment mode, BYOK persistence rules, and free-tier quotas to the UI."""
        is_cloud = self.settings.deployment_mode == "cloud"
        has_key, _ = self._active_key_status()
        free_tier_available = bool(has_key or self.settings.resolve_provider() == "mock")
        return CapabilitiesResponse(
            mode=self.settings.deployment_mode,
            auth_enabled=self.settings.resolved_auth_enabled,
            config_persistence_allowed=not is_cloud,
            ollama_supported=not is_cloud,
            ssh_tunnel_supported=not is_cloud,
            free_tier_available=free_tier_available,
            openrouter_oauth=bool(self.settings.openrouter_oauth_enabled),
            free_tier_turns_per_hour=self.settings.free_tier_turns_per_hour,
            free_tier_sessions_per_hour=self.settings.free_tier_sessions_per_hour,
            free_tier_tokens_per_hour=self.settings.free_tier_tokens_per_hour,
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
            task_models=self._task_models_status(is_cloud=is_cloud),
            jev_enabled=jev_enabled,
            jev_mode=jev_mode,
            jev_strategy=(self.settings.jev_strategy or "selective").strip().lower(),
            jev_base_url="" if is_cloud else self.settings.resolved_jev_base_url,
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
        normalized_tasks: dict[str, dict[str, Any]] = {}
        if payload.task_models:
            for raw_role, task_cfg in payload.task_models.items():
                canonical = normalize_task_role(raw_role)
                if canonical == "default":
                    raise HTTPException(
                        status_code=422,
                        detail=f"Unknown task model role '{raw_role}'.",
                    )
                prov = (task_cfg.provider or "").strip().lower()
                if prov and prov not in PROVIDER_DEFAULTS:
                    raise HTTPException(
                        status_code=422,
                        detail=f"Unsupported provider '{prov}' for task '{canonical}'.",
                    )
                url = (task_cfg.base_url or "").strip()
                if url and not _is_valid_http_url(url):
                    raise HTTPException(
                        status_code=422,
                        detail=f"Invalid http(s):// Base URL for task '{canonical}'.",
                    )
                normalized_tasks[canonical] = task_cfg.model_dump(exclude_none=True)

        wants_jev_on = payload.jev_enabled is True or (
            payload.jev_enabled is None
            and (payload.jev_mode or "").strip().lower() in ("active", "shadow")
        )
        if wants_jev_on:
            explicit_jev_url = (
                payload.jev_base_url
                if payload.jev_base_url is not None
                else self.settings.jev_base_url
            ).strip()
            eff_url = explicit_jev_url or infer_colocated_jev_url(
                payload.base_url or "",
                *(
                    [cfg.get("base_url", "") for cfg in normalized_tasks.values()]
                    if normalized_tasks
                    else []
                ),
                self.settings.resolved_jev_base_url,
            )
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
        if normalized_tasks:
            updates.update(self.settings.apply_task_overrides(normalized_tasks))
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
            task_models=self._task_models_status(is_cloud=False),
            jev_enabled=jev_enabled,
            jev_mode=jev_mode,
            jev_strategy=(self.settings.jev_strategy or "selective").strip().lower(),
            jev_base_url=self.settings.resolved_jev_base_url,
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

        eff_url = (payload.jev_base_url or self.settings.resolved_jev_base_url or "").strip()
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

    async def alist_provider_models(
        self, payload: ProviderModelsRequest
    ) -> ProviderModelsResponse:
        """Queries the active or supplied LLM endpoint for available model IDs."""
        is_cloud = self.settings.deployment_mode == "cloud"
        raw_prov = (
            payload.provider
            if payload.provider is not None and payload.provider.strip()
            else (
                "openrouter"
                if is_cloud
                else self.settings.resolve_provider()
            )
        )
        eff_provider = raw_prov.strip().lower()

        if eff_provider == "mock":
            return ProviderModelsResponse(
                ok=True,
                provider="mock",
                models=[ProviderModelItem(id="mock-analyst", owned_by="mock")],
                source="mock",
            )

        default_url = PROVIDER_DEFAULTS.get(eff_provider, {}).get("base_url", "")
        if payload.base_url is not None and payload.base_url.strip():
            raw_url = payload.base_url.strip()
        elif not is_cloud:
            raw_url = (
                self.settings.get_provider_base_url(eff_provider, for_openai_compat=False)
                or default_url
            ).strip()
        else:
            raw_url = default_url.strip()

        eff_key = (
            payload.api_key.strip()
            if payload.api_key is not None and payload.api_key.strip()
            else ("" if is_cloud else self.settings.get_provider_api_key(eff_provider))
        ).strip()

        try:
            eff_url = validate_outbound_url(
                raw_url,
                deployment_mode=self.settings.deployment_mode,
                kind="llm",
                provider=eff_provider,
            )
        except HTTPException as exc:
            return ProviderModelsResponse(
                ok=False,
                provider=eff_provider,
                base_url=raw_url,
                source="validation",
                error=str(exc.detail),
            )

        client = get_async_http_client()
        try:
            if eff_provider == "ollama":
                clean = eff_url.rstrip("/")
                root = clean[:-3] if clean.endswith("/v1") else clean
                resp = await client.get(f"{root}/api/tags", timeout=6.0)
                if resp.status_code == 200:
                    models = _parse_ollama_tags_payload(resp.json())
                    return ProviderModelsResponse(
                        ok=True,
                        provider=eff_provider,
                        base_url=eff_url,
                        models=models,
                        source="ollama-tags",
                    )
                resp_v1 = await client.get(f"{root}/v1/models", timeout=6.0)
                resp_v1.raise_for_status()
                return ProviderModelsResponse(
                    ok=True,
                    provider=eff_provider,
                    base_url=eff_url,
                    models=_parse_openai_models_payload(resp_v1.json()),
                    source="openai-models",
                )

            if eff_provider == "gemini":
                if not eff_key:
                    return ProviderModelsResponse(
                        ok=False,
                        provider=eff_provider,
                        base_url=eff_url,
                        source="gemini-models",
                        error="Enter a Gemini API key to list models.",
                    )
                resp = await client.get(
                    f"{eff_url.rstrip('/')}/models",
                    params={"key": eff_key},
                    timeout=6.0,
                )
                resp.raise_for_status()
                return ProviderModelsResponse(
                    ok=True,
                    provider=eff_provider,
                    base_url=eff_url,
                    models=_parse_gemini_models_payload(resp.json()),
                    source="gemini-models",
                )

            if eff_provider == "anthropic":
                if not eff_key:
                    return ProviderModelsResponse(
                        ok=False,
                        provider=eff_provider,
                        base_url=eff_url,
                        source="anthropic-models",
                        error="Enter an Anthropic API key to list models.",
                    )
                resp = await client.get(
                    f"{eff_url.rstrip('/')}/models",
                    headers={
                        "x-api-key": eff_key,
                        "anthropic-version": "2023-06-01",
                    },
                    timeout=6.0,
                )
                resp.raise_for_status()
                return ProviderModelsResponse(
                    ok=True,
                    provider=eff_provider,
                    base_url=eff_url,
                    models=_parse_openai_models_payload(resp.json()),
                    source="anthropic-models",
                )

            # OpenAI, OpenRouter, Groq, or self-hosted OpenAI-compatible (llama.cpp / vLLM)
            is_local = not is_cloud and is_private_or_local_url(
                eff_url, trusted_hosts=self.settings.trusted_private_hosts_set
            )
            if not eff_key and not is_local and eff_provider != "openrouter":
                return ProviderModelsResponse(
                    ok=False,
                    provider=eff_provider,
                    base_url=eff_url,
                    source="openai-models",
                    error=f"Enter an API key to list models from {eff_provider}.",
                )

            headers: dict[str, str] = {}
            if eff_key:
                headers["Authorization"] = f"Bearer {eff_key}"
            elif is_local:
                headers["Authorization"] = "Bearer local"

            endpoint = f"{eff_url.rstrip('/')}/models"
            resp = await client.get(endpoint, headers=headers, timeout=6.0)
            if resp.status_code == 404 and not eff_url.rstrip("/").endswith("/v1"):
                resp = await client.get(
                    f"{eff_url.rstrip('/')}/v1/models", headers=headers, timeout=6.0
                )
            resp.raise_for_status()
            return ProviderModelsResponse(
                ok=True,
                provider=eff_provider,
                base_url=eff_url,
                models=_parse_openai_models_payload(resp.json()),
                source="openai-models",
            )
        except Exception as exc:
            return ProviderModelsResponse(
                ok=False,
                provider=eff_provider,
                base_url=eff_url,
                source="error",
                error=redact_secrets(exc),
            )
