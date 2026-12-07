"""Centralized application configuration for DesignDojo.

Precedence order (highest -> lowest):
1. Explicit keyword arguments passed to `Settings(...)`
2. Process environment variables (e.g. `LLM_PROVIDER=mock`, `PORT=8080`)
3. The single app `.env` file: `DESIGNDOJO_ENV_FILE` if set, else `<repo>/.env`
4. Persisted user config file (`~/.designdojo/config.json`)
5. Built-in class defaults
"""

from __future__ import annotations

import json
import logging
import os
import secrets
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlparse

from pydantic import AliasChoices, Field
from pydantic.fields import FieldInfo
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict

from designdojo.constants.providers import PROVIDER_DEFAULTS

logger = logging.getLogger("designdojo.config")
_DEV_AUTH_SECRET = ""

LLMTaskRole = Literal["default", "analyzer", "interviewer", "renderer", "vision"]
CANONICAL_TASK_ROLES: tuple[str, ...] = ("analyzer", "interviewer", "vision")
_SAAS_LLM_HOSTS: frozenset[str] = frozenset(
    {
        "openrouter.ai",
        "api.openai.com",
        "api.anthropic.com",
        "generativelanguage.googleapis.com",
        "api.groq.com",
    }
)


def normalize_task_role(task: str | None) -> str:
    """Normalizes internal/alias task names (`renderer` -> `interviewer`, else lowercase)."""
    raw = (task or "default").strip().lower()
    if raw == "renderer":
        return "interviewer"
    if raw in CANONICAL_TASK_ROLES:
        return raw
    return "default"


def _origin_key(url: str) -> str:
    parsed = urlparse((url or "").strip())
    return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}" if parsed.netloc else ""


def infer_colocated_jev_url(*candidate_urls: str) -> str:
    """Derives `scheme://host:8081` from the first non-SaaS LLM URL, or `http://127.0.0.1:8081`."""
    for raw_url in candidate_urls:
        parsed = urlparse((raw_url or "").strip())
        host = (parsed.hostname or "").strip()
        if (
            parsed.scheme in ("http", "https")
            and host
            and host.lower() not in _SAAS_LLM_HOSTS
        ):
            formatted_host = f"[{host}]" if ":" in host else host
            return f"{parsed.scheme}://{formatted_host}:8081"
    return "http://127.0.0.1:8081"

USER_CONFIG_DIR = Path.home() / ".designdojo"
USER_CONFIG_PATH = USER_CONFIG_DIR / "config.json"
REPO_ROOT = Path(__file__).resolve().parents[3]


def get_user_config_path(override: Path | None = None) -> Path:
    """Returns the user config JSON path (`~/.designdojo/config.json` by default)."""
    return override if override is not None else USER_CONFIG_PATH


def load_user_config(path: Path | None = None) -> dict[str, Any]:
    """Loads persisted user preferences from JSON; returns empty dict if absent or invalid."""
    config_file = get_user_config_path(path)
    if not config_file.exists():
        return {}
    try:
        with open(config_file, encoding="utf-8") as f:
            loaded = json.load(f)
        return loaded if isinstance(loaded, dict) else {}
    except Exception:
        return {}


