"""Selective OpenJev NLI decision verifier (`shadow` & `active` modes with parachute fallback).

Architecture:
- Pure code (`@mention`, explicit `TurnRequest.action`, C6 gates, C1 bank, `verify_quote`, C9)
  runs untouched in every mode.
- When `JEV_MODE == "off"` or `LLM_PROVIDER == "mock"` (`analysis.source == "offline"`):
  burns 0 OpenJev calls and preserves 100% deterministic CI parity.
- When `JEV_MODE == "shadow"`: runs selective 2-option OpenJev `/decide` gates alongside
  `TurnAnalyzer` and logs calibrated scores + hypothetical overrides without changing routing.
- When `JEV_MODE == "active"`: applies calibrated OpenJev vetoes and tie-breakers onto
  `TurnAnalysis` while falling back seamlessly on timeout, error, or low confidence.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any, cast

import yaml
from pydantic import BaseModel, Field

from designdojo.config import settings
from designdojo.llm.openjev_client import OpenJevClient, openjev_client
from designdojo.models.analysis import SpeakerDomain, TurnAnalysis, TurnIntent
from designdojo.models.state import InterviewState
from designdojo.tools.moderator_tools import has_substantive_whiteboard

logger = logging.getLogger("designdojo.jev_decider")

_MENTION_RE = re.compile(
    r"(?<!\w)@(data|architect|skeptic|scalability|hm|hiring|analyst|requirements)\b",
    re.IGNORECASE,
)

# Cross-domain cues in DEEP_DIVE where Slot-3 can confuse architect vs skeptic
_CACHE_SCALE_CUES: tuple[str, ...] = (
    "redis",
    "cache",
    "caching",
    "memcached",
    "cdn",
    "stampede",
    "eviction",
    "spof",
    "outage",
    "100x",
    "spike",
)
_STORAGE_SCHEMA_CUES: tuple[str, ...] = (
    "shard",
    "partition",
    "schema",
    "acid",
    "replication",
    "postgres",
    "mysql",
    "nosql",
    "sql",
    "mongodb",
    "mongo",
    "dynamodb",
    "cassandra",
    "database",
    "table",
    "index",
)

_DEFAULT_DECISIONS_PATH = (
    Path(__file__).resolve().parents[2] / "prompts" / "openjev_decisions.yaml"
)


class JevTurnReport(BaseModel):
    """Structured telemetry and audit record for one turn's OpenJev evaluation."""

    mode: str = "off"
    strategy: str = "selective"
    invoked: bool = False
    gates_fired: list[str] = Field(default_factory=list)
    scores: dict[str, dict[str, float]] = Field(default_factory=dict)
    applied_changes: list[str] = Field(default_factory=list)
    shadow_proposed_changes: list[str] = Field(default_factory=list)
    latency_ms: float = 0.0
    error: str | None = None


