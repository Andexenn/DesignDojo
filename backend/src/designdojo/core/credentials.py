"""Request-scoped, zero-persistence BYOK credentials carrier and ContextVar scoping."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from urllib.parse import urlparse

from designdojo.config import (
    CANONICAL_TASK_ROLES,
    PROVIDER_DEFAULTS,
    Settings,
    settings,
)
from designdojo.core.url_guard import validate_outbound_url
from fastapi import HTTPException, Request

_TASK_HEADER_PREFIXES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("analyzer", ("analyzer",)),
    ("interviewer", ("interviewer", "renderer")),
    ("vision", ("vision",)),
)


@dataclass(frozen=True, slots=True)
class TaskCredentials:
    """Stateless per-request model/endpoint override for one pipeline task role."""

    provider: str | None = None
    model: str | None = None
    base_url: str | None = None
    api_key: str | None = None


@dataclass(frozen=True, slots=True)
class RequestCredentials:
    """Immutable, non-persisted per-request LLM & OpenJev credentials (RAM only)."""

    use_byok: bool = False
    llm_provider: str | None = None
    llm_model: str | None = None
    llm_base_url: str | None = None
    llm_api_key: str | None = None
    llm_disable_thinking: bool | None = None
    task_overrides: dict[str, TaskCredentials] = field(default_factory=dict)
    jev_override: bool = False
    jev_enabled: bool = False
    jev_mode: str = "off"
    jev_strategy: str = "selective"
    jev_base_url: str | None = None
    jev_api_key: str | None = None

    def __repr__(self) -> str:
        return (
            f"RequestCredentials(use_byok={self.use_byok}, "
            f"llm_provider={self.llm_provider!r}, "
            f"has_llm_key={bool(self.llm_api_key)}, "
            f"task_roles={tuple(self.task_overrides.keys())!r}, "
            f"jev_override={self.jev_override}, "
            f"jev_enabled={self.jev_enabled}, "
            f"jev_mode={self.jev_mode!r}, "
            f"has_jev_key={bool(self.jev_api_key)})"
        )

    def __str__(self) -> str:
        return self.__repr__()


_active_request_credentials: ContextVar[RequestCredentials | None] = ContextVar(
    "active_request_credentials", default=None
)


def get_active_request_credentials() -> RequestCredentials | None:
    """Returns request-scoped credentials bound to the current async task / worker thread."""
    return _active_request_credentials.get()


@contextmanager
def scoped_request_credentials(creds: RequestCredentials | None) -> Iterator[None]:
    """Binds immutable per-request credentials to the active ContextVar for one turn."""
    token = _active_request_credentials.set(creds)
    try:
        yield
    finally:
        _active_request_credentials.reset(token)


def _parse_optional_bool(raw: str | None) -> bool | None:
    if raw is None:
        return None
    norm = raw.strip().lower()
    if norm in ("true", "1", "yes", "on"):
        return True
    if norm in ("false", "0", "no", "off"):
        return False
    return None


def _first_header(headers: Mapping[str, str], aliases: tuple[str, ...], suffix: str) -> str:
    for prefix in aliases:
        val = (headers.get(f"x-{prefix}-{suffix}") or "").strip()
        if val:
            return val
    return ""


def _origin_of(url: str | None) -> str:
    parsed = urlparse((url or "").strip())
    return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}" if parsed.netloc else ""


def extract_request_credentials(
    request: Request,
    cfg_settings: Settings | None = None,
) -> RequestCredentials | None:
    """Extracts and validates optional stateless BYOK headers against deployment rules.

    Headers (all optional):
      - Primary: X-LLM-Provider, X-LLM-Model, X-LLM-Base-URL, X-LLM-API-Key
      - Per-task: X-Analyzer-*, X-Interviewer-* (alias: X-Renderer-*), X-Vision-*
      - Verifier: X-Jev-Enabled, X-Jev-Mode, X-Jev-Strategy, X-Jev-Base-URL, X-Jev-API-Key
    """
    eff_settings = cfg_settings or settings
    headers = request.headers
    llm_provider_raw = (headers.get("x-llm-provider") or "").strip().lower()
    llm_model = (headers.get("x-llm-model") or "").strip() or None
    llm_base_url_raw = (headers.get("x-llm-base-url") or "").strip()
    llm_api_key = (headers.get("x-llm-api-key") or "").strip() or None
    llm_disable_thinking = _parse_optional_bool(headers.get("x-llm-disable-thinking"))

    raw_tasks: dict[str, tuple[str, str | None, str, str | None]] = {}
    for canonical, aliases in _TASK_HEADER_PREFIXES:
        t_prov = _first_header(headers, aliases, "provider").lower()
        t_model = _first_header(headers, aliases, "model") or None
        t_url = _first_header(headers, aliases, "base-url")
        t_key = _first_header(headers, aliases, "api-key") or None
        if t_prov or t_model or t_url or t_key:
            raw_tasks[canonical] = (t_prov, t_model, t_url, t_key)

    jev_enabled_opt = _parse_optional_bool(headers.get("x-jev-enabled"))
    jev_mode_raw = (headers.get("x-jev-mode") or "").strip().lower()
    jev_strategy_raw = (headers.get("x-jev-strategy") or "").strip().lower()
    jev_base_url_raw = (headers.get("x-jev-base-url") or "").strip()
    jev_api_key = (headers.get("x-jev-api-key") or "").strip() or None

    has_any_llm_header = bool(llm_provider_raw or llm_model or llm_base_url_raw or llm_api_key)
    has_any_task_header = bool(raw_tasks)
    has_any_jev_header = bool(
        jev_enabled_opt is not None
        or jev_mode_raw
        or jev_strategy_raw
        or jev_base_url_raw
        or jev_api_key
    )
    if (
        not has_any_llm_header
        and not has_any_task_header
        and not has_any_jev_header
        and llm_disable_thinking is None
    ):
        return None

    mode = eff_settings.deployment_mode

    # Validate primary LLM pass-through headers
    use_byok = False
    llm_provider: str | None = None
    llm_base_url: str | None = None

    if has_any_llm_header:
        if llm_provider_raw and llm_provider_raw not in PROVIDER_DEFAULTS:
            raise HTTPException(
                status_code=422,
                detail=f"Unsupported X-LLM-Provider '{llm_provider_raw}'.",
            )
        llm_provider = llm_provider_raw or None

        if mode == "cloud" and llm_provider == "ollama":
            raise HTTPException(
                status_code=422,
                detail=(
                    "Local Ollama models cannot be reached from cloud mode. "
                    "Run `uvx designdojo serve` locally to use Ollama."
                ),
            )

        # Strict isolation rule (C-03): never combine a user-supplied base_url with server keys
        if llm_base_url_raw and not llm_api_key and llm_provider != "ollama":
            raise HTTPException(
                status_code=422,
                detail=(
                    "Custom X-LLM-Base-URL requires X-LLM-API-Key "
                    "(server free-tier keys are never sent to user-supplied endpoints)."
                ),
            )

        if llm_base_url_raw:
            llm_base_url = validate_outbound_url(
                llm_base_url_raw,
                deployment_mode=mode,
                kind="llm",
                provider=llm_provider,
            )

        if llm_api_key or llm_provider == "ollama":
            use_byok = True
            if llm_provider is None:
                is_or_key = (llm_api_key or "").startswith("sk-or-v1-")
                llm_provider = "openrouter" if is_or_key else "openai"
        elif llm_provider is not None or llm_model is not None:
            raise HTTPException(
                status_code=422,
                detail=(
                    "X-LLM-API-Key is required when overriding LLM provider or model via headers."
                ),
            )

    # Validate optional per-task model/endpoint overrides uniformly
    task_overrides: dict[str, TaskCredentials] = {}
    if raw_tasks:
        primary_origin = _origin_of(llm_base_url)
        for role in CANONICAL_TASK_ROLES:
            entry = raw_tasks.get(role)
            if entry is None:
                continue
            t_prov_raw, t_model, t_url_raw, t_key = entry
            header_label = role.capitalize()

            if t_prov_raw and t_prov_raw not in PROVIDER_DEFAULTS:
                raise HTTPException(
                    status_code=422,
                    detail=f"Unsupported X-{header_label}-Provider '{t_prov_raw}'.",
                )
            t_prov = t_prov_raw or None

            if mode == "cloud" and t_prov == "ollama":
                raise HTTPException(
                    status_code=422,
                    detail=(
                        "Local Ollama models cannot be reached from cloud mode. "
                        "Run `uvx designdojo serve` locally to use Ollama."
                    ),
                )

            if not use_byok and (t_url_raw or t_prov or t_model):
                raise HTTPException(
                    status_code=422,
                    detail=(
                        f"X-LLM-API-Key is required when overriding {header_label} "
                        "provider or model via headers."
                    ),
                )

            t_url: str | None = None
            if t_url_raw:
                t_url = validate_outbound_url(
                    t_url_raw,
                    deployment_mode=mode,
                    kind="llm",
                    provider=t_prov or llm_provider,
                )
                url_differs = not primary_origin or _origin_of(t_url) != primary_origin
                if (
                    not t_key
                    and (not use_byok or (mode == "cloud" and url_differs))
                    and t_prov != "ollama"
                ):
                    raise HTTPException(
                        status_code=422,
                        detail=(
                            f"Custom X-{header_label}-Base-URL requires X-{header_label}-API-Key "
                            "when targeting a different host."
                        ),
                    )

            if t_prov and t_prov != llm_provider and not t_key and t_prov != "ollama":
                if mode == "cloud":
                    raise HTTPException(
                        status_code=422,
                        detail=(
                            f"X-{header_label}-API-Key is required when switching "
                            f"{header_label} to a different provider."
                        ),
                    )

            task_overrides[role] = TaskCredentials(
                provider=t_prov,
                model=t_model,
                base_url=t_url,
                api_key=t_key,
            )

    # Validate OpenJev pass-through headers
    jev_override = False
    jev_enabled = False
    jev_mode = "off"
    jev_strategy = "selective"
    jev_base_url: str | None = None

    if has_any_jev_header:
        jev_override = True
        wants_jev_on = jev_enabled_opt is True or (
            jev_enabled_opt is None and jev_mode_raw in ("active", "shadow")
        )
        if wants_jev_on:
            if not jev_base_url_raw:
                raise HTTPException(
                    status_code=422,
                    detail="X-Jev-Base-URL is required when X-Jev-Enabled is true.",
                )
            if not jev_api_key:
                raise HTTPException(
                    status_code=422,
                    detail="X-Jev-API-Key is required when X-Jev-Enabled is true.",
                )
            jev_base_url = validate_outbound_url(
                jev_base_url_raw,
                deployment_mode=mode,
                kind="jev",
            )
            jev_enabled = True
            jev_mode = jev_mode_raw if jev_mode_raw in ("active", "shadow") else "active"
            jev_strategy = (
                jev_strategy_raw if jev_strategy_raw in ("selective", "always") else "selective"
            )
        else:
            jev_enabled = False
            jev_mode = "off"

    return RequestCredentials(
        use_byok=use_byok,
        llm_provider=llm_provider,
        llm_model=llm_model,
        llm_base_url=llm_base_url,
        llm_api_key=llm_api_key,
        llm_disable_thinking=llm_disable_thinking,
        task_overrides=task_overrides,
        jev_override=jev_override,
        jev_enabled=jev_enabled,
        jev_mode=jev_mode,
        jev_strategy=jev_strategy,
        jev_base_url=jev_base_url,
        jev_api_key=jev_api_key if jev_enabled else None,
    )
