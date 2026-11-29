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
from designdojo.llm.openjev_client import OpenJevClient, openjev_client
from designdojo.schemas.config import (
    ConfigResponse,
    ConfigUpdateRequest,
    ConfigUpdateResponse,
    JevHealthCheckRequest,
    JevHealthCheckResponse,
    ProviderDefault,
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
        return bool(key), _mask_key(key)

    def _jev_status(self) -> tuple[bool, str, bool, str]:
        mode = self.settings.resolved_jev_mode
        enabled = mode in ("active", "shadow")
        jev_key = (self.settings.jev_api_key or "").strip()
        return enabled, mode, bool(jev_key), _mask_key(jev_key)

    def get_config_status(self) -> ConfigResponse:
        """Returns the currently active LLM provider, OpenJev status, and defaults."""
        has_key, masked = self._active_key_status()
        jev_enabled, jev_mode, jev_has_key, jev_masked_key = self._jev_status()
        defaults = {
            name: ProviderDefault(**vals)
            for name, vals in PROVIDER_DEFAULTS.items()
            if name != "mock"
        }

        return ConfigResponse(
            provider=self.settings.llm_provider,
            model=self.settings.get_provider_model(),
            base_url=self.settings.get_provider_base_url(),
            has_key=has_key,
            masked_key=masked,
            provider_defaults=defaults,
            jev_enabled=jev_enabled,
            jev_mode=jev_mode,
            jev_strategy=(self.settings.jev_strategy or "selective").strip().lower(),
            jev_base_url=self.settings.jev_base_url,
            jev_has_key=jev_has_key,
            jev_masked_key=jev_masked_key,
        )

    def update_config(self, payload: ConfigUpdateRequest) -> ConfigUpdateResponse:
        """Updates in-memory LLM & OpenJev settings and persists to disk.

        Enforces strict credentials when OpenJev is enabled: if `jev_enabled=True`
        (or `jev_mode` is `active`/`shadow`), a valid `http(s)://` endpoint URL and
        an API key/token (either newly supplied or already stored) are required.
        When `jev_enabled=False`, OpenJev is cleanly disabled (`off`) and decisions
        fall back to the configured LLM.
        """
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
            jev_enabled=jev_enabled,
            jev_mode=jev_mode,
            jev_strategy=(self.settings.jev_strategy or "selective").strip().lower(),
            jev_base_url=self.settings.jev_base_url,
            jev_has_key=jev_has_key,
        )

    def check_jev_health(self, payload: JevHealthCheckRequest) -> JevHealthCheckResponse:
        """Probes an OpenJev endpoint's `/health` route with supplied or stored credentials."""
        eff_url = (payload.jev_base_url or self.settings.jev_base_url or "").strip()
        eff_key = (
            payload.jev_api_key
            if payload.jev_api_key is not None and payload.jev_api_key.strip()
            else self.settings.jev_api_key
        ).strip()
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
                error=str(exc),
            )

    async def acheck_jev_health(self, payload: JevHealthCheckRequest) -> JevHealthCheckResponse:
        """Asynchronously probes an OpenJev `/health` endpoint without blocking the event loop."""
        eff_url = (payload.jev_base_url or self.settings.jev_base_url or "").strip()
        eff_key = (
            payload.jev_api_key
            if payload.jev_api_key is not None and payload.jev_api_key.strip()
            else self.settings.jev_api_key
        ).strip()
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
                error=str(exc),
            )
