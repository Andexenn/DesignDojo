"""HTTP client for self-hosted AlexWortega/openjev (Qwen3.5-4B NLI cross-encoder).

Supports `GET /health`, `POST /predict`, and `POST /decide` with strict timeouts,
optional Bearer authentication, latency tracking, and a graceful circuit breaker so
interviews never stall if the OpenJev host restarts or becomes unreachable.
"""

from __future__ import annotations

import logging
import time
from typing import Any

import httpx
from pydantic import BaseModel, Field

from designdojo.config import settings

logger = logging.getLogger("designdojo.openjev")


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
        circuit_failure_limit: int = 3,
        circuit_cooldown_seconds: float = 60.0,
    ) -> None:
        self._base_url_override = base_url
        self._api_key_override = api_key
        self._timeout_override = timeout
        self._transport = transport
        self._failure_limit = max(1, int(circuit_failure_limit))
        self._cooldown_seconds = max(1.0, float(circuit_cooldown_seconds))
        self._consecutive_failures = 0
        self._circuit_open_until = 0.0

    @property
    def base_url(self) -> str:
        raw = (
            self._base_url_override
            if self._base_url_override is not None
            else settings.jev_base_url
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
                exc,
            )

    def _make_client(self, timeout: float | None = None) -> httpx.Client:
        eff_timeout = self.timeout if timeout is None else timeout
        if self._transport is not None:
            return httpx.Client(timeout=eff_timeout, transport=self._transport)
        return httpx.Client(timeout=eff_timeout)

    def health(self, timeout: float = 5.0) -> dict[str, Any]:
        """Checks OpenJev readiness and resident memory via `GET /health`."""
        t0 = time.perf_counter()
        with self._make_client(timeout=timeout) as client:
            resp = client.get(f"{self.base_url}/health", headers=self._headers())
            resp.raise_for_status()
            data = resp.json()
            if isinstance(data, dict):
                data["duration_ms"] = round((time.perf_counter() - t0) * 1000, 1)
                return data
            return {"status": "unknown", "raw": data}

    def predict(self, pairs: list[tuple[str, str]]) -> JevPredictResult:
        """Scores batched `(premise, hypothesis)` pairs via `POST /predict`."""
        if self.is_circuit_open:
            raise RuntimeError("OpenJev circuit breaker is open")
        t0 = time.perf_counter()
        payload = {"pairs": [[p, h] for p, h in pairs]}
        try:
            with self._make_client() as client:
                resp = client.post(
                    f"{self.base_url}/predict",
                    headers=self._headers(),
                    json=payload,
                )
                resp.raise_for_status()
                data = resp.json()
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
        """Scores typed decision options via `POST /decide` (`normalized_entailment_v1`)."""
        if self.is_circuit_open:
            raise RuntimeError("OpenJev circuit breaker is open")
        t0 = time.perf_counter()
        payload = {
            "state": state,
            "instructions": instructions,
            "options": options,
        }
        try:
            with self._make_client() as client:
                resp = client.post(
                    f"{self.base_url}/decide",
                    headers=self._headers(),
                    json=payload,
                )
                resp.raise_for_status()
                data = resp.json()
            self._record_success()
            raw_probs = data.get("probabilities") or {}
            return JevDecideResult(
                probability_method=str(data.get("probability_method") or ""),
                probabilities={str(k): float(v) for k, v in raw_probs.items()},
                duration_ms=round((time.perf_counter() - t0) * 1000, 1),
            )
        except Exception as exc:
            self._record_failure(exc)
            raise


openjev_client = OpenJevClient()
