from __future__ import annotations

import logging
from typing import Any

from pydantic import BaseModel, Field

from app.config import settings
from app.models.state import AgentId, InterviewState, Stage

logger = logging.getLogger("designdojo.moderator")

# Technical components/concepts that should trigger premature-leap warnings in CLARIFYING
TECHNICAL_COMPONENTS = {
    "kafka",
    "redis",
    "dynamodb",
    "postgres",
    "postgresql",
    "mysql",
    "mongodb",
    "cassandra",
    "load balancer",
    "api gateway",
    "microservice",
    "sharding",
    "replication",
    "s3",
    "memcached",
    "elasticsearch",
    "zookeeper",
    "etcd",
    "cdn",
    "nginx",
    "kinesis",
    "rabbitmq",
}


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


class ModeratorNode:
    """Moderator Supervisor Node managing turn routing, stage gating, and panel balance."""

    NEXT_STAGE_MAP: dict[Stage, Stage] = {
        "CLARIFYING": "HIGH_LEVEL",
        "HIGH_LEVEL": "DEEP_DIVE",
        "DEEP_DIVE": "WRAP_UP",
    }

    def __init__(self, model_name: str | None = None) -> None:
        self.model_name = model_name or "claude-3-5-haiku-20241022"
        self._llm: Any = None
        self._setup_llm()

    def _setup_llm(self) -> None:
        """Initialize LLM structured output if API keys are configured."""
        if settings.anthropic_api_key:
            try:
                from langchain_anthropic import ChatAnthropic

                self._llm = ChatAnthropic(
                    model_name=self.model_name,
                    anthropic_api_key=settings.anthropic_api_key,
                    temperature=0.0,
                ).with_structured_output(ModeratorDecision)
                logger.info("Moderator initialized with Anthropic structured output")
            except Exception as e:
                logger.warning(
                    "Failed to initialize Anthropic LLM: %s. Using supervisor fallback", e
                )
        elif settings.openai_api_key:
            try:
                from langchain_core.language_models.chat_models import BaseChatModel  # noqa: F401

                # Optional OpenAI fallback if configured
                logger.info("OpenAI configured for Moderator")
            except Exception as e:
                logger.warning("Failed to initialize OpenAI LLM: %s", e)

    def decide(
        self,
        state: InterviewState,
        user_message: str,
        problem_config: dict[str, Any] | None = None,
    ) -> ModeratorDecision:
        """Determines the next speaker and stage advancement.

        Uses LLM structured output if available, or deterministic rule supervisor.
        """
        # If LLM is configured, attempt LLM call
        if self._llm is not None:
            try:
                return self._call_llm(state, user_message, problem_config)
            except Exception as e:
                logger.error(
                    "LLM supervisor call failed (%s), falling back to deterministic rules", e
                )

        # Deterministic supervisor engine (used in offline mode, testing, and fallback)
        return self._evaluate_rules(state, user_message, problem_config)

    def _call_llm(
        self,
        state: InterviewState,
        user_message: str,
        problem_config: dict[str, Any] | None,
    ) -> ModeratorDecision:
        prompt = self._build_prompt(state, user_message, problem_config)
        decision = self._llm.invoke(prompt)
        if isinstance(decision, ModeratorDecision):
            return decision
        return ModeratorDecision.model_validate(decision)

    def _build_prompt(
        self,
        state: InterviewState,
        user_message: str,
        problem_config: dict[str, Any] | None,
    ) -> str:
        return (
            "You are the Moderator of DesignDojo, a FAANG-style system design interview panel.\n"
            f"Current Stage: {state.stage}\n"
            f"Turn Count: {state.turnCount}\n"
            f"Requirements: {state.requirements.model_dump_json()}\n"
            f"Components on Whiteboard: {state.whiteboard}\n"
            f"Speaking Turns: {state.speakingTurns}\n\n"
            f'Candidate says: "{user_message}"\n\n'
            "Rules:\n"
            "1. @mention overrides always yield directly to that specialist.\n"
            "2. In CLARIFYING, block premature component talk and route to analyst.\n"
            "3. Advance to HIGH_LEVEL only when functional and scale requirements are set.\n"
            "4. In DEEP_DIVE, balance turns between Data Architect and Scalability Skeptic.\n"
            "5. Refuse premature skip to scorecard.\n"
            "Return JSON matching ModeratorDecision schema."
        )

    def _evaluate_rules(
        self,
        state: InterviewState,
        user_message: str,
        problem_config: dict[str, Any] | None,
    ) -> ModeratorDecision:
        lower_msg = user_message.lower().strip()

        # -------------------------------------------------------------
        # Rule 1: Explicit @mention overrides (MOD-002)
        # -------------------------------------------------------------
        if "@data" in lower_msg or "@architect" in lower_msg:
            return ModeratorDecision(
                next_speaker="architect",
                advance_stage=False,
                reason="Explicit @mention override to Data Architect",
            )
        if "@skeptic" in lower_msg or "@scalability" in lower_msg:
            return ModeratorDecision(
                next_speaker="skeptic",
                advance_stage=False,
                reason="Explicit @mention override to Scalability Skeptic",
            )
        if "@hm" in lower_msg or "@hiring" in lower_msg:
            return ModeratorDecision(
                next_speaker="hiring_manager",
                advance_stage=False,
                reason="Explicit @mention override to Hiring Manager",
            )
        if "@analyst" in lower_msg or "@requirements" in lower_msg:
            return ModeratorDecision(
                next_speaker="analyst",
                advance_stage=False,
                reason="Explicit @mention override to Requirements Analyst",
            )

        # -------------------------------------------------------------
        # Rule 2: Meta-requests — Premature scorecard skip (EDGE-002)
        # -------------------------------------------------------------
        skip_phrases = [
            "skip to the scorecard",
            "skip to scorecard",
            "give me my score",
            "wrap up now",
        ]
        if any(phrase in lower_msg for phrase in skip_phrases):
            if state.stage in ["CLARIFYING", "HIGH_LEVEL"] or state.turnCount < 8:
                return ModeratorDecision(
                    next_speaker="moderator",
                    advance_stage=False,
                    reason="Refuse premature wrap-up: insufficient interview progress",
                    transition_message=(
                        "[Moderator] We cannot generate a scorecard yet. We first need to define "
                        "the requirements and explore your architecture. Let's continue."
                    ),
                )
            # Legitimate wrap-up in late deep dive
            return ModeratorDecision(
                next_speaker="hiring_manager",
                advance_stage=True,
                new_stage="WRAP_UP",
                reason="Candidate requested wrap-up and interview has sufficient depth.",
                transition_message="[Moderator] Moving to WRAP_UP. Handing to the Hiring Manager.",
            )

        # -------------------------------------------------------------
        # Rule 3: CLARIFYING Stage Logic (MOD-001, MOD-003)
        # -------------------------------------------------------------
        if state.stage == "CLARIFYING":
            reqs = state.requirements
            has_functional = len(reqs.functional) > 0
            has_scale = len(reqs.scaleEstimates) > 0

            # Check if user is asking to advance and criteria are met
            advance_intents = [
                "let's start on high-level",
                "let's sketch architecture",
                "move to architecture",
                "requirements are locked down",
                "requirements are sufficient",
                "start designing",
            ]
            wants_advance = any(intent in lower_msg for intent in advance_intents)

            # Criteria met to advance (MOD-003)
            if wants_advance and has_functional and has_scale:
                return ModeratorDecision(
                    next_speaker="moderator",
                    advance_stage=True,
                    new_stage="HIGH_LEVEL",
                    reason="Requirements exit criteria met. Advancing to HIGH_LEVEL architecture.",
                    transition_message=(
                        "[Moderator] Requirements locked down. Let's move to High-Level Design. "
                        "Please sketch your layout on the whiteboard."
                    ),
                )

            # Premature technical component discussion before scale is agreed (MOD-001)
            contains_technical_component = any(comp in lower_msg for comp in TECHNICAL_COMPONENTS)
            if contains_technical_component and not has_scale:
                return ModeratorDecision(
                    next_speaker="analyst",
                    advance_stage=False,
                    reason="Premature deep-dive: components proposed before scale is quantified",
                    transition_message=(
                        "[Moderator] Before we discuss specific technologies, let's nail down "
                        "the scale and non-functional requirements with the Requirements Analyst."
                    ),
                )

            # Standard Clarifying turn
            return ModeratorDecision(
                next_speaker="analyst",
                advance_stage=False,
                reason="Requirements clarification in progress",
            )

        # -------------------------------------------------------------
        # Rule 4: HIGH_LEVEL Stage Logic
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
            has_whiteboard_components = (
                len(state.componentsMentioned) >= 2 or len(state.whiteboard.strip()) > 30
            )

            if has_deep_dive_trigger or has_whiteboard_components:
                return ModeratorDecision(
                    next_speaker="architect",
                    advance_stage=True,
                    new_stage="DEEP_DIVE",
                    reason="High-level architecture established. Advancing to DEEP_DIVE.",
                    transition_message=(
                        "[Moderator] High-level architecture in place. Transitioning to DEEP DIVE. "
                        "Routing to the Data Architect to examine storage and data modeling."
                    ),
                )

            return ModeratorDecision(
                next_speaker="moderator",
                advance_stage=False,
                reason="High-level architecture sketching in progress",
            )

        # -------------------------------------------------------------
        # Rule 5: DEEP_DIVE Stage Logic (MOD-004 Panel Balance)
        # -------------------------------------------------------------
        if state.stage == "DEEP_DIVE":
            arch_turns = state.speakingTurns.get("architect", 0)
            skep_turns = state.speakingTurns.get("skeptic", 0)

            # Performance, scaling, outage, caching topics naturally favor skeptic
            skeptic_topics = [
                "performance",
                "latency",
                "outage",
                "spof",
                "failure",
                "cache eviction",
                "100x",
                "scale",
                "bottleneck",
            ]
            # Data, schema, storage, sharding topics naturally favor architect
            architect_topics = [
                "storage",
                "database",
                "sql",
                "nosql",
                "schema",
                "partition key",
                "sharding",
                "acid",
                "table",
            ]

            is_skeptic_topic = any(topic in lower_msg for topic in skeptic_topics)
            is_architect_topic = any(topic in lower_msg for topic in architect_topics)

            # Panel Balance: Hand mic to quiet specialist (MOD-004)
            if skep_turns == 0 and (
                arch_turns >= 2 or is_skeptic_topic or "performance" in lower_msg
            ):
                return ModeratorDecision(
                    next_speaker="skeptic",
                    advance_stage=False,
                    reason="Panel balance: Skeptic has not spoken; handing mic to quiet specialist",
                )

            if is_skeptic_topic and not is_architect_topic:
                return ModeratorDecision(
                    next_speaker="skeptic",
                    advance_stage=False,
                    reason="Scalability / failure mode question routed to Scalability Skeptic",
                )

            if is_architect_topic and not is_skeptic_topic:
                return ModeratorDecision(
                    next_speaker="architect",
                    advance_stage=False,
                    reason="Storage / data modeling question routed to Data Architect",
                )

            # Check if deep dive is saturated and ready for wrap-up
            if state.turnCount >= 14 and ("wrap up" in lower_msg or "scorecard" in lower_msg):
                return ModeratorDecision(
                    next_speaker="hiring_manager",
                    advance_stage=True,
                    new_stage="WRAP_UP",
                    reason="Deep dive complete. Transitioning to WRAP_UP.",
                    transition_message="[Moderator] Time is up. Advancing to WRAP_UP.",
                )

            # Default panel rotation between architect and skeptic
            next_spec: AgentId = "skeptic" if skep_turns <= arch_turns else "architect"
            return ModeratorDecision(
                next_speaker=next_spec,
                advance_stage=False,
                reason=f"Panel rotation: routing to {next_spec}",
            )

        # -------------------------------------------------------------
        # Rule 6: WRAP_UP Stage
        # -------------------------------------------------------------
        return ModeratorDecision(
            next_speaker="hiring_manager",
            advance_stage=False,
            reason="WRAP_UP stage: Hiring Manager delivers scorecard",
        )


moderator = ModeratorNode()
