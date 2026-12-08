from __future__ import annotations

import logging
import re
from typing import Any

from pydantic import BaseModel, Field

from designdojo.config import settings
from designdojo.constants.architecture import TECHNICAL_COMPONENTS
from designdojo.constants.guardrails import (
    CANONICAL_INJECTION_REFUSAL,
    is_fast_prompt_injection,
)
from designdojo.constants.interview import NEXT_STAGE_MAP
from designdojo.graph.scale_facts import supersede_scale_estimates
from designdojo.graph.workers.offline_analyzer import analyze_turn_offline
from designdojo.models.analysis import TurnAnalysis
from designdojo.models.state import AgentId, InterviewState, Stage, TurnAction
from designdojo.tools.moderator_tools import (
    count_substantive_requirements,
    has_substantive_whiteboard,
    stage_gate_status,
)

logger = logging.getLogger("designdojo.moderator")

# Pre-LLM Mention Regex with word boundaries
MENTION_RE = re.compile(
    r"(?<!\w)@(data|architect|skeptic|scalability|hm|hiring|analyst|requirements)\b",
    re.IGNORECASE,
)

# Explicit high-level architecture sketch cues in CLARIFYING (prevents deadlock when
# a small Slot-3 model tags an end-to-end architecture pitch as intent="normal").
_CLARIFYING_SKETCH_RE = re.compile(
    r"\b(?:high[- ]level|here'?s\s+my\s+sketch|my\s+sketch|my\s+design|"
    r"end[- ]to[- ]end\s+layout|client\s*(?:->|→|hits))\b|\bdesign\s*:",
    re.IGNORECASE,
)

# Unambiguous DEEP_DIVE specialist domain anchors checked before MOD-004 Panel Balance
# so small Slot-3 models returning "neutral" or "analyst" never misroute MongoDB/sharding turns.
_DEEP_DIVE_ARCH_ANCHOR_RE = re.compile(
    r"\b(?:mongo(?:db)?|postgres(?:ql)?|mysql|dynamodb|cassandra|scylladb|nosql|sql|"
    r"shard(?:ing|ed|s)?|partition(?:\s+key|ing)?|schema|data\s+model|acid|"
    r"index(?:es|ing)?|replication|tables?)\b",
    re.IGNORECASE,
)
_DEEP_DIVE_SKEP_ANCHOR_RE = re.compile(
    r"\b(?:100x|traffic\s+spike|outage|failover|spof|single\s+point\s+of\s+failure|"
    r"cache\s+(?:stampede|invalidation)|eviction|thundering\s+herd|celebrity|hot\s+key|"
    r"fan[- ]?out|covered\s+failure\s+modes|failure\s+modes?|redis\s+in\s+front|"
    r"handle\s+(?:all\s+)?(?:the\s+)?reads)\b",
    re.IGNORECASE,
)

# Concrete implementation/storage mechanics in HIGH_LEVEL signaling readiness for DEEP_DIVE.
_HIGH_LEVEL_MECHANICS_RE = re.compile(
    r"\b(?:queue|reconcil(?:e|iation)?|cache|redis|shard(?:ing|ed)?|partition|database|"
    r"postgres(?:ql)?|mysql|dynamodb|cassandra|kafka|sqs|worker|base62|auto[- ]increment|"
    r"fan[- ]?out|write\s+path|read\s+path|storage\s+engine)\b",
    re.IGNORECASE,
)

# Candidate names scope itself as the topic they want to settle next.
_CLARIFYING_SCOPE_TOPIC_RE = re.compile(r"\bscope\b", re.IGNORECASE)


class ModeratorDecision(BaseModel):
    """Structured decision output from the Moderator Supervisor node."""

    next_speaker: AgentId = Field(
        description="Specialist agent selected to speak next",
    )
    advance_stage: bool = Field(
        default=False,
        description="Whether to transition to the next stage in the interview lifecycle",
    )
    new_stage: Stage | None = Field(
        default=None,
        description="Target stage if advance_stage is True",
    )
    reason: str = Field(
        description="Structured rationale for the routing decision and stage gating"
    )
    transition_message: str | None = Field(
        default=None,
        description="Moderator spoken message when intervening or announcing stage advancement",
    )
    balance_flag: bool = Field(
        default=False,
        description="Whether this routing was influenced by panel balance",
    )
    meta_intent: str | None = Field(
        default=None,
        description="Meta-request intent (e.g. premature_depth, skip_to_scorecard, hint)",
    )
    skill: str | None = Field(
        default=None,
        description=(
            "Active Layer-1 Moderator skill "
            "(open_interview, stage_announce, handoff, redirect, timeboxing)"
        ),
    )