def save_user_config(
    data: dict[str, Any],
    path: Path | None = None,
    *,
    merge: bool = False,
) -> Path:
    """Persists user preferences to JSON, optionally merging with existing keys."""
    config_file = get_user_config_path(path)
    config_file.parent.mkdir(parents=True, exist_ok=True)
    payload = {**load_user_config(config_file), **data} if merge else dict(data)
    with open(config_file, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    try:
        config_file.chmod(0o600)
    except Exception:
        pass
    return config_file


def _resolve_env_files() -> tuple[Path, ...]:
    """Resolves the single app `.env` file for this process.

    An explicit `DESIGNDOJO_ENV_FILE` wins (deployments, tests). Otherwise a source
    checkout uses `<repo>/.env`. A packaged install resolves to nothing on purpose:
    it relies on `~/.designdojo/config.json` and process env, so a `.env` sitting in
    whatever directory the user launched from can never reconfigure the app.
    """
    override = os.environ.get("DESIGNDOJO_ENV_FILE", "").strip()
    if override:
        return (Path(override).expanduser(),)

    if (REPO_ROOT / "pyproject.toml").exists():
        return (REPO_ROOT / ".env",)

    return ()


class UserConfigJsonSource(PydanticBaseSettingsSource):
    """Settings source reading `~/.designdojo/config.json` below env vars and `.env`."""

    def __init__(
        self,
        settings_cls: type[BaseSettings],
        config_path: Path | None = None,
    ) -> None:
        super().__init__(settings_cls)
        self._config_path = config_path

    def get_field_value(self, field: FieldInfo, field_name: str) -> tuple[Any, str, bool]:
        data = load_user_config(self._config_path)
        lowered = {str(k).lower(): v for k, v in data.items()}
        return lowered.get(field_name), field_name, False

    def __call__(self) -> dict[str, Any]:
        data = load_user_config(self._config_path)
        valid_fields = set(self.settings_cls.model_fields.keys())
        result: dict[str, Any] = {}
        for raw_key, value in data.items():
            key = str(raw_key).lower()
            if key in valid_fields and value is not None:
                result[key] = value
        return result


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_resolve_env_files(),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        return (
            init_settings,
            env_settings,
            dotenv_settings,
            UserConfigJsonSource(settings_cls),
            file_secret_settings,
        )

    # ------------------------------------------------------------------
    # Deployment Mode, Multi-User BYOK & Free Tier Rate Limits
    # ------------------------------------------------------------------
    deployment_mode: Literal["local", "cloud"] = "local"
    openrouter_oauth_enabled: bool = True
    free_tier_turns_per_hour: int = 20
    free_tier_sessions_per_hour: int = 5
    free_tier_tokens_per_hour: int = 200_000
    trusted_private_hosts: str = ""

    # Accounts are cloud-only. The packaged local app has no login; AUTH_ENABLED
    # overrides the deployment-mode default so local development can test auth.
    auth_enabled: bool | None = None
    auth_jwt_secret: str = ""
    auth_access_token_minutes: int = 15
    auth_refresh_token_days: int = 30
    auth_password_min_length: int = 8
    auth_rate_limit_per_hour: int = 30
    # Leaky-bucket / GCRA pacing (steady-rate shaping; B=1 -> strict zero-burst, T<=0 disables).
    auth_rate_limit_burst: int = 3
    auth_rate_limit_interval_seconds: float = 15.0

    free_tier_turn_pacer_burst: int = 3
    free_tier_turn_pacer_interval_seconds: float = 15.0

    # Optional Layer-2 app-wide global LLM pacer across all Free Tier users (0.0 disables).
    global_llm_pacer_burst: int = 10
    global_llm_pacer_interval_seconds: float = 0.0
    # Guests get an opaque session identity without signing up; its token lifetime
    # also bounds how long an unclaimed guest session stays reachable from a browser.
    auth_guest_token_days: int = 30
    auth_share_token_days: int = 30

    # Optional managed SSH tunnel for local/VPN mode (connects to LLM/OpenJev on a remote VM)
    ssh_tunnel_enabled: bool = False
    ssh_tunnel_host: str = ""
    ssh_tunnel_user: str = ""
    ssh_tunnel_port: int | None = None
    ssh_tunnel_identity_file: str = ""
    ssh_tunnel_local_port: int = 8080
    ssh_tunnel_remote_host: str = "127.0.0.1"
    ssh_tunnel_remote_port: int = 8080

    # ------------------------------------------------------------------
    # LLM API Keys, Providers & Model Defaults
    # ------------------------------------------------------------------
    # Options: "auto", "openrouter", "openai", "anthropic", "gemini", "groq", "ollama", "mock"
    llm_provider: str = "auto"

    anthropic_api_key: str = ""
    anthropic_model: str = PROVIDER_DEFAULTS["anthropic"]["model"]
    anthropic_base_url: str = PROVIDER_DEFAULTS["anthropic"]["base_url"]

    openai_api_key: str = ""
    openai_base_url: str = PROVIDER_DEFAULTS["openai"]["base_url"]
    openai_model: str = PROVIDER_DEFAULTS["openai"]["model"]

    # Optional overrides for OpenAI-compatible gateways (fall back to openai_model / defaults)
    openrouter_api_key: str = ""
    openrouter_base_url: str = PROVIDER_DEFAULTS["openrouter"]["base_url"]
    openrouter_model: str = ""

    groq_api_key: str = ""
    groq_base_url: str = PROVIDER_DEFAULTS["groq"]["base_url"]
    groq_model: str = ""

    gemini_api_key: str = ""
    gemini_model: str = PROVIDER_DEFAULTS["gemini"]["model"]
    gemini_base_url: str = PROVIDER_DEFAULTS["gemini"]["base_url"]

    ollama_host: str = PROVIDER_DEFAULTS["ollama"]["base_url"]
    ollama_model: str = PROVIDER_DEFAULTS["ollama"]["model"]

    # Optional per-task overrides (blank inherits primary provider/model/base_url/key)
    analyzer_provider: str = ""
    analyzer_model: str = ""
    analyzer_base_url: str = ""
    analyzer_api_key: str = ""

    interviewer_provider: str = Field(
        default="",
        validation_alias=AliasChoices("interviewer_provider", "renderer_provider"),
    )
    interviewer_model: str = Field(
        default="",
        validation_alias=AliasChoices("interviewer_model", "renderer_model"),
    )
    interviewer_base_url: str = Field(
        default="",
        validation_alias=AliasChoices("interviewer_base_url", "renderer_base_url"),
    )
    interviewer_api_key: str = Field(
        default="",
        validation_alias=AliasChoices("interviewer_api_key", "renderer_api_key"),
    )

    vision_provider: str = ""
    vision_model: str = ""
    vision_base_url: str = ""
    vision_api_key: str = ""

    # ------------------------------------------------------------------
    # LLM Runtime & Per-Agent Generation Tuning
    # ------------------------------------------------------------------
    llm_timeout_seconds: float = 30.0
    llm_default_temperature: float = 0.4
    llm_default_max_tokens: int = 500
    llm_enable_prompt_caching: bool = True
    llm_disable_thinking: bool = True
    # SSE token pacing: a small delay between token frames lets the browser paint
    # progressively instead of receiving one burst. 0 disables pacing (tests/CI).
    stream_chunk_delay_ms: float = 18.0

    moderator_model: str = "claude-3-5-haiku-20241022"
    moderator_temperature: float = 0.0

    analyst_temperature: float = 0.3
    analyst_max_tokens: int = 300

    hiring_grader_temperature: float = 0.0
    hiring_grader_max_tokens: int = 150

    memory_compactor_temperature: float = 0.0
    memory_compactor_max_tokens: int = 260

    extractor_llm_enabled: bool = True
    extractor_temperature: float = 0.0
    extractor_max_tokens: int = 220
    input_translation_enabled: bool = True
    # Answer contentless greetings/acks ("hi", "ok", "thanks") in pure code instead of
    # paying a full Slot-3 LLM round trip. Measured at ~10 s on the deployed instance and
    # up to ~28 s on the self-hosted CPU model, where latency is mostly output decode.
    analyzer_trivial_fast_path: bool = True

    # ------------------------------------------------------------------
    # Observability & Decision Layer (Optional)
    # ------------------------------------------------------------------
    langchain_tracing_v2: bool = False
    langchain_api_key: str = ""
    langchain_project: str = "designdojo"

    use_jev_moderator: bool = False
    jev_mode: str = "off"  # "off" | "shadow" | "active"
    jev_strategy: str = "selective"  # "selective" | "always"
    jev_base_url: str = ""  # Empty auto-routes to :8081 on the configured LLM host
    jev_api_key: str = ""
    jev_timeout_seconds: float = 45.0
    jev_early_exit_threshold: float = 0.75
    jev_advance_threshold: float = 0.80
    jev_domain_threshold: float = 0.70
    jev_injection_threshold: float = 0.85
    jev_stall_threshold: float = 0.70

    @property
    def resolved_jev_mode(self) -> str:
        """Returns normalized OpenJev mode ('off' | 'shadow' | 'active')."""
        raw = (self.jev_mode or "off").strip().lower()
        if raw in ("shadow", "active"):
            return raw
        if self.use_jev_moderator:
            return "active"
        return "off"

    @property
    def resolved_jev_base_url(self) -> str:
        """Resolves OpenJev URL: explicit JEV_BASE_URL, else `:8081` on the LLM host."""
        explicit = (self.jev_base_url or "").strip().rstrip("/")
        if explicit:
            return explicit

        return infer_colocated_jev_url(
            self.get_provider_base_url(),
            self.analyzer_base_url,
            self.interviewer_base_url,
        )

    # ------------------------------------------------------------------
    # Server & Networking
    # ------------------------------------------------------------------
    host: str = Field(
        default="0.0.0.0",
        validation_alias=AliasChoices("host", "backend_host"),
    )
    web_host: str = "127.0.0.1"
    port: int = Field(
        default=8000,
        validation_alias=AliasChoices("port", "backend_port"),
    )
    cors_origins: str = "http://localhost:3000"

    # ------------------------------------------------------------------
    # Data Paths, State Persistence & Storage Retention
    # ------------------------------------------------------------------
    database_url: str = ""
    problems_dir: str = ""
    prompts_dir: str = ""
    demo_states_path: str = ""
    checkpoint_db_path: str = "data/checkpoints/interviews.db"
    checkpoint_keep_last_n: int = 5

    traces_db_path: str = "data/observability/traces.db"
    traces_fallback_db_path: str = ""
    traces_keep_last_n: int = 200

    # Diagram attachments. "local" writes under `object_storage_local_dir`;
    # "oci_s3" targets an S3-compatible bucket (OCI Always Free Object Storage).
    object_storage_provider: Literal["local", "oci_s3"] = "local"
    object_storage_endpoint: str = ""
    object_storage_region: str = ""
    object_storage_bucket: str = ""
    object_storage_access_key_id: str = ""
    object_storage_secret_access_key: str = ""
    object_storage_local_dir: str = "data/uploads"
    object_storage_max_bytes: int = 4_194_304
    object_storage_url_ttl_seconds: int = 300

    # ------------------------------------------------------------------
    # Output Guard (Contract C1/C2/C9 Fence Around LLM Renderer)
    # ------------------------------------------------------------------
    output_guard_enabled: bool = True
    output_guard_specialist_max_words: int = 120
    output_guard_moderator_max_words: int = 60
    output_guard_max_retries: int = 1

    # ------------------------------------------------------------------
    # Input Bounds, Stall Escalation & Clarification Batching
    # ------------------------------------------------------------------
    max_user_message_chars: int = 4000
    max_whiteboard_chars: int = 8000
    stall_escalation_threshold: int = 3
    max_bank_topics_per_turn: int = 3
    max_session_turns: int = 30
    max_session_tokens: int = 100_000

    # ------------------------------------------------------------------
    # Memory Compaction & Refetchable Tool-Output Clearing
    # ------------------------------------------------------------------
    memory_keep_recent_messages: int = 6
    memory_compact_threshold: int = 10
    memory_keep_recent_tools: int = 4
    memory_tool_clear_min_turn_age: int = 2
    memory_max_summary_chars: int = 1600

    # ------------------------------------------------------------------
    # Derived Properties & Provider Resolution Helpers
    # ------------------------------------------------------------------
    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def resolved_auth_enabled(self) -> bool:
        """Cloud defaults to auth on; the local package defaults off; AUTH_ENABLED overrides."""
        if self.auth_enabled is not None:
            return bool(self.auth_enabled)
        return self.deployment_mode == "cloud"

    @property
    def resolved_auth_jwt_secret(self) -> str:
        """Returns the HS256 signing secret, fail-closed in cloud when it is missing."""
        configured = (self.auth_jwt_secret or "").strip()
        if configured:
            return configured
        if self.deployment_mode == "local":
            global _DEV_AUTH_SECRET
            if not _DEV_AUTH_SECRET:
                _DEV_AUTH_SECRET = secrets.token_urlsafe(48)
                logger.warning(
                    "AUTH_JWT_SECRET is unset; generated an ephemeral local dev secret."
                )
            return _DEV_AUTH_SECRET
        raise RuntimeError(
            "AUTH_JWT_SECRET is required in cloud mode: it signs access tokens and "
            "guest session tokens. Store it in OCI Vault as designdojo-auth-jwt-secret."
        )

    @property
    def session_ownership_enforced(self) -> bool:
        """True whenever callers have identities, so sessions must be owned.

        Cloud is always multi-tenant (guests included). Local is single-user and stays
        ownerless unless auth is explicitly enabled for development. The packaged app
        leaves AUTH_ENABLED unset, so it keeps working without a login.
        """
        return self.deployment_mode == "cloud" or self.resolved_auth_enabled

    @property
    def trusted_private_hosts_set(self) -> frozenset[str]:
        return frozenset(
            h.strip().lower() for h in self.trusted_private_hosts.split(",") if h.strip()
        )

    @property
    def resolved_traces_fallback_path(self) -> Path:
        if self.traces_fallback_db_path:
            return Path(self.traces_fallback_db_path).resolve()
        return (USER_CONFIG_DIR / "traces.db").resolve()

    @property
    def resolved_database_backend(self) -> Literal["sqlite", "mysql"]:
        """Uses MySQL only in cloud mode when a `mysql` DATABASE_URL is set; else SQLite."""
        url = (self.database_url or "").strip().lower()
        if self.deployment_mode == "cloud" and url.startswith(("mysql://", "mysql+pymysql://")):
            return "mysql"
        return "sqlite"

    def resolve_provider(self, provider: str | None = None) -> str:
        """Resolves the effective LLM provider (handling `'auto'` credential detection)."""
        raw = (provider or self.llm_provider or "auto").lower()
        if raw != "auto":
            return raw if raw in PROVIDER_DEFAULTS else "mock"

        if self.openai_base_url and "openrouter.ai" in self.openai_base_url:
            return "openrouter"
        if self.openrouter_api_key:
            return "openrouter"
        if self.openai_api_key and self.openai_api_key.startswith("sk-or-v1-"):
            return "openrouter"
        if self.openai_api_key:
            return "openai"
        if self.groq_api_key:
            return "groq"
        if self.anthropic_api_key:
            return "anthropic"
        if self.gemini_api_key:
            return "gemini"
        return "mock"

    def get_provider_api_key(self, provider: str | None = None) -> str:
        """Returns the configured API key for the given or active provider."""
        resolved = self.resolve_provider(provider)
        if resolved == "anthropic":
            return self.anthropic_api_key
        if resolved == "gemini":
            return self.gemini_api_key
        if resolved == "ollama":
            return "ollama"
        if resolved == "openrouter":
            return self.openrouter_api_key or self.openai_api_key
        if resolved == "groq":
            return self.groq_api_key or self.openai_api_key
        if resolved == "openai":
            return self.openai_api_key
        return ""

    def get_provider_model(self, provider: str | None = None) -> str:
        """Returns the configured model identifier for the given or active provider."""
        resolved = self.resolve_provider(provider)
        if resolved == "anthropic":
            return self.anthropic_model or PROVIDER_DEFAULTS["anthropic"]["model"]
        if resolved == "gemini":
            return self.gemini_model or PROVIDER_DEFAULTS["gemini"]["model"]
        if resolved == "ollama":
            return self.ollama_model or PROVIDER_DEFAULTS["ollama"]["model"]
        if resolved == "openrouter":
            if self.openrouter_model:
                return self.openrouter_model
            if self.openai_model and self.openai_model != PROVIDER_DEFAULTS["openai"]["model"]:
                return self.openai_model
            return PROVIDER_DEFAULTS["openrouter"]["model"]
        if resolved == "groq":
            if self.groq_model:
                return self.groq_model
            if self.openai_model and self.openai_model != PROVIDER_DEFAULTS["openai"]["model"]:
                return self.openai_model
            return PROVIDER_DEFAULTS["groq"]["model"]
        if resolved == "openai":
            return self.openai_model or PROVIDER_DEFAULTS["openai"]["model"]
        return PROVIDER_DEFAULTS["mock"]["model"]

    def get_provider_base_url(
        self,
        provider: str | None = None,
        *,
        for_openai_compat: bool = False,
    ) -> str:
        """Returns the configured base URL for the given or active provider."""
        resolved = self.resolve_provider(provider)
        if resolved == "anthropic":
            return self.anthropic_base_url or PROVIDER_DEFAULTS["anthropic"]["base_url"]
        if resolved == "gemini":
            return self.gemini_base_url or PROVIDER_DEFAULTS["gemini"]["base_url"]
        if resolved == "openrouter":
            if self.openai_base_url and "openrouter.ai" in self.openai_base_url:
                return self.openai_base_url
            return self.openrouter_base_url or PROVIDER_DEFAULTS["openrouter"]["base_url"]
        if resolved == "groq":
            if self.openai_base_url and "groq.com" in self.openai_base_url:
                return self.openai_base_url
            return self.groq_base_url or PROVIDER_DEFAULTS["groq"]["base_url"]
        if resolved == "ollama":
            raw = (self.ollama_host or PROVIDER_DEFAULTS["ollama"]["base_url"]).rstrip("/")
            if for_openai_compat and not raw.endswith("/v1"):
                return f"{raw}/v1"
            return raw
        if resolved == "openai":
            return self.openai_base_url or PROVIDER_DEFAULTS["openai"]["base_url"]
        return ""

    def resolve_task_target(
        self,
        task: LLMTaskRole = "default",
        provider: str | None = None,
    ) -> tuple[str, str, str, str]:
        """Resolves `(provider, model, base_url, api_key)` for a task role with primary fallback."""
        canonical = normalize_task_role(task)
        if canonical == "default":
            eff_prov = self.resolve_provider(provider)
            if eff_prov == "mock":
                return "mock", self.get_provider_model("mock"), "", ""
            return (
                eff_prov,
                self.get_provider_model(eff_prov),
                self.get_provider_base_url(eff_prov, for_openai_compat=True),
                self.get_provider_api_key(eff_prov),
            )

        task_prov = str(getattr(self, f"{canonical}_provider", "") or "").strip()
        task_model = str(getattr(self, f"{canonical}_model", "") or "").strip()
        task_url = str(getattr(self, f"{canonical}_base_url", "") or "").strip()
        task_key = str(getattr(self, f"{canonical}_api_key", "") or "").strip()

        eff_prov = self.resolve_provider(provider or task_prov or None)
        if eff_prov == "mock":
            return "mock", self.get_provider_model("mock"), "", ""

        primary_prov = self.resolve_provider()
        primary_url = self.get_provider_base_url(eff_prov, for_openai_compat=True)
        eff_url = task_url or primary_url
        eff_model = task_model or self.get_provider_model(eff_prov)

        # Never leak primary provider keys to a different custom task endpoint (C-03 isolation)
        url_origin_differs = bool(task_url) and _origin_key(task_url) != _origin_key(primary_url)
        prov_differs = bool(task_prov) and eff_prov != primary_prov
        if task_key:
            eff_key = task_key
        elif url_origin_differs:
            eff_key = ""
        elif prov_differs:
            # Never share openai_api_key across unrelated OpenAI-compatible gateways
            eff_key = (
                self.get_provider_api_key(eff_prov)
                if eff_prov in ("anthropic", "gemini", "ollama")
                else ""
            )
        else:
            eff_key = self.get_provider_api_key(eff_prov)

        return eff_prov, eff_model, eff_url, eff_key

    def apply_task_overrides(self, overrides: dict[str, dict[str, Any]]) -> dict[str, Any]:
        """Updates optional per-task overrides and returns the persisted config delta."""
        updates: dict[str, Any] = {}
        for raw_role, data in overrides.items():
            canonical = normalize_task_role(raw_role)
            if canonical == "default" or not isinstance(data, dict):
                continue
            for field in ("provider", "model", "base_url", "api_key"):
                if field not in data or data[field] is None:
                    continue
                val = str(data[field]).strip()
                # Preserve existing secret if user leaves API key blank unless clearing explicitly
                if field == "api_key" and not val and not data.get("clear_api_key"):
                    continue
                attr = f"{canonical}_{field}"
                if field == "provider":
                    val = val.lower()
                setattr(self, attr, val)
                updates[attr] = val
        return updates

    def apply_provider_update(
        self,
        *,
        provider: str | None = None,
        api_key: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
        disable_thinking: bool | None = None,
    ) -> dict[str, Any]:
        """Updates provider fields in-memory and returns the persisted key/value delta."""
        updates: dict[str, Any] = {}
        if disable_thinking is not None:
            self.llm_disable_thinking = bool(disable_thinking)
            updates["llm_disable_thinking"] = self.llm_disable_thinking
        if provider:
            prov = provider.lower()
            self.llm_provider = prov
            updates["llm_provider"] = prov
        target = self.resolve_provider(provider)

        if api_key is not None:
            if target == "anthropic":
                self.anthropic_api_key = api_key
                updates["anthropic_api_key"] = api_key
            elif target == "gemini":
                self.gemini_api_key = api_key
                updates["gemini_api_key"] = api_key
            elif target == "openrouter":
                self.openrouter_api_key = api_key
                updates["openrouter_api_key"] = api_key
            elif target == "groq":
                self.groq_api_key = api_key
                updates["groq_api_key"] = api_key
            elif target != "ollama":
                self.openai_api_key = api_key
                updates["openai_api_key"] = api_key

        if model:
            if target == "anthropic":
                self.anthropic_model = model
                updates["anthropic_model"] = model
            elif target == "gemini":
                self.gemini_model = model
                updates["gemini_model"] = model
            elif target == "ollama":
                self.ollama_model = model
                updates["ollama_model"] = model
            elif target == "openrouter":
                self.openrouter_model = model
                updates["openrouter_model"] = model
            elif target == "groq":
                self.groq_model = model
                updates["groq_model"] = model
            else:
                self.openai_model = model
                updates["openai_model"] = model

        if base_url:
            if target == "anthropic":
                self.anthropic_base_url = base_url
                updates["anthropic_base_url"] = base_url
            elif target == "gemini":
                self.gemini_base_url = base_url
                updates["gemini_base_url"] = base_url
            elif target == "ollama":
                self.ollama_host = base_url
                updates["ollama_host"] = base_url
            elif target == "openrouter":
                self.openrouter_base_url = base_url
                updates["openrouter_base_url"] = base_url
            elif target == "groq":
                self.groq_base_url = base_url
                updates["groq_base_url"] = base_url
            else:
                self.openai_base_url = base_url
                updates["openai_base_url"] = base_url

        return updates


    def apply_jev_update(
        self,
        *,
        jev_enabled: bool | None = None,
        jev_mode: str | None = None,
        jev_strategy: str | None = None,
        jev_base_url: str | None = None,
        jev_api_key: str | None = None,
    ) -> dict[str, str]:
        """Updates OpenJev verifier settings in-memory and returns persisted key/value delta."""
        updates: dict[str, str] = {}

        if jev_enabled is False:
            self.jev_mode = "off"
            self.use_jev_moderator = False
            updates["jev_mode"] = "off"
            updates["use_jev_moderator"] = "false"
        elif jev_enabled is True:
            requested_mode = (jev_mode or "").strip().lower()
            next_mode = requested_mode if requested_mode in ("active", "shadow") else "active"
            self.jev_mode = next_mode
            self.use_jev_moderator = next_mode == "active"
            updates["jev_mode"] = next_mode
            updates["use_jev_moderator"] = "true" if next_mode == "active" else "false"
        elif jev_mode is not None:
            norm = jev_mode.strip().lower()
            if norm in ("off", "shadow", "active"):
                self.jev_mode = norm
                self.use_jev_moderator = norm == "active"
                updates["jev_mode"] = norm
                updates["use_jev_moderator"] = "true" if norm == "active" else "false"

        if jev_strategy is not None:
            strat = jev_strategy.strip().lower()
            if strat in ("selective", "always"):
                self.jev_strategy = strat
                updates["jev_strategy"] = strat

        if jev_base_url is not None:
            clean_url = jev_base_url.strip().rstrip("/")
            self.jev_base_url = clean_url
            updates["jev_base_url"] = clean_url

        if jev_api_key is not None and jev_api_key.strip():
            clean_key = jev_api_key.strip()
            self.jev_api_key = clean_key
            updates["jev_api_key"] = clean_key

        return updates


settings = Settings()
