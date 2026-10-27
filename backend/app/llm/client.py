from __future__ import annotations

import logging
from typing import Any

import httpx
from pydantic import BaseModel, Field

from app.config import settings

logger = logging.getLogger("designdojo.llm")


class LLMMessage(BaseModel):
    role: str  # "system", "user", "assistant"
    content: str


class LLMResponse(BaseModel):
    content: str
    model: str
    provider: str
    usage: dict[str, Any] = Field(default_factory=dict)


class UniversalLLMClient:
    """Universal LLM client supporting OpenRouter, OpenAI, Anthropic, Gemini, Ollama, and Mock."""

    def __init__(
        self,
        provider: str | None = None,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        timeout: float = 30.0,
    ):
        self.provider = (provider or settings.llm_provider).lower()
        self.api_key = api_key or settings.openai_api_key or settings.anthropic_api_key
        self.base_url = base_url or settings.openai_base_url
        self.model = model or settings.openai_model
        self.timeout = timeout

        # Auto-resolve provider
        if self.provider == "auto":
            if "openrouter.ai" in self.base_url:
                self.provider = "openrouter"
            elif self.api_key.startswith("sk-or-v1-"):
                self.provider = "openrouter"
                self.base_url = "https://openrouter.ai/api/v1"
            elif settings.openai_api_key:
                self.provider = "openai"
            elif settings.anthropic_api_key:
                self.provider = "anthropic"
                self.model = settings.anthropic_model
            elif settings.gemini_api_key:
                self.provider = "gemini"
                self.model = settings.gemini_model
            else:
                self.provider = "mock"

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
        temperature: float = 0.4,
        max_tokens: int = 500,
    ) -> LLMResponse:
        """Synchronously calls the configured LLM provider."""
        if self.provider == "mock" or not self.api_key:
            return self._mock_response(messages, system_prompt)

        formatted_msgs: list[dict[str, str]] = []
        if system_prompt:
            formatted_msgs.append({"role": "system", "content": system_prompt})
        formatted_msgs.extend(messages)

        if self.provider in ("openrouter", "openai", "groq", "ollama"):
            return self._call_openai_compatible(
                formatted_msgs, temperature=temperature, max_tokens=max_tokens
            )
        elif self.provider == "anthropic":
            return self._call_anthropic(
                formatted_msgs, temperature=temperature, max_tokens=max_tokens
            )
        else:
            return self._mock_response(messages, system_prompt)

    def _call_openai_compatible(
        self,
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int,
    ) -> LLMResponse:
        endpoint = f"{self.base_url.rstrip('/')}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/Andexenn/DesignDojo",
            "X-Title": "DesignDojo",
        }
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.post(endpoint, headers=headers, json=payload)
                resp.raise_for_status()
                data = resp.json()
                choice = data["choices"][0]
                content = choice.get("message", {}).get("content", "").strip()
                return LLMResponse(
                    content=content,
                    model=data.get("model", self.model),
                    provider=self.provider,
                    usage=data.get("usage", {}),
                )
        except Exception as e:
            logger.warning("OpenAI-compatible LLM call failed (%s). Falling back to mock.", e)
            return self._mock_response(messages, None)

    def _call_anthropic(
        self,
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int,
    ) -> LLMResponse:
        endpoint = "https://api.anthropic.com/v1/messages"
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
            payload["system"] = system_msg

        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.post(endpoint, headers=headers, json=payload)
                resp.raise_for_status()
                data = resp.json()
                content = "".join(
                    block.get("text", "") for block in data.get("content", [])
                ).strip()
                return LLMResponse(
                    content=content,
                    model=data.get("model", self.model),
                    provider="anthropic",
                    usage=data.get("usage", {}),
                )
        except Exception as e:
            logger.warning("Anthropic API call failed (%s). Falling back to mock.", e)
            return self._mock_response(messages, None)

    def _mock_response(
        self, messages: list[dict[str, str]], system_prompt: str | None
    ) -> LLMResponse:
        """Deterministic mock response for offline testing, CI, or when API is unavailable."""
        last_user_msg = ""
        for m in reversed(messages):
            if m["role"] == "user":
                last_user_msg = m["content"]
                break

        content = self._generate_canned_analyst_response(last_user_msg)
        return LLMResponse(
            content=content,
            model="mock-analyst",
            provider="mock",
            usage={"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
        )

    def _generate_canned_analyst_response(self, user_msg: str) -> str:
        lower = user_msg.lower()
        if "what database" in lower or "what should i use" in lower or "you tell me" in lower:
            return (
                "In this dojo, the candidate holds the brush. I cannot pick the database for you. "
                "Before discussing storage, what are your expected write volume, "
                "read-to-write ratio, and latency constraints?"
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
                "Matte (待て — hold). You are jumping to architecture before establishing scope. "
                "What is your expected write throughput (QPS), read volume, and latency target?"
            )
        else:
            return (
                "Good. Let's quantify scope. What is your expected Daily Active User (DAU) count, "
                "daily write volume, and target latency?"
            )


def get_llm_client() -> UniversalLLMClient:
    return UniversalLLMClient()