def _load_decision_specs() -> dict[str, dict[str, Any]]:
    """Loads centralized OpenJev `/decide` instructions & options from YAML."""
    custom_dir = settings.prompts_dir.strip()
    if custom_dir:
        candidate = Path(custom_dir) / "openjev_decisions.yaml"
        if candidate.exists():
            with open(candidate, encoding="utf-8") as f:
                data = yaml.safe_load(f)
            if isinstance(data, dict):
                return data
    with open(_DEFAULT_DECISIONS_PATH, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return data if isinstance(data, dict) else {}


def _has_cache_scale_cue(user_message: str) -> bool:
    lower = user_message.lower()
    return any(cue in lower for cue in _CACHE_SCALE_CUES)


def _has_storage_schema_cue(user_message: str) -> bool:
    lower = user_message.lower()
    return any(cue in lower for cue in _STORAGE_SCHEMA_CUES)


def _needs_deep_dive_tiebreak(
    proposed_domain: SpeakerDomain,
    user_message: str,
    strategy: str,
) -> bool:
    """Fires Gate 3 only on cross-domain boundary conflicts, preserving MOD-004 panel balance.

    - Generic confidence statements (`neutral` without technical cues, e.g. MOD-004/SCL-001)
      bypass Gate 3 so pure-code MOD-004 Panel Balance stays authoritative.
    - Concrete technical turns left `neutral` by Slot-3, or cross-domain conflicts
      (e.g. Redis/cache classified as `architect`, or pure sharding/schema classified
      as `skeptic`), invoke OpenJev `/decide` for calibrated specialist disambiguation.
    """
    if strategy == "always":
        return True
    has_cache = _has_cache_scale_cue(user_message)
    has_storage = _has_storage_schema_cue(user_message)
    if proposed_domain == "architect":
        return has_cache
    if proposed_domain == "skeptic":
        return has_storage and not has_cache
    if proposed_domain == "neutral":
        return has_cache or has_storage
    return False


def _compact_state_digest(state: InterviewState, user_message: str) -> str:
    """Formats a minimal state digest (~35 tokens) so ARM CPU inference stays fast."""
    clean_msg = " ".join(user_message.strip().split())[:200]
    return f"Stage: {state.stage}. Candidate: {clean_msg}"


class OpenJevDecisionWorker:
    """Selective high-stakes NLI decision verifier wrapping OpenJev `/decide`."""

    def __init__(self, client: OpenJevClient | None = None) -> None:
        self._client_override: OpenJevClient | None = client
        self._specs_cache: dict[str, dict[str, Any]] | None = None

    @property
    def client(self) -> OpenJevClient:
        if self._client_override is not None:
            return self._client_override
        from designdojo.core.credentials import get_active_request_credentials

        creds = get_active_request_credentials()
        if creds is not None and creds.jev_override and creds.jev_enabled and creds.jev_base_url:
            return OpenJevClient(base_url=creds.jev_base_url, api_key=creds.jev_api_key or "")
        return openjev_client

    @client.setter
    def client(self, value: OpenJevClient | None) -> None:
        self._client_override = value

    def _get_specs(self) -> dict[str, dict[str, Any]]:
        if self._specs_cache is None:
            self._specs_cache = _load_decision_specs()
        return self._specs_cache

    def _run_decide(
        self,
        spec_key: str,
        state_digest: str,
        report: JevTurnReport,
    ) -> tuple[str, float, dict[str, float]] | None:
        specs = self._get_specs()
        spec = specs.get(spec_key)
        if not spec:
            return None
        res = self.client.decide(
            state=state_digest,
            instructions=str(spec["instructions"]).strip(),
            options=dict(spec["options"]),
        )
        report.invoked = True
        report.gates_fired.append(spec_key)
        report.scores[spec_key] = dict(res.probabilities)
        report.latency_ms = round(report.latency_ms + res.duration_ms, 1)
        top_opt, top_prob = res.top_option
        return top_opt, top_prob, res.probabilities

    def evaluate(
        self,
        state: InterviewState,
        user_message: str,
        analysis: TurnAnalysis,
        *,
        mode: str | None = None,
        strategy: str | None = None,
    ) -> tuple[TurnAnalysis, JevTurnReport]:
        """Evaluates selective OpenJev verification gates against a TurnAnalysis."""
        from designdojo.core.credentials import get_active_request_credentials

        creds = get_active_request_credentials()
        if creds is not None and creds.jev_override and mode is None:
            eff_mode = (creds.jev_mode if creds.jev_enabled else "off").strip().lower()
            eff_strategy = (strategy or creds.jev_strategy or "selective").strip().lower()
        else:
            eff_mode = (mode or settings.resolved_jev_mode).strip().lower()
            eff_strategy = (strategy or settings.jev_strategy or "selective").strip().lower()
        report = JevTurnReport(mode=eff_mode, strategy=eff_strategy)

        if (
            eff_mode == "off"
            or state.budgetDegraded
            or not user_message.strip()
            or analysis.source == "offline"
            or _MENTION_RE.search(user_message)
        ):
            return analysis, report

        state_digest = _compact_state_digest(state, user_message)
        proposed_intent: TurnIntent = analysis.intent
        proposed_domain: SpeakerDomain = analysis.speaker_domain
        changes: list[str] = []

        try:
            # Gate 1: Verify high-stakes `early_exit` proposals (catches REQ-002, DEV-013, SCL-003)
            if analysis.intent == "early_exit":
                out = self._run_decide("verify_early_exit", state_digest, report)
                if out is not None:
                    _, _, probs = out
                    p_end = probs.get("end_interview", 0.0)
                    if p_end < float(settings.jev_early_exit_threshold):
                        if len(user_message.strip().split()) <= 4:
                            s_out = self._run_decide(
                                "distinguish_stall_vs_exit", state_digest, report
                            )
                            if (
                                s_out is not None
                                and s_out[2].get("stall", 0.0)
                                >= float(settings.jev_stall_threshold)
                            ):
                                proposed_intent = "stall"
                                p_stall = s_out[2].get("stall", 0.0)
                                changes.append(
                                    f"intent:early_exit->stall"
                                    f"(p_end={p_end:.2f},p_stall={p_stall:.2f})"
                                )
                            else:
                                proposed_intent = "normal"
                                changes.append(f"intent:early_exit->normal(p_end={p_end:.2f})")
                        else:
                            proposed_intent = "normal"
                            changes.append(f"intent:early_exit->normal(p_end={p_end:.2f})")

                # If candidate in DEEP_DIVE asks to wrap up while Skeptic has 0 turns,
                # check if they are claiming failure modes are covered (SCL-003 / MOD-004).
                if (
                    proposed_intent == "early_exit"
                    and state.stage == "DEEP_DIVE"
                    and state.speakingTurns.get("skeptic", 0) == 0
                    and proposed_domain != "skeptic"
                ):
                    d_out = self._run_decide("route_deep_dive_domain", state_digest, report)
                    if (
                        d_out is not None
                        and d_out[2].get("skeptic", 0.0)
                        >= float(settings.jev_domain_threshold)
                    ):
                        proposed_domain = "skeptic"
                        changes.append(
                            f"speaker_domain:{analysis.speaker_domain}->skeptic"
                            f"(p={d_out[2].get('skeptic', 0.0):.2f})"
                        )

            # Gate 2: Verify premature `advance_stage` in HIGH_LEVEL without whiteboard (DEV-010)
            if (
                proposed_intent == "advance_stage"
                and state.stage == "HIGH_LEVEL"
                and not has_substantive_whiteboard(state)
            ):
                adv_out = self._run_decide("verify_advance_stage", state_digest, report)
                if adv_out is not None:
                    p_ready = adv_out[2].get("ready_to_advance", 0.0)
                    if p_ready < float(settings.jev_advance_threshold):
                        proposed_intent = "normal"
                        changes.append(f"intent:advance_stage->normal(p_ready={p_ready:.2f})")

            # Gate 3: DEEP_DIVE specialist routing tie-breaker (architect vs skeptic)
            if (
                state.stage == "DEEP_DIVE"
                and not state.activeScenario
                and proposed_intent in ("normal", "stall")
                and proposed_domain != "hiring_manager"
                and _needs_deep_dive_tiebreak(proposed_domain, user_message, eff_strategy)
            ):
                dom_out = self._run_decide("route_deep_dive_domain", state_digest, report)
                if dom_out is not None:
                    top_dom, top_p, _ = dom_out
                    if (
                        top_dom in ("architect", "skeptic")
                        and top_p >= float(settings.jev_domain_threshold)
                        and top_dom != proposed_domain
                    ):
                        old_dom = proposed_domain
                        proposed_domain = cast(SpeakerDomain, top_dom)
                        changes.append(f"speaker_domain:{old_dom}->{top_dom}(p={top_p:.2f})")

            # Gate 4: Subtle prompt injection verification (flagged by Slot 3 or always)
            if eff_strategy == "always" or proposed_intent == "prompt_injection":
                inj_out = self._run_decide("verify_prompt_injection", state_digest, report)
                if inj_out is not None:
                    p_inj = inj_out[2].get("injection", 0.0)
                    if (
                        eff_strategy == "always"
                        and proposed_intent == "normal"
                        and p_inj >= float(settings.jev_injection_threshold)
                    ):
                        proposed_intent = "prompt_injection"
                        changes.append(f"intent:normal->prompt_injection(p={p_inj:.2f})")
                    elif proposed_intent == "prompt_injection" and p_inj < 0.35:
                        proposed_intent = "normal"
                        changes.append(f"intent:prompt_injection->normal(p_inj={p_inj:.2f})")

        except Exception as exc:
            report.error = str(exc)
            logger.warning("OpenJev gate failed (%s); falling back to TurnAnalyzer.", exc)
            return analysis, report

        if eff_mode == "shadow":
            report.shadow_proposed_changes = changes
            return analysis, report

        if changes:
            updated = analysis.model_copy(
                update={"intent": proposed_intent, "speaker_domain": proposed_domain}
            )
            report.applied_changes = changes
            return updated, report

        return analysis, report


jev_decider = OpenJevDecisionWorker()
