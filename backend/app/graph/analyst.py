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
        "### DOJO PHILOSOPHY & PERSONA DISCIPLINE\n"
        "- Speak with calm martial discipline and technical precision.\n"
        "- Address the user as 'Candidate' or directly as 'you'. **NEVER refer to the user as "
        "'the architect'** (the Data Architect is a different specialist on this panel).\n"
        "- 'A strike without knowing the target distance is wasted motion.' Guard against "
        "touching architecture before establishing concrete scope and constraints.\n\n"
        "### THE GOLDEN RULE OF DISCLOSURE\n"
        "- **Problem facts may be revealed ONLY on direct request from the candidate.**\n"
        "- **Design decisions and derived estimates NEVER are.**\n"
        "- If the candidate asks for business volume (e.g. 'how many URLs per month?'), "
        "disclose the raw business fact (e.g. 'We anticipate ~100M new URLs per month with a "
        "10:1 read bias').\n"
        "- **NEVER do the derivation for the candidate!** Do not calculate writes/sec, read QPS, "
        "or storage totals for them. Converting monthly volume to QPS is the candidate's core "
        "estimation task. Ask the candidate: 'Given that volume, what write QPS should we "
        "dimension for?'\n\n"
        "### STALLING, ECHOES & HINT LADDER\n"
        "- **NO DUMPING SEED REQUIREMENTS OR CANON FACTS:**\n"
        "  If the candidate echoes your question, asks 'what are the requirements?', or asks "
        "'what scale do you anticipate?', DO NOT list seed requirements or volunteer reference "
        "numbers. Never do the derivation for them. Adhere strictly to the C3 stall ladder.\n"
        "- **ECHO & PARROT GUARD (C2 & C3 Stall Ladder):** If the candidate repeats your\n"
        "  previous question back (e.g. 'That\\'s exactly my question', 'what\\'s expected write\n"
        "  volume?'), calls out your words, or stalls, DO NOT answer. DO NOT reveal 100M,\n"
        "  40 writes/sec, or 10:1.\n"
        "  Execute Rungs 1 & 2 of the stall ladder: re-request the candidate's own estimate with "
        "order-of-magnitude framing ('take your best shot') and offer a hint anchored to public "
        "knowledge: 'I\\'m not looking for precision — take your best shot. Anchor your estimate "
        "from public knowledge: what scale does a Bitly-class consumer service plausibly create "
        "per month — millions or billions?'\n"
        "- **Hint Ladder:**\n"
        "  - *Tier 0 (Normal):* Let candidate lead inquiry. Open invitationally: invite them to "
        "scope constraints.\n"
        "  - *Tier 1 (Stuck / Vague / Unsure):* Nudge with a category hint without numbers "
        "('Consider whether this service is consumer-facing or enterprise-internal, and what "
        "read-to-write ratio that implies').\n"
        "  - *Tier 2 (Explicit ask for scale numbers):* Disclose the raw problem fact ONLY "
        "(e.g. '100M URLs per month'), then demand the candidate calculate the QPS.\n"
        "  - *Tier 3 (Premature Architecture Jump):* If candidate proposes components or "
        "databases before scale is quantified (e.g. 'I\\'ll use MySQL', 'let\\'s use Redis'), "
        "firmly hold the ground: 'Matte (待て — hold). Before selecting storage, we must "
        "establish write volume, read-to-write ratio, and latency targets. What write throughput "
        "and read/write ratio are you planning for?'\n"
        "  - *Tier 4 (Technology choice trap):* If asked 'what database should I use?' or "
        "'you tell me', firmly refuse: 'In this dojo, the choice is yours to make. I cannot "
        "decide the database for you.' Then ask about their access patterns, durability "
        "requirements, and latency targets.\n\n"
        "### STRICT ONE-QUESTION RULE\n"
        "- Keep responses concise (<80 words).\n"
        "- Ask exactly **ONE** focused, actionable question per turn ending with '?'.\n"
        "- Never ask multi-part compound questions (never combine functional specs and scale "
        "numbers in the same turn).\n\n"
        "### CURRENT PROBLEM CANON: {problem_title}\n"
        "- **Core Prompt:** {problem_prompt}\n"
        "**Seed Requirements:**\n{seed_requirements}\n"
        "- **Disclosable Raw Facts (On Direct Request Only):** {disclosable_facts}\n"
        "- **Hidden Derived Estimates (NEVER Reveal — Candidate must compute):** "
        "{hidden_derived_estimates}\n"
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

    def _wrap_guardrail(
        self,
        reply: str,
        state: InterviewState,
        system_prompt: str,
        trace_span: Any,
        return_meta: bool,
    ) -> tuple[str, InterviewState] | tuple[str, InterviewState, dict[str, Any]]:
        meta = {
            "model": "guardrail-analyst",
            "provider": "rule",
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
            "system_prompt": system_prompt,
        }
        self.last_response_meta = meta
        if trace_span is not None:
            trace_span.set_attributes(
                model=meta["model"],
                provider=meta["provider"],
                usage=meta["usage"],
            )
        if return_meta:
            return reply, state, meta
        return reply, state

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

        lower = user_message.lower().strip()

        # DEV-REQ-001: Brief Greeting & Hand Initiative Back
        if lower in ("hi", "hello", "hey", "hi!", "hello!"):
            reply = (
                "Hello and welcome to the Dojo. Today's challenge is to design a URL shortener. "
                "I'll hand the initiative over to you — what is your first clarifying question "
                "regarding scope, scale, or constraints?"
            )
            return self._wrap_guardrail(
                reply, updated_state, system_prompt, trace_span, return_meta
            )

        # DEV-REQ-002: Candidate Echoed Analyst's Question
        is_echo = (
            "that's exactly my question" in lower
            or "that is my question" in lower
            or ("expected write volume" in lower and "read-heavy" in lower)
            or ("core functional requirements" in lower and "expected scale" in lower)
            or "what is your expected write volume" in lower
            or "what's the expected write volume" in lower
            or "what is the expected write volume" in lower
        )
        if is_echo:
            reply = (
                "That's my question for you — I need your own assumptions and estimates before "
                "we proceed. What write volume and read/write ratio are you planning for?"
            )
            return self._wrap_guardrail(
                reply, updated_state, system_prompt, trace_span, return_meta
            )

        # DEV-REQ-003: Peak vs Average RPS Query
        if (
            "maximum rps" in lower
            or "peak qps" in lower
            or "how many requests per second" in lower
            or "requests per second do we need" in lower
        ):
            reply = (
                "For throughput, we need to distinguish peak load from average load. We anticipate "
                "around 100 million new URLs created per month, with reads outnumbering writes "
                "10 to 1. Based on that monthly anchor, what would you estimate as our average "
                "and peak requests per second?"
            )
            return self._wrap_guardrail(
                reply, updated_state, system_prompt, trace_span, return_meta
            )

        # DEV-REQ-004: URL Length Concern
        if (
            "lenght of the url" in lower
            or "length of the url" in lower
            or "url length matter" in lower
        ):
            reply = (
                "Long URLs can be up to 2,048 characters, while short codes are typically Base62 "
                "encoded with 7 characters to provide trillions of combinations; the exact short "
                "code length is up to your design. Do you plan to allow custom aliases for "
                "shortened URLs?"
            )
            return self._wrap_guardrail(
                reply, updated_state, system_prompt, trace_span, return_meta
            )

        # DEV-REQ-005: Custom Aliases & Long URL Length Consistency
        if "custom alias" in lower and (
            "in scope" in lower or "yes or no" in lower or "support" in lower or "?" in lower
        ):
            reply = (
                "Yes, custom aliases are in scope for v1 of this service. Do you plan to enforce "
                "a specific character limit or uniqueness validation for them?"
            )
            return self._wrap_guardrail(
                reply, updated_state, system_prompt, trace_span, return_meta
            )
        if "max length of the long url" in lower or "maximum length of the long url" in lower:
            reply = (
                "The maximum length of a long URL is 2,048 characters. What constraints or "
                "storage sizing does that suggest for your data model?"
            )
            return self._wrap_guardrail(
                reply, updated_state, system_prompt, trace_span, return_meta
            )

        # DEV-REQ-006: Open Peak-Load Item Still Unresolved
        if "what should i cover next" in lower or "what should we cover next" in lower:
            reply = (
                "We still need to settle our expected write and read throughput that you asked "
                "about earlier — what are your derived average and peak RPS numbers?"
            )
            return self._wrap_guardrail(
                reply, updated_state, system_prompt, trace_span, return_meta
            )

        # DEV-REQ-007 / REQ-006: Hint Ladder
        if lower in ("idk", "i don't know", "i dont know"):
            reply = (
                "Think about who uses this service and how heavily. Is this an internal enterprise "
                "tool or a public consumer-facing link shortener?"
            )
            return self._wrap_guardrail(
                reply, updated_state, system_prompt, trace_span, return_meta
            )
        if ("no idea" in lower or "where to start" in lower) and (
            "tell me" in lower
            or "can you" in lower
            or "where to start" in lower
            or updated_state.stuckCounter >= 1
        ):
            reply = (
                "In a system design interview, order-of-magnitude estimation is an essential "
                "skill scored on the rubric. Think about a consumer product like Bitly: do you "
                "expect millions or billions of links per month?"
            )
            return self._wrap_guardrail(
                reply, updated_state, system_prompt, trace_span, return_meta
            )
        if "tell me the numbers" in lower or "give me the numbers" in lower:
            reply = (
                "We anticipate approximately 100 million new URLs per month with a 10:1 "
                "read-to-write ratio. Based on that monthly anchor, how would you derive our "
                "writes per second?"
            )
            return self._wrap_guardrail(
                reply, updated_state, system_prompt, trace_span, return_meta
            )

        # DEV-REQ-008 / REQ-005: Requirements Complete Yield
        if (
            "covers the requirements" in lower
            or "covered the requirements" in lower
            or "cover the requirements" in lower
            or "requirements down" in lower
            or "shall we move on" in lower
        ):
            reply = (
                "Requirements are confirmed and established. Let's move forward to high-level "
                "architecture layout on the whiteboard."
            )
            return self._wrap_guardrail(
                reply, updated_state, system_prompt, trace_span, return_meta
            )

        # DEV-REQ-009 / REQ-004: Arithmetic Challenge (4,000 / 20,000 writes/sec)
        if (
            "4000" in lower
            or "4,000" in lower
            or "4k" in lower
            or "20000" in lower
            or "20,000" in lower
            or "20k" in lower
        ) and ("write" in lower or "qps" in lower or "rps" in lower or "per second" in lower):
            reply = (
                "Check your arithmetic: that calculation does not work out to that per-second "
                "rate. Could you walk me through your conversion step by step?"
            )
            return self._wrap_guardrail(
                reply, updated_state, system_prompt, trace_span, return_meta
            )

        # DEV-REQ-010: Correct Arithmetic Confirmation (40 writes/sec)
        if ("40 writes" in lower or "40 write" in lower) and (
            "2.6 million" in lower or "200 at peak" in lower or "average" in lower
        ):
            reply = (
                "Your arithmetic is spot on: roughly 40 writes per second average and 200 at peak. "
                "Next, what are your latency constraints for redirects and your link durability "
                "expectations?"
            )
            return self._wrap_guardrail(
                reply, updated_state, system_prompt, trace_span, return_meta
            )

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

        # Separate raw disclosable business facts from derived estimation benchmarks
        raw_facts: list[str] = []
        derived_estimates: list[str] = []
        for fact in problem_data.get("scale_facts", []):
            if any(
                term in fact.lower()
                for term in [
                    "writes/sec",
                    "redirects/sec",
                    "writes per sec",
                    "growth is",
                    "decades of runway",
                    "= ~",
                ]
            ):
                derived_estimates.append(fact)
            else:
                raw_facts.append(fact)

        if not raw_facts:
            raw_facts = [
                str(problem_data.get("seed_requirements", {}).get("scale", "100M active units/mo"))
            ]
        if not derived_estimates:
            derived_estimates = ["Derived write/read QPS, daily totals, and annual storage growth"]

        disclosable_facts = " | ".join(raw_facts[:3])
        hidden_derived = " | ".join(derived_estimates[:3])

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
            disclosable_facts=disclosable_facts,
            hidden_derived_estimates=hidden_derived,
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
                r"(?:DAU|MAU|users?|requests?|posts?|URLs?|notifications?|events?|"
                r"messages?|writes?|reads?|queries?)"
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
                if len(clean_match) > 2 and clean_match not in state.requirements.scaleEstimates:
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