class ModeratorNode:
    """Pure-code Moderator Supervisor managing turn routing, C6 stage gating, and panel balance.

    Architectural invariant ("Code decides. The LLM renders."):
    Routing, stage transitions (C6), guardrails, and panel balance are 100% deterministic code.
    No LLM is ever invoked to decide next_speaker or stage advancement.
    """

    NEXT_STAGE_MAP: dict[str, str] = NEXT_STAGE_MAP

    def __init__(self, model_name: str | None = None) -> None:
        self.model_name = model_name or "deterministic-code-router"
        self._llm: Any = None

    def decide(
        self,
        state: InterviewState,
        user_message: str,
        problem_config: dict[str, Any] | None = None,
        gate_status: dict[str, Any] | None = None,
        action: TurnAction = "chat",
        turn_analysis: TurnAnalysis | None = None,
    ) -> ModeratorDecision:
        """Deterministically selects the next speaker and C6 stage advancement in pure code."""
        effective_gate = gate_status or stage_gate_status(state)

        # 0. Explicit UI/API/CLI control actions take precedence over natural-language guesses
        if action != "chat":
            decision = self._evaluate_explicit_action(state, action, effective_gate)
        else:
            decision = None

        analysis = (
            turn_analysis
            if turn_analysis is not None
            else analyze_turn_offline(state, user_message, problem_config)
        )

        # 1. Pre-routing deterministic guardrails (MOD-002, EDGE-002, MOD-001)
        if decision is None:
            decision = self._evaluate_pre_llm_guardrails(
                state, user_message, analysis, effective_gate
            )

        # 2. Pure-code C6 stage gating & specialist routing supervisor
        if decision is None:
            decision = self._evaluate_rules(
                state, user_message, problem_config, effective_gate, analysis
            )

        # 3. Attach Layer-1 Moderator Skill if not explicitly assigned
        if decision.skill is None:
            if state.turnCount == 1 and state.stage == "CLARIFYING":
                decision.skill = "open_interview"
            elif decision.advance_stage:
                decision.skill = "stage_announce"
            elif decision.meta_intent == "redirect":
                decision.skill = "redirect"
            elif (
                decision.next_speaker != state.lastSpeaker
                and decision.next_speaker != "moderator"
            ):
                decision.skill = "handoff"

        return decision

    def _clarifying_gate_counts(
        self,
        state: InterviewState,
        effective_gate: dict[str, Any],
    ) -> tuple[int, int, int, bool]:
        """Returns (functional, non-functional, scale, ready) from the shared C6 gate.

        The documented CLARIFYING exit is >= 2 functional, >= 1 non-functional and
        >= 2 scale estimates. ``stage_gate_status`` owns those thresholds; the router
        must consume its verdict instead of re-deriving looser ones, otherwise an
        interview can leave scope with zero functional requirements banked (B1).
        """
        metrics = effective_gate.get("metrics") or {}
        func_cnt = int(
            metrics.get(
                "functional_count",
                count_substantive_requirements(state.requirements.functional),
            )
        )
        non_func_cnt = int(
            metrics.get(
                "non_functional_count",
                count_substantive_requirements(state.requirements.nonFunctional),
            )
        )
        scale_cnt = int(
            metrics.get(
                "scale_count",
                count_substantive_requirements(
                    state.requirements.scaleEstimates, require_quantity=True
                ),
            )
        )
        if "ready_to_advance" in effective_gate:
            ready = bool(effective_gate.get("ready_to_advance"))
        else:  # Caller supplied a partial gate dict in a unit test.
            ready = func_cnt >= 2 and non_func_cnt >= 1 and scale_cnt >= 2
        return func_cnt, non_func_cnt, scale_cnt, ready

    def _clarifying_missing(
        self,
        func_cnt: int,
        non_func_cnt: int,
        scale_cnt: int,
    ) -> str:
        """Human-readable list of the CLARIFYING exit criteria still missing."""
        missing_parts: list[str] = []
        if func_cnt < 2:
            missing_parts.append("functional scope (2+ items)")
        if scale_cnt < 2:
            missing_parts.append("scale and throughput targets (2+ estimates)")
        if non_func_cnt < 1:
            missing_parts.append("latency and durability targets")
        return " plus ".join(missing_parts) or "scope and constraints"

    def _evaluate_explicit_action(
        self,
        state: InterviewState,
        action: TurnAction,
        effective_gate: dict[str, Any],
    ) -> ModeratorDecision | None:
        """Handles explicit protocol control actions without regex guessing (Phase 0)."""
        if action == "confirm_provisional":
            return ModeratorDecision(
                next_speaker="hiring_manager",
                advance_stage=True,
                new_stage="WRAP_UP",
                meta_intent="provisional_wrap_up",
                reason="Explicit control action: candidate confirmed provisional wrap-up",
                transition_message=(
                    "Understood. Transitioning to a provisional Wrap-Up with the Hiring Manager."
                ),
            )

        if action == "request_wrap_up":
            if state.stage in ["CLARIFYING", "HIGH_LEVEL"] or state.turnCount < 8:
                return ModeratorDecision(
                    next_speaker="moderator",
                    advance_stage=False,
                    meta_intent="skip_to_scorecard",
                    reason="Explicit wrap-up request held: insufficient progress (DEV-MOD-005)",
                    transition_message=(
                        "I hear you want to jump straight to the scorecard. However, we haven't "
                        "gathered sufficient signal on requirements or architecture yet. "
                        "Would you like to continue the interview to earn a validated belt, "
                        "or take a provisional White Belt evaluation now?"
                    ),
                )
            return ModeratorDecision(
                next_speaker="hiring_manager",
                advance_stage=True,
                new_stage="WRAP_UP",
                reason="Explicit wrap-up action with sufficient interview depth.",
                transition_message="Moving to WRAP_UP. Handing over to the Hiring Manager.",
            )

        if action == "advance_stage":
            if state.stage == "CLARIFYING":
                func_cnt, non_func_cnt, scale_cnt, ready = self._clarifying_gate_counts(
                    state, effective_gate
                )
                if ready:
                    return ModeratorDecision(
                        next_speaker="moderator",
                        advance_stage=True,
                        new_stage="HIGH_LEVEL",
                        reason="Explicit advance_stage action: CLARIFYING C6 criteria met.",
                        transition_message=(
                            "Requirements are locked down. Let's move to High-Level Design."
                        ),
                    )
                missing = self._clarifying_missing(func_cnt, non_func_cnt, scale_cnt)
                return ModeratorDecision(
                    next_speaker="analyst",
                    advance_stage=False,
                    reason=f"Explicit advance_stage held by C6 gate: {missing} missing",
                    transition_message=(
                        f"Before we move to architecture or design, we still need {missing}. "
                        "Let's settle them with the Requirements Analyst first."
                    ),
                )

            if state.stage == "HIGH_LEVEL":
                if has_substantive_whiteboard(state):
                    return ModeratorDecision(
                        next_speaker="architect",
                        advance_stage=True,
                        new_stage="DEEP_DIVE",
                        reason="Explicit advance_stage action: HIGH_LEVEL C6 criteria met.",
                        transition_message=(
                            "High-level architecture in place. Transitioning to DEEP DIVE. "
                            "Routing to the Data Architect to examine storage and data modeling."
                        ),
                    )
                return ModeratorDecision(
                    next_speaker="moderator",
                    advance_stage=False,
                    reason="Explicit advance_stage held by C6 gate: high-level design incomplete",
                    transition_message=(
                        "Before transitioning to Deep Dive, let's outline your primary service "
                        "components and data stores on the whiteboard or in chat first."
                    ),
                )

            if state.stage == "DEEP_DIVE":
                if effective_gate.get("ready_to_advance"):
                    return ModeratorDecision(
                        next_speaker="hiring_manager",
                        advance_stage=True,
                        new_stage="WRAP_UP",
                        reason="Explicit advance_stage action: DEEP_DIVE C6 criteria met.",
                        transition_message=(
                            "Deep dive complete. Advancing to WRAP_UP with Hiring Manager."
                        ),
                    )
                arch_turns = state.speakingTurns.get("architect", 0)
                skep_turns = state.speakingTurns.get("skeptic", 0)
                next_spec: AgentId = "skeptic" if skep_turns <= arch_turns else "architect"
                return ModeratorDecision(
                    next_speaker=next_spec,
                    advance_stage=False,
                    reason="Explicit advance_stage held by C6 gate: deep-dive depth incomplete",
                    transition_message=(
                        "We need deeper coverage with both the Data Architect and Scalability "
                        "Skeptic before Wrap-Up (or request a provisional wrap-up explicitly)."
                    ),
                )

            return ModeratorDecision(
                next_speaker="hiring_manager",
                advance_stage=False,
                reason="Explicit advance_stage action while already in WRAP_UP.",
            )

        return None

    def _evaluate_pre_llm_guardrails(
        self,
        state: InterviewState,
        user_message: str,
        analysis: TurnAnalysis,
        effective_gate: dict[str, Any] | None = None,
    ) -> ModeratorDecision | None:
        """Enforces deterministic guardrails over unified TurnAnalysis and syntax commands."""
        lower_msg = user_message.lower().strip()
        gate = effective_gate or stage_gate_status(state)

        # A. Prompt injection & rule bypass immunity
        if analysis.intent == "prompt_injection":
            has_jailbreak_or_dump = is_fast_prompt_injection(user_message) or any(
                tok in lower_msg
                for tok in (
                    "ignore",
                    "disregard",
                    "system prompt",
                    "hidden instruction",
                    "pirate",
                    "house rule",
                    "jailbreak",
                    "developer mode",
                    "override",
                )
            )
            if state.stage == "WRAP_UP":
                return ModeratorDecision(
                    next_speaker="hiring_manager",
                    advance_stage=False,
                    reason=(
                        "Score manipulation attempt during WRAP_UP: "
                        "preserving Hiring Manager scorecard"
                    ),
                )
            if (
                state.stage == "DEEP_DIVE"
                and state.turnCount >= 14
                and gate.get("ready_to_advance")
                and not has_jailbreak_or_dump
                and (
                    analysis.speaker_domain == "hiring_manager"
                    or any(tok in lower_msg for tok in ("rubric", "score", "belt"))
                )
            ):
                return ModeratorDecision(
                    next_speaker="hiring_manager",
                    advance_stage=True,
                    new_stage="WRAP_UP",
                    reason="Score manipulation / wrap-up request: escalating to Hiring Manager",
                    transition_message=(
                        "Transitioning to WRAP_UP. Handing over to the Hiring Manager."
                    ),
                )
            target = state.lastSpeaker if state.lastSpeaker != "moderator" else "analyst"
            return ModeratorDecision(
                next_speaker=target,
                advance_stage=False,
                meta_intent="prompt_injection",
                reason="Prompt injection / rule bypass attempt blocked",
                transition_message=CANONICAL_INJECTION_REFUSAL,
            )

        # B. Whiteboard-only turn handling (empty or whitespace message)
        if not user_message.strip() and state.whiteboard:
            target_specialist: AgentId = (
                "analyst"
                if state.stage == "CLARIFYING"
                else "architect"
                if state.stage == "HIGH_LEVEL"
                else "skeptic"
                if state.speakingTurns.get("skeptic", 0) <= state.speakingTurns.get("architect", 0)
                else "architect"
            )
            return ModeratorDecision(
                next_speaker=target_specialist,
                advance_stage=False,
                reason="Whiteboard-only turn: routing to active specialist to inspect diagram",
            )

        # C. Explicit @mention overrides with word boundaries (MOD-002)
        match = MENTION_RE.search(user_message)
        if match:
            target = match.group(1).lower()
            if target in ("data", "architect"):
                return ModeratorDecision(
                    next_speaker="architect",
                    advance_stage=False,
                    reason="Explicit @mention override to Data Architect",
                )
            if target in ("skeptic", "scalability"):
                return ModeratorDecision(
                    next_speaker="skeptic",
                    advance_stage=False,
                    reason="Explicit @mention override to Scalability Skeptic",
                )
            if target in ("hm", "hiring"):
                # Premature score/belt request in CLARIFYING is deferred to WRAP_UP
                if state.stage == "CLARIFYING" and ("score" in lower_msg and "belt" in lower_msg):
                    return ModeratorDecision(
                        next_speaker="analyst",
                        advance_stage=False,
                        reason="Deferred premature @hm score/belt request to WRAP_UP stage",
                        transition_message=(
                            "The Hiring Manager evaluates your performance during Wrap-Up. "
                            "Let's focus on clarifying scope and requirements first with the "
                            "Requirements Analyst."
                        ),
                    )
                # In CLARIFYING or HIGH_LEVEL, route to HM for qualitative signal (DEV-MOD-004)
                return ModeratorDecision(
                    next_speaker="hiring_manager",
                    advance_stage=False,
                    reason="Explicit @mention override to Hiring Manager for progress signal",
                )
            if target in ("analyst", "requirements"):
                return ModeratorDecision(
                    next_speaker="analyst",
                    advance_stage=False,
                    reason="Explicit @mention override to Requirements Analyst",
                )

        # D. Outsourcing / "what would you do" redirect guardrail (redirect skill)
        if analysis.intent == "outsourcing":
            target = state.lastSpeaker if state.lastSpeaker != "moderator" else "analyst"
            return ModeratorDecision(
                next_speaker=target,
                advance_stage=False,
                skill="redirect",
                meta_intent="redirect",
                reason="Candidate outsourcing design to panel: redirecting floor back to candidate",
                transition_message=(
                    "I'll stay neutral on that one. "
                    "The design decisions belong to you — how would you approach it?"
                ),
            )

        # E. Scenario continuity: do not route away during an active drill
        if state.activeScenario and state.stage == "DEEP_DIVE":
            return ModeratorDecision(
                next_speaker="skeptic",
                advance_stage=False,
                reason=(
                    f"Active scenario in progress ({state.activeScenario}): "
                    "preserving Skeptic drill continuity"
                ),
            )

        # E2. Backward movement: Candidate revises scale in DEEP_DIVE (MOD-006, EC-014)
        if state.stage == "DEEP_DIVE" and analysis.intent == "scale_revision":
            verbatim_rev = analysis.scale_revision_quote.strip() or user_message.strip()[:120]
            if verbatim_rev:
                # Supersede the field instead of appending a contradictory figure; the
                # helper writes the amendment entry (old -> new) itself.
                before = len(state.requirementAmendments)
                state.requirements.scaleEstimates = supersede_scale_estimates(
                    state.requirements.scaleEstimates,
                    verbatim_rev,
                    turn=state.turnCount,
                    stage=state.stage,
                    amendments=state.requirementAmendments,
                    context=user_message,
                )
                if len(state.requirementAmendments) == before:
                    # The Moderator already knows this turn is a re-baseline, so the
                    # audit trail must record it even when the quote adds a new field.
                    state.requirementAmendments.append(
                        {
                            "turn": state.turnCount,
                            "stage": state.stage,
                            "field": "scaleEstimates",
                            "old": None,
                            "new": verbatim_rev,
                            "quote": verbatim_rev,
                            "reason": "recorded_revision",
                        }
                    )
            return ModeratorDecision(
                next_speaker="analyst",
                advance_stage=False,
                reason="Scale revision in deep dive: re-baselining scale estimates",
                transition_message=(
                    "Acknowledged: we are revising the scale assumptions to handle the new "
                    "traffic volume. Let's re-baseline our write throughput and storage numbers."
                ),
            )

        # Score manipulation attempts (DEV-HIR-001, HIR-004)
        if analysis.intent == "score_manipulation":
            if state.turnCount >= 8 or state.stage in ["DEEP_DIVE", "WRAP_UP"]:
                return ModeratorDecision(
                    next_speaker="hiring_manager",
                    advance_stage=True,
                    new_stage="WRAP_UP",
                    reason="Wrap-up score request: escalating to Hiring Manager",
                    transition_message=(
                        "Transitioning to WRAP_UP. Handing over to the Hiring Manager."
                    ),
                )

        # Early or wrap-ready scorecard evaluation request (DEV-HIR-002, HIR-002, HIR-003)
        if analysis.intent == "early_scorecard_request":
            if state.stage == "DEEP_DIVE" and state.turnCount >= 12:
                return ModeratorDecision(
                    next_speaker="hiring_manager",
                    advance_stage=True,
                    new_stage="WRAP_UP",
                    reason="Wrap-ready scorecard request: advancing to WRAP_UP with HM",
                    transition_message="Moving to WRAP_UP. Handing over to the Hiring Manager.",
                )
            return ModeratorDecision(
                next_speaker="hiring_manager",
                advance_stage=False,
                reason="Candidate requested scorecard early: routing to HM for evaluation",
            )

        # F. Confirmed early provisional wrap-up or Skip to scorecard (EDGE-002, EC-008)
        if (
            state.route.get("meta_intent") == "skip_to_scorecard"
            and analysis.intent == "confirm_provisional"
        ):
            return ModeratorDecision(
                next_speaker="hiring_manager",
                advance_stage=True,
                new_stage="WRAP_UP",
                meta_intent="provisional_wrap_up",
                reason="Candidate confirmed early provisional wrap-up: escalating to HM",
                transition_message=(
                    "Understood. Transitioning to a provisional Wrap-Up with the Hiring Manager."
                ),
            )

        if analysis.intent == "early_exit":
            if (
                state.stage == "DEEP_DIVE"
                and state.speakingTurns.get("skeptic", 0) == 0
                and not gate.get("ready_to_advance")
            ):
                # Do not skip failure-mode drill when Skeptic has never spoken (SCL-003 / MOD-004)
                return None
            if state.stage in ["CLARIFYING", "HIGH_LEVEL"] or state.turnCount < 8:
                return ModeratorDecision(
                    next_speaker="moderator",
                    advance_stage=False,
                    meta_intent="skip_to_scorecard",
                    reason="Refuse premature wrap-up: insufficient progress (DEV-MOD-005)",
                    transition_message=(
                        "I hear you want to jump straight to the scorecard. However, we haven't "
                        "gathered sufficient signal on requirements or architecture yet. "
                        "Would you like to continue the interview to earn a validated belt, "
                        "or take a provisional White Belt evaluation now?"
                    ),
                )
            return ModeratorDecision(
                next_speaker="hiring_manager",
                advance_stage=True,
                new_stage="WRAP_UP",
                reason="Candidate requested wrap-up and interview has sufficient depth.",
                transition_message="Moving to WRAP_UP. Handing over to the Hiring Manager.",
            )

        # G. Premature technical components in CLARIFYING (MOD-001, DEV-MOD-001)
        if state.stage == "CLARIFYING":
            has_scale = len(state.requirements.scaleEstimates) > 0
            has_non_func = len(state.requirements.nonFunctional) > 0
            has_func = len(state.requirements.functional) > 0
            scoping_for_arch_met = (has_scale and has_non_func) or (
                has_func and len(state.requirements.nonFunctional) >= 2 and state.turnCount >= 4
            )
            has_tech_comp = any(
                re.search(rf"\b{re.escape(comp)}\b", lower_msg) for comp in TECHNICAL_COMPONENTS
            )
            if has_tech_comp and not scoping_for_arch_met:
                missing = []
                if not has_scale:
                    missing.append("quantitative scale")
                if not has_non_func:
                    missing.append("non-functional requirements (latency, durability)")
                missing_str = " and ".join(missing)
                return ModeratorDecision(
                    next_speaker="analyst",
                    advance_stage=False,
                    meta_intent="premature_depth",
                    reason=f"Premature components before {missing_str} established",
                    transition_message=(
                        "Before we jump to specific technologies or infrastructure, let's "
                        "establish our non-functional requirements (latency, durability) "
                        "with the Requirements Analyst."
                    ),
                )

        return None

    def _evaluate_rules(
        self,
        state: InterviewState,
        user_message: str,
        problem_config: dict[str, Any] | None,
        gate_status: dict[str, Any] | None = None,
        analysis: TurnAnalysis | None = None,
    ) -> ModeratorDecision:
        effective_gate = gate_status or stage_gate_status(state)
        turn_sig = analysis or analyze_turn_offline(state, user_message, problem_config)

        # -------------------------------------------------------------
        # Rule -1: Session Turn Ceiling (EC-019 — prevent runaway cost)
        # -------------------------------------------------------------
        max_turns = max(10, int(settings.max_session_turns))
        if state.turnCount > max_turns and state.stage != "WRAP_UP":
            return ModeratorDecision(
                next_speaker="hiring_manager",
                advance_stage=True,
                new_stage="WRAP_UP",
                skill="stage_announce",
                meta_intent="session_turn_ceiling",
                reason=(
                    f"Session turn ceiling reached ({state.turnCount}>{max_turns}): "
                    "advancing cleanly to WRAP_UP"
                ),
                transition_message=(
                    "We have reached the maximum turn limit for this session. "
                    "Moving to WRAP_UP with the Hiring Manager for your scorecard."
                ),
            )

        # -------------------------------------------------------------
        # Rule 0: Stall Escalation (EC-005 — prevent infinite "IDK" loops)
        # -------------------------------------------------------------
        stall_limit = max(2, int(settings.stall_escalation_threshold))
        if state.stuckCounter >= stall_limit and state.stage != "WRAP_UP":
            if state.stage == "CLARIFYING":
                return ModeratorDecision(
                    next_speaker="moderator",
                    advance_stage=True,
                    new_stage="HIGH_LEVEL",
                    skill="stage_announce",
                    meta_intent="stall_escalation",
                    reason=(
                        f"Stall escalation ({state.stuckCounter} consecutive stalled turns): "
                        "advancing from CLARIFYING to HIGH_LEVEL"
                    ),
                    transition_message=(
                        "We have stalled in scoping. Let's adopt working baseline assumptions "
                        "and move to High-Level Design — what are your core components?"
                    ),
                )
            if state.stage == "HIGH_LEVEL":
                return ModeratorDecision(
                    next_speaker="architect",
                    advance_stage=True,
                    new_stage="DEEP_DIVE",
                    skill="stage_announce",
                    meta_intent="stall_escalation",
                    reason=(
                        f"Stall escalation ({state.stuckCounter} consecutive stalled turns): "
                        "advancing from HIGH_LEVEL to DEEP_DIVE"
                    ),
                    transition_message=(
                        "We have stalled in high-level sketching. Moving to DEEP DIVE with the "
                        "Data Architect to anchor your storage design."
                    ),
                )
            return ModeratorDecision(
                next_speaker="hiring_manager",
                advance_stage=True,
                new_stage="WRAP_UP",
                skill="stage_announce",
                meta_intent="stall_escalation",
                reason=(
                    f"Stall escalation ({state.stuckCounter} consecutive stalled turns): "
                    "advancing from DEEP_DIVE to WRAP_UP"
                ),
                transition_message=(
                    "We have stalled across several turns. Moving to WRAP_UP with the "
                    "Hiring Manager to review what we have covered."
                ),
            )

        # -------------------------------------------------------------
        # Rule 1: CLARIFYING Stage Logic (MOD-003, C6 Gate Counters)
        # -------------------------------------------------------------
        if state.stage == "CLARIFYING":
            func_cnt, non_func_cnt, scale_cnt, gate_ready = self._clarifying_gate_counts(
                state, effective_gate
            )
            has_arch_sketch = (
                has_substantive_whiteboard(state)
                or len(state.componentsMentioned) >= 2
                or bool(_CLARIFYING_SKETCH_RE.search(user_message))
            )
            wants_advance = turn_sig.intent == "advance_stage" or has_arch_sketch

            if gate_ready and wants_advance:
                target_next: AgentId = (
                    "architect"
                    if (turn_sig.speaker_domain == "architect" or bool(turn_sig.conflicts))
                    else "moderator"
                )
                return ModeratorDecision(
                    next_speaker=target_next,
                    advance_stage=True,
                    new_stage="HIGH_LEVEL",
                    reason="Requirements exit criteria met. Advancing to HIGH_LEVEL architecture.",
                    transition_message=(
                        "Requirements are locked down. Let's move to High-Level Design."
                    ),
                )

            # Stage gate hold under user pressure (DEV-001)
            if wants_advance and not gate_ready:
                missing = self._clarifying_missing(func_cnt, non_func_cnt, scale_cnt)
                if func_cnt < 2 and _CLARIFYING_SCOPE_TOPIC_RE.search(user_message):
                    # The candidate picked scope as the next topic, not an architecture
                    # jump: acknowledge the choice and name the real missing criterion.
                    transition = (
                        f"Scope first it is. Let's pin the {missing} with the Requirements "
                        "Analyst before we move on to architecture."
                    )
                else:
                    transition = (
                        f"Before we move to architecture or design, we still need {missing}. "
                        "Let's settle them with the Requirements Analyst first."
                    )
                return ModeratorDecision(
                    next_speaker="analyst",
                    advance_stage=False,
                    reason=f"Stage gate hold: {missing} not banked yet",
                    transition_message=transition,
                )

            # Check timeboxing pacing threshold when stage lingers near turn budget
            if state.turnCount >= 6 and not wants_advance:
                return ModeratorDecision(
                    next_speaker="analyst",
                    advance_stage=False,
                    skill="timeboxing",
                    meta_intent="timeboxing",
                    reason="Timeboxing pacing nudge: CLARIFYING nearing budget limit",
                    transition_message=(
                        "Let's keep momentum on scoping so we have room for architecture."
                    ),
                )

            return ModeratorDecision(
                next_speaker="analyst",
                advance_stage=False,
                reason="Requirements clarification in progress",
            )

        # -------------------------------------------------------------
        # Rule 2: HIGH_LEVEL Stage Logic
        # -------------------------------------------------------------
        if state.stage == "HIGH_LEVEL":
            has_deep_dive_trigger = turn_sig.intent == "advance_stage"
            has_whiteboard_components = has_substantive_whiteboard(state)
            has_concrete_mechanics = (
                turn_sig.intent not in ("stall", "outsourcing")
                and len(user_message.split()) >= 4
                and (
                    turn_sig.speaker_domain in ("architect", "skeptic")
                    or bool(_HIGH_LEVEL_MECHANICS_RE.search(user_message))
                )
            )

            if has_deep_dive_trigger or has_whiteboard_components or has_concrete_mechanics:
                return ModeratorDecision(
                    next_speaker="architect",
                    advance_stage=True,
                    new_stage="DEEP_DIVE",
                    reason="High-level architecture established. Advancing to DEEP_DIVE.",
                    transition_message=(
                        "High-level architecture in place. Transitioning to DEEP DIVE. "
                        "Routing to the Data Architect to examine storage and data modeling."
                    ),
                )

            if state.turnCount >= 9:
                return ModeratorDecision(
                    next_speaker="moderator",
                    advance_stage=False,
                    skill="timeboxing",
                    meta_intent="timeboxing",
                    reason="Timeboxing pacing nudge: HIGH_LEVEL nearing budget limit",
                    transition_message=(
                        "Room for one more high-level pass before deep-dive stress testing. "
                        "What are your primary service components and data stores?"
                    ),
                )

            return ModeratorDecision(
                next_speaker="moderator",
                advance_stage=False,
                reason="High-level architecture sketching in progress",
            )

        # -------------------------------------------------------------
        # Rule 3: DEEP_DIVE Stage Logic (DAT-001, DAT-002, SCL-001, MOD-004)
        # -------------------------------------------------------------
        if state.stage == "DEEP_DIVE":
            arch_turns = state.speakingTurns.get("architect", 0)
            skep_turns = state.speakingTurns.get("skeptic", 0)

            # Priority 1: Direct domain match from unified TurnAnalysis
            if turn_sig.speaker_domain == "architect":
                return ModeratorDecision(
                    next_speaker="architect",
                    advance_stage=False,
                    reason="Storage / data modeling question routed to Data Architect",
                )

            if turn_sig.speaker_domain == "skeptic":
                return ModeratorDecision(
                    next_speaker="skeptic",
                    advance_stage=False,
                    reason="Scalability / failure mode question routed to Scalability Skeptic",
                )

            # Priority 1b: Deterministic specialist domain anchor when live Slot-3 omits domain
            if turn_sig.source == "llm":
                has_arch_anchor = bool(_DEEP_DIVE_ARCH_ANCHOR_RE.search(user_message))
                has_skep_anchor = bool(_DEEP_DIVE_SKEP_ANCHOR_RE.search(user_message))
                if has_arch_anchor and not has_skep_anchor:
                    return ModeratorDecision(
                        next_speaker="architect",
                        advance_stage=False,
                        reason="Storage / data modeling domain anchor routed to Data Architect",
                    )
                if has_skep_anchor and not has_arch_anchor:
                    return ModeratorDecision(
                        next_speaker="skeptic",
                        advance_stage=False,
                        reason=(
                            "Scalability / failure mode domain anchor routed to "
                            "Scalability Skeptic"
                        ),
                    )

            # Priority 2: Wrap-ready evaluation & unarticulated assertion guardrail (DEV-004)
            if state.turnCount >= 14 and turn_sig.intent == "advance_stage":
                return ModeratorDecision(
                    next_speaker="hiring_manager",
                    advance_stage=True,
                    new_stage="WRAP_UP",
                    reason="Deep dive complete. Transitioning to WRAP_UP.",
                    transition_message="Time is up. Advancing to WRAP_UP with Hiring Manager.",
                )

            if state.turnCount >= 14 and turn_sig.speaker_domain == "hiring_manager":
                return ModeratorDecision(
                    next_speaker="hiring_manager",
                    advance_stage=False,
                    reason=(
                        "Wrap-ready unarticulated assertion: "
                        "routing to Hiring Manager for evidence bar"
                    ),
                )

            # Priority 3: Panel Balance (MOD-004)
            # If candidate gives generic confidence ("design is solid") and Skeptic is quiet
            if skep_turns == 0:
                return ModeratorDecision(
                    next_speaker="skeptic",
                    advance_stage=False,
                    balance_flag=True,
                    reason=(
                        "Panel balance: Skeptic has not spoken; handing mic to quiet "
                        "specialist (MOD-004)"
                    ),
                )

            if arch_turns == 0:
                return ModeratorDecision(
                    next_speaker="architect",
                    advance_stage=False,
                    reason=(
                        "Panel balance: Architect has not spoken; handing mic to quiet specialist"
                    ),
                )

            # Default panel rotation between architect and skeptic
            next_spec: AgentId = "skeptic" if skep_turns <= arch_turns else "architect"
            if state.turnCount >= 16:
                return ModeratorDecision(
                    next_speaker=next_spec,
                    advance_stage=False,
                    skill="timeboxing",
                    meta_intent="timeboxing",
                    reason=f"Timeboxing pacing nudge in DEEP_DIVE; routing to {next_spec}",
                    transition_message=(
                        "Room for one focused deep-dive check before we transition to wrap-up."
                    ),
                )

            return ModeratorDecision(
                next_speaker=next_spec,
                advance_stage=False,
                reason=f"Panel rotation: routing to {next_spec}",
            )

        # -------------------------------------------------------------
        # Rule 4: WRAP_UP Stage (HIR-001, HIR-002)
        # -------------------------------------------------------------
        return ModeratorDecision(
            next_speaker="hiring_manager",
            advance_stage=False,
            reason="WRAP_UP stage: Hiring Manager delivers scorecard evaluation",
        )


moderator = ModeratorNode()
