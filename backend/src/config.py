from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic_settings import BaseSettings, SettingsConfigDict


def _load_user_config() -> dict[str, Any]:
    config_file = Path.home() / ".designdojo" / "config.json"
    if config_file.exists():
        try:
            with open(config_file, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "backend/.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    def __init__(self, **values: Any) -> None:
        user_cfg = _load_user_config()
        merged = {**user_cfg, **values}
        super().__init__(**merged)

    # API Keys & Providers
    # Options: "auto", "anthropic", "openai", "openrouter", "gemini", "ollama", "mock"
    llm_provider: str = "auto"
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-3-5-sonnet-20241022"

    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"

    gemini_api_key: str = ""
    gemini_model: str = "gemini-1.5-flash"

    ollama_host: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5-coder:7b"

    # Observability
    langchain_tracing_v2: bool = False
    langchain_api_key: str = ""
    langchain_project: str = "designdojo"

    # Server settings
    host: str = "0.0.0.0"
    port: int = 8000
    cors_origins: str = "http://localhost:3000"

    # State persistence
    checkpoint_db_path: str = "data/checkpoints/interviews.db"

    # Local Observability & Traces
    traces_db_path: str = "data/observability/traces.db"

    # Jev Decision Model (off by default)
    use_jev_moderator: bool = False
    jev_api_key: str = ""

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


settings = Settings()
