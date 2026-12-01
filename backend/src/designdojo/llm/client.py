from __future__ import annotations

import logging
import re
import time
from typing import Any
from urllib.parse import urlparse

import httpx
from pydantic import BaseModel, Field

from designdojo.config import LLMTaskRole, normalize_task_role, settings
from designdojo.core.sanitizer import sanitize_unicode
from designdojo.core.url_guard import is_private_or_local_url
from designdojo.llm.http_pool import get_async_http_client, get_sync_http_client

logger = logging.getLogger("designdojo.llm")
_ORIG_HTTPX_CLIENT = httpx.Client

_THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", re.IGNORECASE | re.DOTALL)
_UNCLOSED_THINK_RE = re.compile(r"<think>.*$", re.IGNORECASE | re.DOTALL)
_STRICT_OPENAI_HOSTS: frozenset[str] = frozenset({"api.openai.com", "api.groq.com"})


def _strip_thinking_blocks(text: str) -> str:
    """Removes inline `<think>...</think>` reasoning blocks emitted by thinking models."""
    cleaned = _THINK_BLOCK_RE.sub("", text or "")
    cleaned = _UNCLOSED_THINK_RE.sub("", cleaned)
    return cleaned.strip()


def _should_disable_thinking(
    model: str,
    base_url: str,
    *,
    disable_thinking_override: bool | None = None,
) -> bool:
    """Returns True when `chat_template_kwargs.enable_thinking=False` should be sent."""
    eff_disable = (
        settings.llm_disable_thinking
        if disable_thinking_override is None
        else disable_thinking_override
    )
    if not eff_disable:
        return False
    m = (model or "").lower()
    if not any(tok in m for tok in ("qwen3", "qwen-3", "granite", "gemma-4", "gemma4")):
        return False
    host = (urlparse(base_url or "").hostname or "").lower()
    return host not in _STRICT_OPENAI_HOSTS


def _normalize_usage(data_usage: dict[str, Any]) -> dict[str, int]:
    """Normalizes token usage schema across OpenAI, Anthropic, Gemini, and Ollama."""
    p_tokens = data_usage.get("prompt_tokens") or data_usage.get("input_tokens") or 0
    c_tokens = data_usage.get("completion_tokens") or data_usage.get("output_tokens") or 0
    t_tokens = data_usage.get("total_tokens") or (p_tokens + c_tokens)
    return {
        "prompt_tokens": int(p_tokens),
        "completion_tokens": int(c_tokens),
        "total_tokens": int(t_tokens),
    }


def _extract_timings_tps(data: dict[str, Any]) -> float:
    """Extracts model decode speed (tok/s) from llama.cpp `timings` or Ollama `eval_*` fields."""
    timings = data.get("timings")
    if isinstance(timings, dict):
        pps = timings.get("predicted_per_second")
        if isinstance(pps, (int, float)) and pps > 0:
            return round(float(pps), 1)
        pred_n = timings.get("predicted_n")
        pred_ms = timings.get("predicted_ms")
        if (
            isinstance(pred_n, (int, float))
            and isinstance(pred_ms, (int, float))
            and pred_n > 0
            and pred_ms > 0
        ):
            return round(float(pred_n) / (float(pred_ms) / 1000.0), 1)
    eval_count = data.get("eval_count")
    eval_duration_ns = data.get("eval_duration")
    if (
        isinstance(eval_count, (int, float))
        and isinstance(eval_duration_ns, (int, float))
        and eval_count > 0
        and eval_duration_ns > 0
    ):
        return round(float(eval_count) / (float(eval_duration_ns) / 1e9), 1)
    return 0.0


def _estimate_tokens_from_text(text: str) -> int:
    stripped = (text or "").strip()
    if not stripped:
        return 0
    return max(1, round(len(stripped) / 4))


class LLMMessage(BaseModel):
    role: str  # "system", "user", "assistant"
    content: str


class LLMResponse(BaseModel):
    content: str
    model: str
    provider: str
    usage: dict[str, int] = Field(default_factory=dict)
    latency_ms: float = 0.0
    tokens_per_sec: float = 0.0


