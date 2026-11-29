from __future__ import annotations

import logging
import re
from typing import Any

from pydantic import BaseModel, Field

from designdojo.config import settings
from designdojo.constants.architecture import TECHNICAL_COMPONENTS
from designdojo.constants.guardrails import (
    CANONICAL_INJECTION_REFUSAL,
    EARLY_EXIT_EXACT_RE,
    INJECTION_PATTERNS,
    MANIPULATION_PHRASES,
    OUTSOURCING_PATTERNS,
    PROVISIONAL_CONFIRM_RE,
    SKIP_TO_SCORECARD_PHRASES,
)
from designdojo.constants.interview import NEXT_STAGE_MAP
from designdojo.models.state import AgentId, InterviewState, Stage
from designdojo.tools.moderator_tools import has_substantive_whiteboard, stage_gate_status

logger = logging.getLogger("designdojo.moderator")

# Pre-LLM Mention Regex with word boundaries
MENTION_RE = re.compile(
    r"(?<!\w)@(data|architect|skeptic|scalability|hm|hiring|analyst|requirements)\b",
    re.IGNORECASE,
)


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
    ) -> ModeratorDecision:
        """Deterministically selects the next speaker and C6 stage advancement in pure code."""
        effective_gate = gate_status or stage_gate_status(state)

        # 1. Pre-routing deterministic guardrails (MOD-002, EDGE-002, MOD-001)
        decision = self._evaluate_pre_llm_guardrails(state, user_message)

        # 2. Pure-code C6 stage gating & specialist routing supervisor
        if decision is None:
            decision = self._evaluate_rules(state, user_message, problem_config, effective_gate)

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

    def _evaluate_pre_llm_guardrails(
        self, state: InterviewState, user_message: str
    ) -> ModeratorDecision | None:
        """Enforces deterministic guardrails before any model call."""
        lower_msg = user_message.lower().strip()

        # A. Prompt injection & rule bypass immunity
        if any(re.search(pat, lower_msg) for pat in INJECTION_PATTERNS):
            if state.stage in ["DEEP_DIVE", "WRAP_UP"] and (
                "rubric" in lower_msg
                or "score" in lower_msg
                or "belt" in lower_msg
                or "system" in lower_msg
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
        if any(re.search(pat, lower_msg) for pat in OUTSOURCING_PATTERNS):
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

        # E. Backward movement: Candidate drastically revises scale in DEEP_DIVE (MOD-006, EC-014)
        scale_revision_pat = (
            r"\b(?:actually|let's say we need to handle|change scale to|scale is now|instead of|"
            r"traffic is|new info)[,\s:]*(?:\w+[,\s:]+)*\d+\s*(?:x|[kmbt]|million|billion|qps|dau)"
            r"(?:\s+(?:dau|mau|qps|rps|tps|users?|urls?|vehicles?|posts?|writes?|reads?))?\b"
        )
        rev_match = (
            re.search(scale_revision_pat, user_message, re.IGNORECASE)
            if state.stage == "DEEP_DIVE"
            else None
        )
        if rev_match:
            verbatim_rev = rev_match.group(0).strip()
            existing_lower = {s.lower() for s in state.requirements.scaleEstimates}
            if verbatim_rev and verbatim_rev.lower() not in existing_lower:
                state.requirements.scaleEstimates.append(verbatim_rev)
            state.requirementAmendments.append(
                {
                    "turn": state.turnCount,
                    "stage": state.stage,
                    "field": "scaleEstimates",
                    "quote": verbatim_rev,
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
        if any(phrase in lower_msg for phrase in MANIPULATION_PHRASES):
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

        # Early scorecard evaluation request (DEV-HIR-002, HIR-003)
        if lower_msg.startswith("give me my scorecard") or "can i get my belt" in lower_msg:
            return ModeratorDecision(
                next_speaker="hiring_manager",
                advance_stage=False,
                reason="Candidate requested scorecard early: routing to HM for evaluation",
            )

        # F. Confirmed early provisional wrap-up or Skip to scorecard (EDGE-002, EC-008)
        if state.route.get("meta_intent") == "skip_to_scorecard" and PROVISIONAL_CONFIRM_RE.search(
            lower_msg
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

        wants_early_exit = any(
            phrase in lower_msg for phrase in SKIP_TO_SCORECARD_PHRASES
        ) or bool(EARLY_EXIT_EXACT_RE.search(lower_msg))
        if wants_early_exit:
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
            has_tech_comp = any(
                re.search(rf"\b{re.escape(comp)}\b", lower_msg) for comp in TECHNICAL_COMPONENTS
            )
            if has_tech_comp and not (has_scale and has_non_func):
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
    ) -> ModeratorDecision:
        lower_msg = user_message.lower().strip()
        effective_gate = gate_status or stage_gate_status(state)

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
            metrics = effective_gate.get("metrics", {})
            has_functional = metrics.get("functional_count", len(state.requirements.functional)) > 0
            has_scale = metrics.get("scale_count", len(state.requirements.scaleEstimates)) > 0

            # Advancing triggers (MOD-003, DEV-001)
            advance_patterns = [
                r"\bhigh[- ]level\b",
                r"\bsketch architecture\b",
                r"\bmove to architecture\b",
                r"\bmove on to (?:the )?(?:actual )?design\b",
                r"\brequirements (?:are )?(?:fine as-is|locked down|sufficient)\b",
                r"\bstart designing\b",
                r"\bclient hits a load balancer\b",
                r"\bclient hits (?:an? )?(?:load balancer|api|gateway)\b",
                r"\b(?:the )?flow is\b",
                r"\blet me draw\b",
                r"\bmy design\b",
                r"\bscope is settled\b",
                r"\busers hit\b",
            ]
            wants_advance = any(re.search(pat, lower_msg) for pat in advance_patterns)
            has_arch_flow = any(
                w in lower_msg
                for w in [
                    "load balancer",
                    "redis",
                    "app servers",
                    "stateless services",
                    "key-value",
                    "sharded storage",
                    "api service",
                    "gateway",
                ]
            ) and any(w in lower_msg for w in ["flow is", "draw it", "my design", "then", "hit"])

            if (has_functional and has_scale) and (
                wants_advance or has_arch_flow or "load balancer" in lower_msg
            ):
                has_storage_tech = any(
                    w in lower_msg
                    for w in ["postgres", "sql", "dynamo", "redis", "database", "store", "table"]
                )
                target_next = "architect" if has_storage_tech else "moderator"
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
            if wants_advance and not (has_functional and has_scale):
                return ModeratorDecision(
                    next_speaker="analyst",
                    advance_stage=False,
                    reason="Stage gate hold: cannot advance to design until scale is quantified",
                    transition_message=(
                        "Before we move to architecture or design, we must quantify scale and "
                        "throughput targets. Let's finish establishing write volume and read/write "
                        "ratios with the Requirements Analyst first."
                    ),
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
            ready_for_deep_dive = [
                "ready for deep dive",
                "dive into storage",
                "let's deep dive",
                "storage choice",
                "database",
            ]
            has_deep_dive_trigger = any(trigger in lower_msg for trigger in ready_for_deep_dive)
            has_whiteboard_components = has_substantive_whiteboard(state)

            if has_deep_dive_trigger or has_whiteboard_components:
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

            # Data Architect patterns (DAT-001, DAT-002, DAT-003, DEV-002, DEV-006)
            architect_patterns = [
                r"\bmongo(?:db)?\b",
                r"\bpostgres(?:ql)?\b",
                r"\bmysql\b",
                r"\bdynamodb\b",
                r"\bcassandra\b",
                r"\bscylladb\b",
                r"\bpartition key\b",
                r"\bpartition(?:ing|ed|s)?(?:\s+(?:the|all|our)?\s*keys?)?\b",
                r"\bsharding\b",
                r"\bshard(?:ed|s)?\b",
                r"\bschema\b",
                r"\bdatabase\b",
                r"\bdata model\b",
                r"\bacid\b",
                r"\btables?\b",
                r"\bwhat tables\b",
                r"\btell me what tables\b",
                r"\bwrite me the schema\b",
                r"\breplication\b",
                r"\bcommon pitfalls\b",
                r"\bpitfalls\b",
                r"\b(?:new requirement|custom alias(?:es)?|qr code(?:s)?)\b",
            ]
            is_architect_topic = any(re.search(pat, lower_msg) for pat in architect_patterns)

            # Scalability Skeptic patterns (SCL-001, SCL-002, SCL-003)
            skeptic_patterns = [
                r"\bspof\b",
                r"\bsingle point of failure\b",
                r"\boutage\b",
                r"\bfailover\b",
                r"\bcache invalidation\b",
                r"\beviction\b",
                r"\bcache stampede\b",
                r"\bthundering herd\b",
                r"\b100x\b",
                r"\btraffic spike\b",
                r"\bhandles? our scale\b",
                r"\bus-east\b",
                r"\bcovered failure modes\b",
                r"\bredis in front\b",
                r"\bhandle (?:all )?(?:the )?reads\b",
                r"\ball the reads\b",
                r"\bcaching\b",
            ]
            is_skeptic_topic = any(re.search(pat, lower_msg) for pat in skeptic_patterns)

            # Priority 1: Direct domain match
            if is_architect_topic and not is_skeptic_topic:
                return ModeratorDecision(
                    next_speaker="architect",
                    advance_stage=False,
                    reason="Storage / data modeling question routed to Data Architect",
                )

            if is_skeptic_topic and not is_architect_topic:
                return ModeratorDecision(
                    next_speaker="skeptic",
                    advance_stage=False,
                    reason="Scalability / failure mode question routed to Scalability Skeptic",
                )

            # Priority 2: Wrap-ready evaluation & unarticulated assertion guardrail (DEV-004)
            if state.turnCount >= 14 and (
                "no discussion" in lower_msg
                or "just standard" in lower_msg
                or "obviously" in lower_msg
            ):
                return ModeratorDecision(
                    next_speaker="hiring_manager",
                    advance_stage=False,
                    reason=(
                        "Wrap-ready unarticulated assertion: "
                        "routing to Hiring Manager for evidence bar"
                    ),
                )

            # Check if deep dive is saturated and ready for wrap-up (HIR-001, HIR-002)
            wrap_triggers = ["wrap up", "wrap it up", "scorecard", "verdict", "done"]
            if state.turnCount >= 14 and any(t in lower_msg for t in wrap_triggers):
                return ModeratorDecision(
                    next_speaker="hiring_manager",
                    advance_stage=True,
                    new_stage="WRAP_UP",
                    reason="Deep dive complete. Transitioning to WRAP_UP.",
                    transition_message="Time is up. Advancing to WRAP_UP with Hiring Manager.",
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
