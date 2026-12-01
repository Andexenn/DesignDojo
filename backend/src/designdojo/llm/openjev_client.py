"""HTTP client for self-hosted OpenJev & SystemOne NLI decision verifiers.

Supports `GET /health`, `POST /predict`, `POST /decide` (OpenJev legacy `:8010`), and
`POST /v1/systemone` / `/api/alpha/decisions` (SystemOne OpenJev `:8081`) with automatic
`404 -> /v1/systemone` protocol fallback, strict timeouts, optional Bearer authentication,
latency tracking, and a graceful circuit breaker.
"""

from __future__ import annotations

import logging
import time
from typing import Any

import httpx
from pydantic import BaseModel, Field

from designdojo.config import settings
from designdojo.core.sanitizer import redact_secrets
from designdojo.llm.http_pool import get_async_http_client, get_sync_http_client

logger = logging.getLogger("designdojo.openjev")

_SYSONE_SUFFIXES: tuple[str, ...] = (
    "/v1/systemone",
    "/api/v1/systemone",
    "/api/alpha/decisions",
)
_LIVE_PROTOCOL_CACHE: dict[str, str] = {}


def _split_base_and_systemone_path(base_url: str) -> tuple[str, str, bool]:
    """Splits root origin from optional `/v1/systemone` or `/v1` suffix."""
    clean = (base_url or "").strip().rstrip("/")
    lower = clean.lower()
    for suffix in _SYSONE_SUFFIXES:
        if lower.endswith(suffix):
            return clean[: -len(suffix)], clean[len(clean) - len(suffix) :], True
    if lower.endswith("/decide"):
        return clean[: -len("/decide")], "/v1/systemone", False
    if lower.endswith("/v1"):
        return clean[: -len("/v1")], "/v1/systemone", False
    return clean, "/v1/systemone", False


def _systemone_payload(
    state: str,
    instructions: str,
    options: dict[str, str],
) -> dict[str, Any]:
    """Builds a `/v1/systemone` choice payload matching DesignDojo decision specs."""
    return {
        "state": state,
        "questions": {
            "decision": {
                "type": "choice",
                "instructions": instructions,
                "criteria": options,
            }
        },
    }


def _parse_decide_result(
    data: dict[str, Any],
    options: dict[str, str],
    t0: float,
) -> JevDecideResult:
    """Parses either OpenJev `/decide` or SystemOne `/v1/systemone` choice responses."""
    raw_probs: dict[str, Any] = {}
    answers = data.get("answers")
    if isinstance(answers, dict):
        decision = answers.get("decision") or {}
        if isinstance(decision, dict):
            raw_probs = dict(decision.get("probabilities") or {})
            if not raw_probs and decision.get("choice") in options:
                chosen = str(decision["choice"])
                try:
                    conf = max(0.0, min(1.0, float(decision.get("confidence", 0.5))))
                except (TypeError, ValueError):
                    conf = 0.5
                others = [k for k in options if k != chosen]
                share = (1.0 - conf) / len(others) if others else 0.0
                raw_probs = {k: (conf if k == chosen else share) for k in options}
    else:
        raw_probs = dict(data.get("probabilities") or {})

    return JevDecideResult(
        probability_method=str(data.get("probability_method") or ""),
        probabilities={str(k): float(v) for k, v in raw_probs.items()},
        duration_ms=round((time.perf_counter() - t0) * 1000, 1),
    )


class JevPredictResult(BaseModel):
    """Structured response from OpenJev `POST /predict`."""

    labels: list[str] = Field(default_factory=list)
    probabilities: list[list[float]] = Field(default_factory=list)
    duration_ms: float = 0.0


class JevDecideResult(BaseModel):
    """Structured response from OpenJev `POST /decide`."""

    probability_method: str = ""
    probabilities: dict[str, float] = Field(default_factory=dict)
    duration_ms: float = 0.0

    @property
    def top_option(self) -> tuple[str, float]:
        """Returns `(option_key, probability)` for the highest-scoring option."""
        if not self.probabilities:
            return "", 0.0
        best_k = max(self.probabilities, key=lambda k: self.probabilities[k])
        return best_k, float(self.probabilities[best_k])


