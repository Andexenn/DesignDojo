"""Service managing LLM provider credentials and local persistence."""

from __future__ import annotations

from pathlib import Path

from designdojo.config import (
    PROVIDER_DEFAULTS,
    Settings,
    get_user_config_path,
    save_user_config,
)
from designdojo.schemas.config import (
    ConfigResponse,
    ConfigUpdateRequest,
    ConfigUpdateResponse,
    ProviderDefault,
)


def _mask_key(key: str) -> str:
    if len(key) > 12:
        return f"{key[:8]}...{key[-4:]}"
    return "configured" if key else ""


class ConfigService:
    """Encapsulates runtime provider credentials and ~/.designdojo/config.json I/O."""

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

    def get_config_status(self) -> ConfigResponse:
        """Returns the currently active provider, masked key status, and provider defaults."""
        has_key, masked = self._active_key_status()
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
        )

    def update_config(self, payload: ConfigUpdateRequest) -> ConfigUpdateResponse:
        """Updates in-memory settings for the target provider and persists to disk."""
        updates = self.settings.apply_provider_update(
            provider=payload.provider,
            api_key=payload.api_key,
            model=payload.model,
            base_url=payload.base_url,
        )
        save_user_config(updates, path=self.config_path, merge=True)

        has_key, _ = self._active_key_status()
        return ConfigUpdateResponse(
            status="updated",
            provider=self.settings.llm_provider,
            model=self.settings.get_provider_model(),
            has_key=has_key,
        )
