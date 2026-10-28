"""Service managing LLM provider credentials and local persistence."""

from __future__ import annotations

import json
from pathlib import Path

from app.config import Settings
from app.schemas.config import ConfigResponse, ConfigUpdateRequest, ConfigUpdateResponse


class ConfigService:
    """Encapsulates runtime provider credentials and ~/.designdojo/config.json I/O."""

    def __init__(self, settings: Settings, config_path: Path | None = None) -> None:
        self.settings = settings
        self.config_dir = Path.home() / ".designdojo"
        self.config_path = config_path or (self.config_dir / "config.json")

    def get_config_status(self) -> ConfigResponse:
        """Returns the currently active provider and masked API key status."""
        key = (
            self.settings.openai_api_key
            or self.settings.anthropic_api_key
            or self.settings.gemini_api_key
        )
        has_key = bool(key)
        masked = (
            f"{key[:8]}...{key[-4:]}"
            if len(key) > 12
            else ("configured" if key else "")
        )

        return ConfigResponse(
            provider=self.settings.llm_provider,
            model=self.settings.openai_model,
            base_url=self.settings.openai_base_url,
            has_key=has_key,
            masked_key=masked,
        )

    def update_config(self, payload: ConfigUpdateRequest) -> ConfigUpdateResponse:
        """Updates in-memory settings and persists configuration to disk."""
        self.config_dir.mkdir(parents=True, exist_ok=True)

        current: dict[str, str] = {}
        if self.config_path.exists():
            try:
                with open(self.config_path, encoding="utf-8") as f:
                    current = json.load(f)
            except Exception:
                current = {}

        if payload.provider:
            prov = payload.provider.lower()
            self.settings.llm_provider = prov
            current["llm_provider"] = prov

        if payload.api_key is not None:
            if payload.provider == "anthropic":
                self.settings.anthropic_api_key = payload.api_key
                current["anthropic_api_key"] = payload.api_key
            elif payload.provider == "gemini":
                self.settings.gemini_api_key = payload.api_key
                current["gemini_api_key"] = payload.api_key
            else:
                self.settings.openai_api_key = payload.api_key
                current["openai_api_key"] = payload.api_key

        if payload.model:
            self.settings.openai_model = payload.model
            current["openai_model"] = payload.model

        if payload.base_url:
            self.settings.openai_base_url = payload.base_url
            current["openai_base_url"] = payload.base_url

        with open(self.config_path, "w", encoding="utf-8") as f:
            json.dump(current, f, indent=2)

        has_key = bool(
            self.settings.openai_api_key
            or self.settings.anthropic_api_key
            or self.settings.gemini_api_key
        )

        return ConfigUpdateResponse(
            status="updated",
            provider=self.settings.llm_provider,
            model=self.settings.openai_model,
            has_key=has_key,
        )