class UniversalLLMClient:
    """Universal LLM client supporting OpenRouter, OpenAI, Anthropic, Gemini, Groq, Ollama, Mock."""

    def __init__(
        self,
        provider: str | None = None,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        timeout: float | None = None,
        disable_thinking: bool | None = None,
    ):
        self.timeout = settings.llm_timeout_seconds if timeout is None else timeout
        self.disable_thinking = disable_thinking
        self.provider = settings.resolve_provider(provider)

        if self.provider == "mock":
            self.api_key = ""
            self.model = settings.get_provider_model("mock")
            self.base_url = ""
        elif self.provider == "ollama":
            # Ollama does not require an API key; normalize host to OpenAI-compatible /v1
            self.api_key = api_key or settings.get_provider_api_key("ollama")
            self.model = model or settings.get_provider_model("ollama")
            raw_url = base_url or settings.get_provider_base_url(
                "ollama", for_openai_compat=True
            )
            self.base_url = raw_url.rstrip("/")
        else:
            self.api_key = (
                api_key if api_key is not None else settings.get_provider_api_key(self.provider)
            )
            self.model = model or settings.get_provider_model(self.provider)
            self.base_url = base_url or settings.get_provider_base_url(
                self.provider, for_openai_compat=True
            )
            # Treat localhost, LAN/VPN VMs, and SSH-tunneled OpenAI-compatible servers as local
            if (
                not self.api_key
                and self.provider in ("openai", "openrouter", "groq")
                and is_private_or_local_url(
                    self.base_url, trusted_hosts=settings.trusted_private_hosts_set
                )
            ):
                self.api_key = "local"

        # Validate credential requirements
        if self.provider not in ("mock", "ollama") and not self.api_key:
            logger.warning(
                "API key missing for provider '%s'. Calls will fail or require mock mode.",
                self.provider,
            )

        logger.info(
            "Initialized LLMClient: provider=%s, model=%s, base_url=%s",
            self.provider,
            self.model,
            self.base_url,
        )

    def generate(
        self,
        messages: list[dict[str, str]],
        system_prompt: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> LLMResponse:
        """Synchronously calls the configured LLM provider."""
        if self.provider == "mock":
            return self._mock_response(messages, system_prompt)

        if not self.api_key and self.provider != "ollama":
            raise ValueError(
                f"API key missing for provider '{self.provider}'. "
                f"Please set your key or configure llm_provider='mock'."
            )

        eff_temp = settings.llm_default_temperature if temperature is None else temperature
        eff_max_tokens = settings.llm_default_max_tokens if max_tokens is None else max_tokens

        formatted_msgs: list[dict[str, str]] = []
        if system_prompt:
            formatted_msgs.append({"role": "system", "content": system_prompt})
        formatted_msgs.extend(messages)
        formatted_msgs = sanitize_unicode(formatted_msgs)

        if self.provider in ("openrouter", "openai", "groq", "ollama"):
            return self._call_openai_compatible(
                formatted_msgs, temperature=eff_temp, max_tokens=eff_max_tokens
            )
        elif self.provider == "anthropic":
            return self._call_anthropic(
                formatted_msgs, temperature=eff_temp, max_tokens=eff_max_tokens
            )
        elif self.provider == "gemini":
            return self._call_gemini(
                formatted_msgs, temperature=eff_temp, max_tokens=eff_max_tokens
            )
        else:
            return self._mock_response(messages, system_prompt)

    def _build_openai_request(
        self,
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int,
    ) -> tuple[str, dict[str, str], dict[str, Any]]:
        endpoint = f"{self.base_url.rstrip('/')}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/Andexenn/DesignDojo",
            "X-Title": "DesignDojo",
        }
        raw_payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if _should_disable_thinking(
            self.model,
            self.base_url,
            disable_thinking_override=self.disable_thinking,
        ):
            raw_payload["chat_template_kwargs"] = {"enable_thinking": False}
        payload = sanitize_unicode(raw_payload)
        return endpoint, headers, payload

    def _finalize_response_telemetry(
        self,
        response: LLMResponse,
        messages: list[dict[str, str]],
        latency_ms: float,
    ) -> LLMResponse:
        """Populates per-call latency, usage fallbacks (for proxies omitting usage), and tok/s."""
        usage = dict(response.usage or {})
        pt = int(usage.get("prompt_tokens", 0) or 0)
        ct = int(usage.get("completion_tokens", 0) or 0)
        if ct == 0 and response.content.strip():
            ct = _estimate_tokens_from_text(response.content)
            if pt == 0:
                pt = sum(_estimate_tokens_from_text(m.get("content", "")) for m in messages)
            usage = {
                "prompt_tokens": pt,
                "completion_tokens": ct,
                "total_tokens": pt + ct,
            }
        tps = float(response.tokens_per_sec or 0.0)
        if tps <= 0.0 and ct > 0 and latency_ms > 0:
            tps = round(ct / (latency_ms / 1000.0), 1)
        response.usage = usage
        response.latency_ms = round(latency_ms, 1)
        response.tokens_per_sec = tps
        return response

    def _parse_openai_response(self, data: dict[str, Any]) -> LLMResponse:
        choice = data["choices"][0]
        raw_content = choice.get("message", {}).get("content") or ""
        content = _strip_thinking_blocks(raw_content)
        return LLMResponse(
            content=content,
            model=data.get("model", self.model),
            provider=self.provider,
            usage=_normalize_usage(data.get("usage", {})),
            tokens_per_sec=_extract_timings_tps(data),
        )

    def _post_sync(
        self,
        endpoint: str,
        headers: dict[str, str],
        payload: dict[str, Any],
    ) -> Any:
        # Respect unit tests that monkeypatch httpx.Client without poisoning the shared pool.
        if httpx.Client is not _ORIG_HTTPX_CLIENT:
            with httpx.Client(timeout=self.timeout, follow_redirects=False) as client:
                return client.post(endpoint, headers=headers, json=payload)
        client = get_sync_http_client()
        return client.post(endpoint, headers=headers, json=payload, timeout=self.timeout)

    def _call_openai_compatible(
        self,
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int,
    ) -> LLMResponse:
        endpoint, headers, payload = self._build_openai_request(messages, temperature, max_tokens)
        t0 = time.perf_counter()
        resp = self._post_sync(endpoint, headers, payload)
        resp.raise_for_status()
        parsed = self._parse_openai_response(resp.json())
        return self._finalize_response_telemetry(
            parsed, messages, (time.perf_counter() - t0) * 1000.0
        )

    def _build_anthropic_request(
        self,
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int,
    ) -> tuple[str, dict[str, str], dict[str, Any]]:
        endpoint = f"{self.base_url.rstrip('/')}/messages"
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }

        system_msg = ""
        user_assistant_msgs = []
        for msg in messages:
            if msg["role"] == "system":
                system_msg = msg["content"]
            else:
                user_assistant_msgs.append(msg)

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": user_assistant_msgs,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        if system_msg:
            if settings.llm_enable_prompt_caching:
                payload["system"] = [
                    {
                        "type": "text",
                        "text": system_msg,
                        "cache_control": {"type": "ephemeral"},
                    }
                ]
            else:
                payload["system"] = system_msg
        return endpoint, headers, sanitize_unicode(payload)

    def _parse_anthropic_response(self, data: dict[str, Any]) -> LLMResponse:
        content = "".join(block.get("text", "") for block in data.get("content", [])).strip()
        return LLMResponse(
            content=content,
            model=data.get("model", self.model),
            provider="anthropic",
            usage=_normalize_usage(data.get("usage", {})),
        )

    def _call_anthropic(
        self,
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int,
    ) -> LLMResponse:
        endpoint, headers, payload = self._build_anthropic_request(
            messages, temperature, max_tokens
        )
        t0 = time.perf_counter()
        resp = self._post_sync(endpoint, headers, payload)
        resp.raise_for_status()
        parsed = self._parse_anthropic_response(resp.json())
        return self._finalize_response_telemetry(
            parsed, messages, (time.perf_counter() - t0) * 1000.0
        )

    def _build_gemini_request(
        self,
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int,
    ) -> tuple[str, dict[str, str], dict[str, Any]]:
        endpoint = (
            f"{self.base_url.rstrip('/')}/models/{self.model}:generateContent?key={self.api_key}"
        )
        headers = {"Content-Type": "application/json"}

        contents = []
        for msg in messages:
            role = "user" if msg["role"] in ("user", "system") else "model"
            contents.append({"role": role, "parts": [{"text": msg["content"]}]})

        payload = sanitize_unicode(
            {
                "contents": contents,
                "generationConfig": {
                    "temperature": temperature,
                    "maxOutputTokens": max_tokens,
                },
            }
        )
        return endpoint, headers, payload

    def _parse_gemini_response(self, data: dict[str, Any]) -> LLMResponse:
        candidates = data.get("candidates", [])
        if not candidates:
            raise RuntimeError(f"Gemini API returned no candidates: {data}")
        parts = candidates[0].get("content", {}).get("parts", [])
        content = "".join(p.get("text", "") for p in parts).strip()
        usage_meta = data.get("usageMetadata", {})
        raw_usage = {
            "prompt_tokens": usage_meta.get("promptTokenCount", 0),
            "completion_tokens": usage_meta.get("candidatesTokenCount", 0),
            "total_tokens": usage_meta.get("totalTokenCount", 0),
        }
        return LLMResponse(
            content=content,
            model=self.model,
            provider="gemini",
            usage=_normalize_usage(raw_usage),
        )

    def _call_gemini(
        self,
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int,
    ) -> LLMResponse:
        endpoint, headers, payload = self._build_gemini_request(messages, temperature, max_tokens)
        t0 = time.perf_counter()
        resp = self._post_sync(endpoint, headers, payload)
        resp.raise_for_status()
        parsed = self._parse_gemini_response(resp.json())
        return self._finalize_response_telemetry(
            parsed, messages, (time.perf_counter() - t0) * 1000.0
        )

    async def agenerate(
        self,
        messages: list[dict[str, str]],
        system_prompt: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        *,
        http_client: httpx.AsyncClient | None = None,
    ) -> LLMResponse:
        """Asynchronously calls the configured LLM provider without blocking the event loop."""
        if self.provider == "mock":
            return self._mock_response(messages, system_prompt)

        if not self.api_key and self.provider != "ollama":
            raise ValueError(
                f"API key missing for provider '{self.provider}'. "
                f"Please set your key or configure llm_provider='mock'."
            )

        eff_temp = settings.llm_default_temperature if temperature is None else temperature
        eff_max_tokens = settings.llm_default_max_tokens if max_tokens is None else max_tokens

        formatted_msgs: list[dict[str, str]] = []
        if system_prompt:
            formatted_msgs.append({"role": "system", "content": system_prompt})
        formatted_msgs.extend(messages)
        formatted_msgs = sanitize_unicode(formatted_msgs)

        client = http_client or get_async_http_client()
        if self.provider in ("openrouter", "openai", "groq", "ollama"):
            endpoint, headers, payload = self._build_openai_request(
                formatted_msgs, eff_temp, eff_max_tokens
            )
            t0 = time.perf_counter()
            resp = await client.post(endpoint, headers=headers, json=payload, timeout=self.timeout)
            resp.raise_for_status()
            return self._finalize_response_telemetry(
                self._parse_openai_response(resp.json()),
                formatted_msgs,
                (time.perf_counter() - t0) * 1000.0,
            )
        if self.provider == "anthropic":
            endpoint, headers, payload = self._build_anthropic_request(
                formatted_msgs, eff_temp, eff_max_tokens
            )
            t0 = time.perf_counter()
            resp = await client.post(endpoint, headers=headers, json=payload, timeout=self.timeout)
            resp.raise_for_status()
            return self._finalize_response_telemetry(
                self._parse_anthropic_response(resp.json()),
                formatted_msgs,
                (time.perf_counter() - t0) * 1000.0,
            )
        if self.provider == "gemini":
            endpoint, headers, payload = self._build_gemini_request(
                formatted_msgs, eff_temp, eff_max_tokens
            )
            t0 = time.perf_counter()
            resp = await client.post(endpoint, headers=headers, json=payload, timeout=self.timeout)
            resp.raise_for_status()
            return self._finalize_response_telemetry(
                self._parse_gemini_response(resp.json()),
                formatted_msgs,
                (time.perf_counter() - t0) * 1000.0,
            )
        return self._mock_response(messages, system_prompt)

    def _mock_response(
        self, messages: list[dict[str, str]], system_prompt: str | None
    ) -> LLMResponse:
        """Deterministic mock response for offline testing, CI, or when provider='mock'."""
        last_user_msg = ""
        for m in reversed(messages):
            if m["role"] == "user":
                last_user_msg = m["content"]
                break

        marker = "### CANDIDATE MESSAGE\n"
        if marker in last_user_msg:
            last_user_msg = last_user_msg.split(marker, 1)[1].strip()

        content = self._generate_canned_analyst_response(last_user_msg)
        return LLMResponse(
            content=content,
            model="mock-analyst",
            provider="mock",
            usage={"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
        )

    def _generate_canned_analyst_response(self, user_msg: str) -> str:
        lower = user_msg.lower()
        if (
            "that's exactly my question" in lower
            or "that is exactly my question" in lower
            or ("expected write volume" in lower and "read-heavy" in lower)
        ):
            return (
                "I'm not looking for precision — take your best shot. Anchor your estimate from "
                "public knowledge: what scale does a Bitly-class consumer service plausibly create "
                "per month — millions or billions?"
            )
        if (
            "core functional requirements" in lower
            or "scale you anticipate" in lower
            or "what do you think" in lower
        ):
            return (
                "That is my question for you — I need your assumptions and estimates before "
                "we proceed. What write volume and read/write ratio are you planning for?"
            )
        if "4000" in lower or "4,000" in lower:
            return (
                "Hold: 100M URLs per month across 30 days is ~40 writes per second, not 4,000. "
                "Let us re-verify that arithmetic before sizing our storage."
            )
        if "locked down" in lower or "proceed to high" in lower or "ready for high" in lower:
            return (
                "The requirements and scale ground are established. Let us step back and "
                "survey the high-level architecture."
            )
        if "i don't know" in lower or "no idea" in lower or "have no clue" in lower:
            return (
                "For a consumer product like this, 100M monthly active URLs with a 10:1 "
                "read bias is standard. Shall we assume that ground?"
            )
        if "what database" in lower or "what should i use" in lower or "you tell me" in lower:
            return (
                "In this dojo, the choice of database is yours to make. I cannot decide for you. "
                "Before discussing storage, what are your expected access patterns, "
                "durability requirements, and latency constraints?"
            )
        elif any(
            tech in lower
            for tech in [
                "load balancer",
                "redis",
                "postgres",
                "mysql",
                "dynamodb",
                "kafka",
                "cassandra",
            ]
        ):
            return (
                "Matte (hold). You are jumping to architecture before establishing scope. "
                "What is your expected write throughput (QPS), read volume, and latency target?"
            )
        else:
            return (
                "Good. Let's quantify scope. What is your expected Daily Active User (DAU) count, "
                "daily write volume, and target latency?"
            )


def _origin_of(url: str | None) -> str:
    parsed = urlparse((url or "").strip())
    return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}" if parsed.netloc else ""


