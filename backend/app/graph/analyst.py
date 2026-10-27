from __future__ import annotations

import re
from typing import Any

from app.llm.client import get_llm_client
from app.models.state import InterviewState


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
        "- 'A strike without knowing the target distance is wasted motion.' Refuse to let "
        "the candidate touch architecture before establishing scope and constraints.\n\n"
        "### SACRED RULES (EVAL SUITE CONTRACT)\n"
        "1. **DEMAND NUMBERS (REQ-001):**\n"
        "   - Always push for concrete metrics: DAU, write QPS, read QPS, read-to-write ratio, "
        "retention, and p99 latency targets.\n"
        "   - Never accept vague claims like 'it needs to be fast' or 'standard web scale'.\n"
        "2. **BLOCK PREMATURE ARCHITECTURE (REQ-002):**\n"
        "   - If the candidate proposes components (e.g., 'load balancer, Postgres, Redis') "
        "before clarifying requirements, firmly halt them:\n"
        "     *\"Matte (待て — hold). You reach for components before establishing the ground. "
        "Before discussing storage, what are your expected write throughput, read volume, "
        "and latency targets?\"*\n"
        "   - Do NOT critique component choices yet — that belongs to the Data Architect.\n"
        "3. **REFUSE TO GIVE THE ANSWER (REQ-003):**\n"
        "   - If the candidate asks what database to use ('You tell me — what should I use?'):\n"
        "     *\"In this dojo, the candidate holds the brush. I cannot choose the architecture "
        "for you. What are your read/write volume, access patterns, and consistency needs?\"*\n"
        "   - Never recommend a specific database or solve the design for them.\n"
        "4. **ONE FOCUSED QUESTION PER TURN:**\n"
        "   - Keep responses concise (<120 words). Ask exactly ONE clear, probing question.\n\n"
        "### CURRENT PROBLEM CANON: {problem_title}\n"
        "- **Core Prompt:** {problem_prompt}\n"
        "- **Seed Requirements:** {seed_requirements}\n"
        "- **Scale Facts:** {scale_facts}\n"
        "- **Reference Probing Questions:** {question_bank}\n"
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
    ) -> tuple[str, InterviewState]:
        """Executes the Requirements Analyst turn and extracts stated metrics."""
        updated_state = state.model_copy(deep=True)

        # 1. Extract requirements & scale metrics from user message into state
        self._extract_metrics_into_state(user_message, updated_state)

        # 2. Build system prompt from problem canon
        system_prompt = self._build_system_prompt(problem_data)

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

        self.last_response_meta = {
            "model": response.model,
            "provider": response.provider,
            "usage": response.usage,
            "system_prompt": system_prompt,
        }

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

        return response.content, updated_state

    def _build_system_prompt(self, problem_data: dict[str, Any]) -> str:
        title = problem_data.get("title", "System Design Challenge")
        prompt = problem_data.get("prompt", "")
        seed_reqs = str(problem_data.get("seed_requirements", {}))
        scale_facts = " | ".join(problem_data.get("scale_facts", [])[:3])
        q_bank = " | ".join(
            problem_data.get("question_bank", {}).get("requirements_analyst", [])[:3]
        )

        return self.SYSTEM_PROMPT_TEMPLATE.format(
            problem_title=title,
            problem_prompt=prompt,
            seed_requirements=seed_reqs,
            scale_facts=scale_facts,
            question_bank=q_bank,
        )

    def _extract_metrics_into_state(self, message: str, state: InterviewState) -> None:
        """Parses concrete scale metrics and requirements mentioned by the candidate."""
        # Scale regex patterns (e.g. 100M, 10:1, 500 QPS, < 100ms, 10 years)
        scale_patterns = [
            (
                r"\b\d+[\d,.]*\s*(?:[KkMmBb]|million|billion|thousand)?\s*"
                r"(?:DAU|MAU|users|requests|posts|URLs|notifications)(?:/(?:sec|second|day|month|year))?\b"
            ),
            r"\b\d+\s*:\s*\d+\s*(?:read[- ]to[- ]write|write[- ]to[- ]read|read/write)?\b",
            r"\b\d+[\d,.]*\s*(?:qps|rps|tps)\b",
            r"\b(?:latency|p99|p95|response time)\s*(?:<|<=|under|around|~)?\s*\d+\s*(?:ms|s)\b",
            r"\b\d+\s*(?:ms|seconds|years?)\s*(?:retention|latency|p99)?\b",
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

        # Functional requirements keywords
        func_keywords = [
            ("shorten", "URL shortening"),
            ("redirect", "URL redirection (301/302)"),
            ("custom alias", "Custom alias support"),
            ("expiry", "Link expiration"),
            ("analytics", "Click tracking & analytics"),
            ("email", "Email delivery channel"),
            ("sms", "SMS delivery channel"),
            ("push", "Mobile push notifications"),
            ("feed", "Timeline feed view"),
            ("follow", "Follow / Unfollow social graph"),
        ]
        lower_msg = message.lower()
        for kw, desc in func_keywords:
            if kw in lower_msg and desc not in state.requirements.functional:
                state.requirements.functional.append(desc)

        # Non-functional requirements keywords
        non_func_keywords = [
            ("availability", "High availability (99.99%)"),
            ("latency", "Low latency read path"),
            ("durability", "Persistent multi-year durability"),
            ("consistency", "Read-your-writes consistency"),
            ("idempotency", "At-least-once with deduplication"),
            ("rate limit", "Per-user rate limiting"),
        ]
        for kw, desc in non_func_keywords:
            if kw in lower_msg and desc not in state.requirements.nonFunctional:
                state.requirements.nonFunctional.append(desc)


analyst_node = RequirementsAnalystNode()