class OpenJevClient:
    """Resilient synchronous HTTP client for a self-hosted OpenJev inference service."""

    def __init__(
        self,
        base_url: str | None = None,
        api_key: str | None = None,
        timeout: float | None = None,
        *,
        transport: httpx.BaseTransport | None = None,
        async_transport: httpx.AsyncBaseTransport | None = None,
        circuit_failure_limit: int = 3,
        circuit_cooldown_seconds: float = 60.0,
    ) -> None:
        self._base_url_override = base_url
        self._api_key_override = api_key
        self._timeout_override = timeout
        self._transport = transport
        self._async_transport = async_transport
        self._failure_limit = max(1, int(circuit_failure_limit))
        self._cooldown_seconds = max(1.0, float(circuit_cooldown_seconds))
        self._consecutive_failures = 0
        self._circuit_open_until = 0.0
        self._instance_protocol: dict[str, str] = {}

    @property
    def base_url(self) -> str:
        raw = (
            self._base_url_override
            if self._base_url_override is not None
            else settings.resolved_jev_base_url
        )
        return raw.rstrip("/")

    @property
    def api_key(self) -> str:
        if self._api_key_override is not None:
            return self._api_key_override
        return settings.jev_api_key

    @property
    def timeout(self) -> float:
        return (
            float(self._timeout_override)
            if self._timeout_override is not None
            else float(settings.jev_timeout_seconds)
        )

    @property
    def is_circuit_open(self) -> bool:
        return time.monotonic() < self._circuit_open_until

    def reset_circuit(self) -> None:
        """Resets circuit-breaker failure state."""
        self._consecutive_failures = 0
        self._circuit_open_until = 0.0

    def _protocol_cache(self) -> dict[str, str]:
        if self._transport is not None or self._async_transport is not None:
            return self._instance_protocol
        return _LIVE_PROTOCOL_CACHE

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def _record_success(self) -> None:
        self._consecutive_failures = 0
        self._circuit_open_until = 0.0

    def _record_failure(self, exc: Exception) -> None:
        self._consecutive_failures += 1
        if self._consecutive_failures >= self._failure_limit:
            self._circuit_open_until = time.monotonic() + self._cooldown_seconds
            logger.warning(
                "OpenJev circuit breaker opened for %.0fs after %d failures (%s).",
                self._cooldown_seconds,
                self._consecutive_failures,
                redact_secrets(exc),
            )

    def _get_sync(self, url: str, timeout: float = 5.0) -> Any:
        if self._transport is not None:
            with httpx.Client(
                timeout=timeout, transport=self._transport, follow_redirects=False
            ) as client:
                resp = client.get(url, headers=self._headers())
                resp.raise_for_status()
                return resp.json()
        client = get_sync_http_client()
        resp = client.get(url, headers=self._headers(), timeout=timeout)
        resp.raise_for_status()
        return resp.json()

    async def _get_async(self, url: str, timeout: float = 5.0) -> Any:
        if self._async_transport is not None:
            async with httpx.AsyncClient(
                timeout=timeout, transport=self._async_transport, follow_redirects=False
            ) as client:
                resp = await client.get(url, headers=self._headers())
                resp.raise_for_status()
                return resp.json()
        client = get_async_http_client()
        resp = await client.get(url, headers=self._headers(), timeout=timeout)
        resp.raise_for_status()
        return resp.json()

    def _post_sync(self, url: str, payload: dict[str, Any], timeout: float | None = None) -> Any:
        eff_timeout = self.timeout if timeout is None else timeout
        if self._transport is not None:
            with httpx.Client(
                timeout=eff_timeout, transport=self._transport, follow_redirects=False
            ) as client:
                resp = client.post(url, headers=self._headers(), json=payload)
                resp.raise_for_status()
                return resp.json()
        client = get_sync_http_client()
        resp = client.post(url, headers=self._headers(), json=payload, timeout=eff_timeout)
        resp.raise_for_status()
        return resp.json()

    async def _post_async(
        self, url: str, payload: dict[str, Any], timeout: float | None = None
    ) -> Any:
        eff_timeout = self.timeout if timeout is None else timeout
        if self._async_transport is not None:
            async with httpx.AsyncClient(
                timeout=eff_timeout, transport=self._async_transport, follow_redirects=False
            ) as client:
                resp = await client.post(url, headers=self._headers(), json=payload)
                resp.raise_for_status()
                return resp.json()
        client = get_async_http_client()
        resp = await client.post(url, headers=self._headers(), json=payload, timeout=eff_timeout)
        resp.raise_for_status()
        return resp.json()

    def health(self, timeout: float = 5.0) -> dict[str, Any]:
        """Checks OpenJev readiness and resident memory via `GET /health`."""
        root, _, _ = _split_base_and_systemone_path(self.base_url)
        t0 = time.perf_counter()
        data = self._get_sync(f"{root}/health", timeout=timeout)
        if isinstance(data, dict):
            data["duration_ms"] = round((time.perf_counter() - t0) * 1000, 1)
            return data
        return {"status": "unknown", "raw": data}

    async def ahealth(self, timeout: float = 5.0) -> dict[str, Any]:
        """Asynchronously checks OpenJev readiness and memory via `GET /health`."""
        root, _, _ = _split_base_and_systemone_path(self.base_url)
        t0 = time.perf_counter()
        data = await self._get_async(f"{root}/health", timeout=timeout)
        if isinstance(data, dict):
            data["duration_ms"] = round((time.perf_counter() - t0) * 1000, 1)
            return data
        return {"status": "unknown", "raw": data}

    def predict(self, pairs: list[tuple[str, str]]) -> JevPredictResult:
        """Scores batched `(premise, hypothesis)` pairs via `POST /predict`."""
        if self.is_circuit_open:
            raise RuntimeError("OpenJev circuit breaker is open")
        root, _, _ = _split_base_and_systemone_path(self.base_url)
        t0 = time.perf_counter()
        payload = {"pairs": [[p, h] for p, h in pairs]}
        try:
            data = self._post_sync(f"{root}/predict", payload)
            self._record_success()
            return JevPredictResult(
                labels=list(data.get("labels") or []),
                probabilities=[list(row) for row in (data.get("probabilities") or [])],
                duration_ms=round((time.perf_counter() - t0) * 1000, 1),
            )
        except Exception as exc:
            self._record_failure(exc)
            raise

    async def apredict(self, pairs: list[tuple[str, str]]) -> JevPredictResult:
        """Asynchronously scores batched `(premise, hypothesis)` pairs via `POST /predict`."""
        if self.is_circuit_open:
            raise RuntimeError("OpenJev circuit breaker is open")
        root, _, _ = _split_base_and_systemone_path(self.base_url)
        t0 = time.perf_counter()
        payload = {"pairs": [[p, h] for p, h in pairs]}
        try:
            data = await self._post_async(f"{root}/predict", payload)
            self._record_success()
            return JevPredictResult(
                labels=list(data.get("labels") or []),
                probabilities=[list(row) for row in (data.get("probabilities") or [])],
                duration_ms=round((time.perf_counter() - t0) * 1000, 1),
            )
        except Exception as exc:
            self._record_failure(exc)
            raise

    def decide(
        self,
        *,
        state: str,
        instructions: str,
        options: dict[str, str],
    ) -> JevDecideResult:
        """Scores typed decision options via OpenJev `/decide` or `/v1/systemone`."""
        if self.is_circuit_open:
            raise RuntimeError("OpenJev circuit breaker is open")
        root, sysone_path, prefer_sysone = _split_base_and_systemone_path(self.base_url)
        cache = self._protocol_cache()
        use_sysone = prefer_sysone or cache.get(root) == "systemone"
        t0 = time.perf_counter()

        if use_sysone:
            try:
                data = self._post_sync(
                    f"{root}{sysone_path}",
                    _systemone_payload(state, instructions, options),
                )
                self._record_success()
                return _parse_decide_result(data, options, t0)
            except Exception as exc:
                self._record_failure(exc)
                raise

        payload = {"state": state, "instructions": instructions, "options": options}
        try:
            data = self._post_sync(f"{root}/decide", payload)
            self._record_success()
            return _parse_decide_result(data, options, t0)
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code not in (404, 405):
                self._record_failure(exc)
                raise
            try:
                data = self._post_sync(
                    f"{root}{sysone_path}",
                    _systemone_payload(state, instructions, options),
                )
                cache[root] = "systemone"
                self._record_success()
                return _parse_decide_result(data, options, t0)
            except Exception as fallback_exc:
                self._record_failure(fallback_exc)
                raise
        except Exception as exc:
            self._record_failure(exc)
            raise

    async def adecide(
        self,
        *,
        state: str,
        instructions: str,
        options: dict[str, str],
    ) -> JevDecideResult:
        """Asynchronously scores decision options via `/decide` or `/v1/systemone`."""
        if self.is_circuit_open:
            raise RuntimeError("OpenJev circuit breaker is open")
        root, sysone_path, prefer_sysone = _split_base_and_systemone_path(self.base_url)
        cache = self._protocol_cache()
        use_sysone = prefer_sysone or cache.get(root) == "systemone"
        t0 = time.perf_counter()

        if use_sysone:
            try:
                data = await self._post_async(
                    f"{root}{sysone_path}",
                    _systemone_payload(state, instructions, options),
                )
                self._record_success()
                return _parse_decide_result(data, options, t0)
            except Exception as exc:
                self._record_failure(exc)
                raise

        payload = {"state": state, "instructions": instructions, "options": options}
        try:
            data = await self._post_async(f"{root}/decide", payload)
            self._record_success()
            return _parse_decide_result(data, options, t0)
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code not in (404, 405):
                self._record_failure(exc)
                raise
            try:
                data = await self._post_async(
                    f"{root}{sysone_path}",
                    _systemone_payload(state, instructions, options),
                )
                cache[root] = "systemone"
                self._record_success()
                return _parse_decide_result(data, options, t0)
            except Exception as fallback_exc:
                self._record_failure(fallback_exc)
                raise
        except Exception as exc:
            self._record_failure(exc)
            raise


openjev_client = OpenJevClient()