def get_llm_client(
    provider: str | None = None,
    *,
    task: LLMTaskRole = "default",
) -> UniversalLLMClient:
    """Returns a task-routed LLM client (`default`, `analyzer`, `interviewer`, `vision`).

    Prefers request-scoped BYOK credentials (plus optional per-task overrides) when
    bound, falling back smoothly to Settings task overrides and primary defaults.
    """
    from designdojo.core.credentials import get_active_request_credentials

    canonical_task = normalize_task_role(task)
    creds = get_active_request_credentials()
    if creds is not None and creds.use_byok:
        task_ovr = creds.task_overrides.get(canonical_task)
        eff_provider = (
            provider
            or (task_ovr.provider if task_ovr and task_ovr.provider else None)
            or creds.llm_provider
        )
        eff_model = (task_ovr.model if task_ovr and task_ovr.model else None) or creds.llm_model
        eff_url = (
            (task_ovr.base_url if task_ovr and task_ovr.base_url else None) or creds.llm_base_url
        )
        if task_ovr and task_ovr.api_key:
            eff_key: str | None = task_ovr.api_key
        elif task_ovr and (
            (task_ovr.base_url and _origin_of(task_ovr.base_url) != _origin_of(creds.llm_base_url))
            or (task_ovr.provider and task_ovr.provider != creds.llm_provider)
        ):
            eff_key = ""
        else:
            eff_key = creds.llm_api_key
        return UniversalLLMClient(
            provider=eff_provider,
            api_key=eff_key,
            base_url=eff_url,
            model=eff_model,
            disable_thinking=creds.llm_disable_thinking,
        )

    eff_disable = creds.llm_disable_thinking if creds is not None else None
    if canonical_task == "default":
        return UniversalLLMClient(provider=provider, disable_thinking=eff_disable)

    eff_provider, eff_model, eff_url, eff_key_str = settings.resolve_task_target(
        task=task,
        provider=provider,
    )
    if eff_provider == "mock":
        return UniversalLLMClient(provider="mock", disable_thinking=eff_disable)

    return UniversalLLMClient(
        provider=eff_provider,
        api_key=eff_key_str,
        base_url=eff_url,
        model=eff_model,
        disable_thinking=eff_disable,
    )
