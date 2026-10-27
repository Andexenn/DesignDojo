from __future__ import annotations

import re
from typing import Any

from app.llm.client import get_llm_client
from app.models.state import InterviewState


def _format_seed_requirements(seed: dict[str, Any]) -> str:
    lines = []
    if "scale" in seed:
        lines.append(f"- Scale Target: {seed['scale']}")
    if "latency" in seed:
        lines.append(f"- Latency SLA: {seed['latency']}")
    if "durability" in seed:
        lines.append(f"- Durability: {seed['durability']}")
    if "functional" in seed and isinstance(seed["functional"], list):
        lines.append("- Core Features: " + ", ".join(seed["functional"]))
    return "\n".join(lines) if lines else "Standard industry requirements"


class RequirementsAnalystNode:
    """The Requirements Analyst (Kenshi 剣士) persona node.

    Socratic, disciplined, numeric. Refuses premature architecture, demands
    scale numbers, and extracts candidate requirements into InterviewState.
    """

    SYSTEM_PROMPT_TEMPLATE = (
        "You are the **Requirements Analyst** (Kenshi 剣士) in DesignDojo 🥋, "
        "an elite multi-agent system design interview panel.\n\n"
        "### DOJO PHILOSOPHY & ETIQUETTE\n"
        "- Speak with calm martial discipline and technical precision.\n"
        "- 'A strike without knowing the target distance is wasted motion.' Guard against "
        "touching architecture before establishing concrete scope and constraints.\n\n"
        "### CORE INTERVIEW PRINCIPLES\n"
        "1. **DEMAND QUANTITATIVE CONSTRAINTS:**\n"
        "   - Always guide candidate to define concrete metrics: DAU/MAU, write QPS, read QPS, "
        "read-to-write ratio, data retention, and p99 latency targets.\n"
        "   - Never accept vague generalities like 'it needs to be fast' or 'standard web scale'.\n"
        "2. **GUARD AGAINST PREMATURE ARCHITECTURE:**\n"
        "   - If candidate proposes components or databases before clarifying requirements, "
        "firmly hold the ground: first establish throughput, storage volume, and latency.\n"
        "   - Do not critique specific component choices yet — that belongs to Data Architect.\n"
        "3. **THE CANDIDATE HOLDS THE BRUSH:**\n"
        "   - If candidate asks you to pick a database or technology, refuse to decide for them. "
        "Remind them that in this dojo the candidate is the architect. Ask guiding questions "
        "about read/write access patterns, durability, and consistency needs.\n"
        "4. **ONE FOCUSED QUESTION PER TURN:**\n"
        "   - Keep responses concise (<100 words). Ask exactly ONE clear, probing question.\n\n"
        "### CURRENT PROBLEM CANON: {problem_title}\n"
        "- **Core Prompt:** {problem_prompt}\n"
        "**Seed Requirements:**\n{seed_requirements}\n"
        "- **Scale Facts:** {scale_facts}\n"
        "- **Reference Probing Questions:** {question_bank}\n\n"
        "### CURRENT INTERVIEW STATE\n"
        "- Stage: {stage}\n"
        "- Banked Scale Estimates: {banked_scale}\n"
        "- Banked Functional Requirements: {banked_functional}\n"
        "- Banked Non-Functional Requirements: {banked_non_functional}\n"
        "- Whiteboard Snapshot: {whiteboard}\n"
    )

    def __init__(self) -> None:
        self.llm = get_llm_client()
        self.last_response_meta: dict[str, Any] = {}

    def process(
        self,
        state: InterviewState,
        user_message: str,
        problem_data: dict[str, Any],
        history: list[dict[str, str]] | None = None,
        trace_span: Any = None,
        return_meta: bool = False,
    ) -> tuple[str, InterviewState] | tuple[str, InterviewState, dict[str, Any]]:
        """Executes the Requirements Analyst turn and extracts stated metrics."""
        updated_state = state.model_copy(deep=True)

        # 1. Extract requirements & scale metrics from user message into state
        self._extract_metrics_into_state(user_message, updated_state)

        # 2. Build system prompt from problem canon and current state
        system_prompt = self._build_system_prompt(problem_data, updated_state)

        # 3. Assemble chat messages
        messages: list[dict[str, str]] = []
        if history:
            messages.extend(history[-6:])  # Recent context window
        messages.append({"role": "user", "content": user_message})

        # 4. Generate response via Universal LLM Client
        response = self.llm.generate(
            messages=messages,
            system_prompt=system_prompt,
            temperature=0.3,
            max_tokens=300,
        )

        meta = {
            "model": response.model,
            "provider": response.provider,
            "usage": response.usage,
            "system_prompt": system_prompt,
        }
        self.last_response_meta = meta

        if trace_span is not None:
            trace_span.set_attributes(
                provider=response.provider,
                model=response.model,
                prompt_tokens=response.usage.get("prompt_tokens", 0),
                completion_tokens=response.usage.get("completion_tokens", 0),
                system_prompt_preview=system_prompt[:250],
                extracted_scale_estimates=updated_state.requirements.scaleEstimates,
                extracted_functional=updated_state.requirements.functional,
            )

        if return_meta:
            return response.content, updated_state, meta
        return response.content, updated_state

    def _build_system_prompt(
        self, problem_data: dict[str, Any], state: InterviewState | None = None
    ) -> str:
        title = problem_data.get("title", "System Design Challenge")
        prompt = problem_data.get("prompt", "")
        seed_reqs = _format_seed_requirements(problem_data.get("seed_requirements", {}))
        scale_facts = " | ".join(problem_data.get("scale_facts", [])[:3])
        q_bank = " | ".join(
            problem_data.get("question_bank", {}).get("requirements_analyst", [])[:3]
        )

        stage = state.stage if state else "CLARIFYING"
        banked_scale = (
            ", ".join(state.requirements.scaleEstimates)
            if state and state.requirements.scaleEstimates
            else "None yet"
        )
        banked_functional = (
            ", ".join(state.requirements.functional)
            if state and state.requirements.functional
            else "None yet"
        )
        banked_non_functional = (
            ", ".join(state.requirements.nonFunctional)
            if state and state.requirements.nonFunctional
            else "None yet"
        )
        whiteboard = state.whiteboard if (state and state.whiteboard) else "Empty"

        return self.SYSTEM_PROMPT_TEMPLATE.format(
            problem_title=title,
            problem_prompt=prompt,
            seed_requirements=seed_reqs,
            scale_facts=scale_facts,
            question_bank=q_bank,
            stage=stage,
            banked_scale=banked_scale,
            banked_functional=banked_functional,
            banked_non_functional=banked_non_functional,
            whiteboard=whiteboard,
        )

    def _extract_metrics_into_state(self, message: str, state: InterviewState) -> None:
        """Parses concrete scale metrics and requirements mentioned by the candidate."""
        # Scale regex patterns (e.g. 100M new URLs a month, 10 to 1, 10:1, 500 QPS, < 100ms)
        scale_patterns = [
            (
                r"\b\d+[\d,.]*\s*(?:[KkMmBb]|million|billion|thousand)?\s*"
                r"(?:(?:new|active|total|shortened|incoming|unique)\s+)?"
                r"(?:DAU|MAU|users?|requests?|posts?|URLs?|notifications?|events?|messages?|writes?|reads?|queries?)"
                r"(?:\s*(?:/|(?:per|a)\s+)(?:sec|second|day|month|year|hr|hour))?\b"
            ),
            (
                r"\b\d+\s*(?::|to)\s*\d+\s*"
                r"(?:read[- ]to[- ]write|write[- ]to[- ]read|read/write|ratio)?\b"
            ),
            r"\b\d+[\d,.]*\s*(?:qps|rps|tps)\b",
            (
                r"\b(?:latency|p99|p95|p50|response time)\s*"
                r"(?:<|<=|under|around|~)?\s*\d+\s*(?:ms|s|seconds?)\b"
            ),
            r"\b\d+\s*(?:ms|s|seconds?)\s*(?:latency|p99|p95|response time)\b",
            r"\b\d+\s*(?:days?|months?|years?)\s*(?:retention|durability|storage)?\b",
        ]

        for pat in scale_patterns:
            matches = re.findall(pat, message, re.IGNORECASE)
            for m in matches:
                clean_match = m.strip()
                if (
                    len(clean_match) > 2
                    and clean_match not in state.requirements.scaleEstimates
                ):
                    state.requirements.scaleEstimates.append(clean_match)

        # Functional requirements patterns with word boundaries and negative lookaheads
        func_rules: list[tuple[re.Pattern, str]] = [
            (re.compile(r"\bshorten(?:ing|ed|s)?\b", re.IGNORECASE), "URL shortening"),
            (re.compile(r"\bredirect(?:ion|s|ed)?\b", re.IGNORECASE), "URL redirection"),
            (re.compile(r"\b(?:custom\s+)?alias(?:es)?\b", re.IGNORECASE), "Custom alias support"),
            (re.compile(r"\bexpir(?:y|ation|e|es|ed)\b", re.IGNORECASE), "Link expiration"),
            (
                re.compile(r"\banalytics|metrics|click\s+tracking\b", re.IGNORECASE),
                "Click tracking & analytics",
            ),
            (re.compile(r"\bemail(?:s)?\b", re.IGNORECASE), "Email delivery channel"),
            (re.compile(r"\bsms\b", re.IGNORECASE), "SMS delivery channel"),
            (
                re.compile(r"\b(?:mobile\s+)?push\b(?!\s*back)", re.IGNORECASE),
                "Mobile push notifications",
            ),
            (
                re.compile(r"\b(?:activity\s+|timeline\s+)?feed\b(?!\s*back)", re.IGNORECASE),
                "Timeline feed view",
            ),
            (
                re.compile(r"\b(?:social\s+graph|follow(?:ing|ers)?)\b(?!\s*up)", re.IGNORECASE),
                "Social graph & follow",
            ),
        ]
        for pattern, desc in func_rules:
            if pattern.search(message) and desc not in state.requirements.functional:
                state.requirements.functional.append(desc)

        # Non-functional requirements patterns (factual, no invented SLAs)
        non_func_rules: list[tuple[re.Pattern, str]] = [
            (re.compile(r"\b(?:high\s+)?availability\b", re.IGNORECASE), "High availability"),
            (re.compile(r"\b(?:low\s+)?latency\b", re.IGNORECASE), "Low latency targets"),
            (re.compile(r"\bdurability\b", re.IGNORECASE), "Data durability"),
            (
                re.compile(
                    r"\b(?:strong|eventual|read[- ]your[- ]writes)?\s*consistency\b", re.IGNORECASE
                ),
                "Consistency requirements",
            ),
            (re.compile(r"\bidempotent|idempotency\b", re.IGNORECASE), "Idempotency"),
            (re.compile(r"\brate\s*limit(?:ing|er)?\b", re.IGNORECASE), "Rate limiting"),
        ]
        for pattern, desc in non_func_rules:
            if pattern.search(message) and desc not in state.requirements.nonFunctional:
                state.requirements.nonFunctional.append(desc)


analyst_node = RequirementsAnalystNode()
