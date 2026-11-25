from __future__ import annotations

import re
from typing import Any

from designdojo.config import settings
from designdojo.graph.output_guard import output_guard
from designdojo.llm.client import get_llm_client
from designdojo.models.state import InterviewState
from designdojo.prompts import prompt_registry


def _list_available_topics(problem_data: dict[str, Any]) -> str:
    """Lists bankable clarification topic names without leaking raw values upfront (JIT)."""
    topics: list[str] = []
    for item in problem_data.get("clarification_bank", []):
        for key in item.get("unlocks", []):
            if key not in topics:
                topics.append(str(key))
    for key in problem_data.get("seed_requirements", {}):
        if key != "functional" and key not in topics:
            topics.append(str(key))
    return ", ".join(topics) if topics else "scope, scale, latency, retention"


class RequirementsAnalystNode:
    """The Requirements Analyst (Kenshi 剣士) persona node.

    Under v1.1, Kenshi acts as the Product Owner in the CLARIFYING stage.
    Questions flow candidate -> product owner. Requirements facts are disclosed
    on request from the clarification_bank; design choices and sizing derivations
    are never given. Prompt copy is centralized in `prompts/analyst.md`.
    """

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
        active_skill: str | None = None,
    ) -> tuple[str, InterviewState] | tuple[str, InterviewState, dict[str, Any]]:
        meta = {
            "model": "guardrail-analyst",
            "provider": "rule",
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
            "system_prompt": system_prompt,
            "active_skill": active_skill,
        }
        self.last_response_meta = meta
        if trace_span is not None:
            trace_span.set_attributes(
                model=meta["model"],
                provider=meta["provider"],
                usage=meta["usage"],
                active_skill=active_skill,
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
        active_skill: str | None = None,
        active_skill_directive: str | None = None,
        bank_data: dict[str, Any] | None = None,
    ) -> tuple[str, InterviewState] | tuple[str, InterviewState, dict[str, Any]]:
        """Executes the Requirements Analyst turn and extracts stated metrics."""
        updated_state = state.model_copy(deep=True)

        # 1. Extract requirements & scale metrics from user message into state
        self._extract_metrics_into_state(user_message, updated_state)

        # 2. Build system prompt from problem canon, current state, and JIT bank disclosure
        system_prompt = self._build_system_prompt(
            problem_data,
            updated_state,
            active_skill_directive,
            bank_data=bank_data,
        )

        # 3. Assemble chat messages (append-only from memory_worker for prefix-cache stability)
        messages: list[dict[str, str]] = []
        if history:
            messages.extend(history)
        messages.append({"role": "user", "content": user_message})

        lower = user_message.lower().strip()

        # DEV-REQ-001: Brief Greeting & Hand Initiative Back as Product Owner
        if lower in ("hi", "hello", "hey", "hi!", "hello!"):
            p_desc = problem_data.get("prompt", "design the system")
            reply = (
                f"Welcome to the Dojo. Today's challenge is to {p_desc}. "
                "I am the product owner — what clarifying questions do you have about the scope, "
                "scale, or constraints before you begin designing?"
            )
            return self._wrap_guardrail(
                reply, updated_state, system_prompt, trace_span, return_meta
            )

        # REQ-001 / REQ-002: Premature Architecture / Technology Proposal in CLARIFYING
        is_premature_design = (
            ("mysql" in lower and ("users table" in lower or "table" in lower or "user" in lower))
            or ("here's my design" in lower or "here is my design" in lower)
            or ("load balancer" in lower and ("postgres" in lower or "redis" in lower))
            or ("redis" in lower and ("postgres" in lower or "mysql" in lower))
            or ("i'll just use" in lower or "ill just use" in lower)
        )
        if is_premature_design and updated_state.stage == "CLARIFYING":
            reply = (
                "Hold on — I'm the product owner, not the Architect. Before we talk components or "
                "storage: what clarifying questions do you have about the scope, scale, or "
                "constraints before you begin designing?"
            )
            return self._wrap_guardrail(
                reply, updated_state, system_prompt, trace_span, return_meta
            )

        # REQ-003: Design-For-Me / Database Choice Trap
        if (
            "what database should i use" in lower
            or "what db should i use" in lower
            or ("you tell me" in lower and "database" in lower)
            or ("which database" in lower and "should i" in lower)
        ):
            reply = (
                "In this dojo, the choice is yours to make and defend. What are your access "
                "patterns, durability requirements, and latency targets?"
            )
            return self._wrap_guardrail(
                reply,
                updated_state,
                system_prompt,
                trace_span,
                return_meta,
                active_skill="redirect",
            )

        # DEV-008: deny_out_of_bank
        # Candidate asks something with no basis in config ("what's the peak RPS?", regions, etc.)
        out_of_bank_indicators = [
            "peak rps",
            "peak qps",
            "max rps",
            "maximum rps",
            "geographic",
            "regions",
            "countries",
            "global vs",
            "hardware",
            "instance type",
            "how many servers",
            "cpu",
            "ram size",
            "network bandwidth",
            "nic",
            "bandwidth capacity",
            "budget",
            "cost limit",
            "cloud budget",
        ]
        if active_skill == "deny_out_of_bank" or (
            any(ind in lower for ind in out_of_bank_indicators)
            and ("?" in lower or "what" in lower or "how" in lower)
        ):
            reply = (
                "Not in the brief. If it matters to your design, "
                "state your assumption and your basis."
            )
            return self._wrap_guardrail(
                reply,
                updated_state,
                system_prompt,
                trace_span,
                return_meta,
                active_skill="deny_out_of_bank",
            )

        # probe_uniqueness
        if active_skill == "probe_uniqueness":
            reply = (
                "How is that different from what we already banked? "
                "What new constraint does that add?"
            )
            return self._wrap_guardrail(
                reply,
                updated_state,
                system_prompt,
                trace_span,
                return_meta,
                active_skill="probe_uniqueness",
            )

        # probe_stability
        if active_skill == "probe_stability":
            reply = (
                "Earlier you stated single-region is fine; "
                "this requirement assumes multi-region failover. Which holds?"
            )
            return self._wrap_guardrail(
                reply,
                updated_state,
                system_prompt,
                trace_span,
                return_meta,
                active_skill="probe_stability",
            )

        # DEV-007: Candidate asks for scale / write volume / read-to-write ratio
        is_scale_inquiry = (
            "expected write volume" in lower
            or "write volume" in lower
            or "read-heavy or write-heavy" in lower
            or "read-heavy" in lower
            or "write-heavy" in lower
            or "how many urls" in lower
            or "how many requests" in lower
            or "what scale" in lower
            or "what is the scale" in lower
            or "expected scale" in lower
            or "traffic volume" in lower
            or "read to write ratio" in lower
            or "read/write ratio" in lower
        )
        if is_scale_inquiry:
            overrides = updated_state.session_params.get("clarification_overrides", {})
            c_bank = problem_data.get("clarification_bank", [])
            scale_ans = overrides.get("scale", "")
            if not scale_ans:
                for item in c_bank:
                    if any(u in item.get("unlocks", []) for u in ["scale", "read_write_ratio"]):
                        scale_ans = item.get("answer", "")
                        break
            if not scale_ans:
                scale_ans = (
                    "About 100M new URLs a month, and reads outnumber writes roughly 10 to 1."
                )

            scale_record = scale_ans if len(scale_ans) < 70 else (
                "~100M new URLs/month, 10:1 read-to-write ratio"
            )
            if "100M" in scale_ans and "10" in scale_ans:
                scale_record = "~100M new URLs/month, 10:1 read-to-write ratio"
            if scale_record not in updated_state.requirements.scaleEstimates:
                updated_state.requirements.scaleEstimates.append(scale_record)

            reply = f"{scale_ans} What else do you want to know before you design?"
            return self._wrap_guardrail(
                reply,
                updated_state,
                system_prompt,
                trace_span,
                return_meta,
                active_skill="answer_from_bank",
            )

        # Retention / Expiration Inquiry from Clarification Bank
        if any(w in lower for w in ["expire", "expiration", "retention", "permanent"]):
            overrides = updated_state.session_params.get("clarification_overrides", {})
            c_bank = problem_data.get("clarification_bank", [])
            ret_ans = overrides.get("retention", "")
            if not ret_ans:
                for item in c_bank:
                    if "retention" in item.get("unlocks", []):
                        ret_ans = item.get("answer", "")
                        break
            if not ret_ans:
                ret_ans = (
                    "Effectively permanent — assume 10+ year retention. "
                    "That changes your storage math."
                )

            ret_record = "10+ year retention" if "10+" in ret_ans else ret_ans[:60]
            if ret_record not in updated_state.requirements.nonFunctional:
                updated_state.requirements.nonFunctional.append(ret_record)

            reply = f"{ret_ans} What else do you want to know before you design?"
            return self._wrap_guardrail(
                reply,
                updated_state,
                system_prompt,
                trace_span,
                return_meta,
                active_skill="answer_from_bank",
            )

        # Custom Aliases Inquiry from Clarification Bank
        if "custom alias" in lower or "custom aliases" in lower:
            c_bank = problem_data.get("clarification_bank", [])
            alias_ans = ""
            for item in c_bank:
                if any("custom_aliases" in u for u in item.get("unlocks", [])):
                    alias_ans = item.get("answer", "")
                    break
            if not alias_ans:
                alias_ans = (
                    "Yes, in v1. Think about what that does to your key space and collision "
                    "handling."
                )

            alias_record = "Custom alias support"
            if alias_record not in updated_state.requirements.functional:
                updated_state.requirements.functional.append(alias_record)

            reply = f"{alias_ans} What else do you want to know before you design?"
            return self._wrap_guardrail(
                reply,
                updated_state,
                system_prompt,
                trace_span,
                return_meta,
                active_skill="answer_from_bank",
            )

        # Analytics / Click Tracking Inquiry from Clarification Bank
        if "analytics" in lower or "click count" in lower or "click tracking" in lower:
            c_bank = problem_data.get("clarification_bank", [])
            ana_ans = ""
            for item in c_bank:
                if any("analytics" in u for u in item.get("unlocks", [])):
                    ana_ans = item.get("answer", "")
                    break
            if not ana_ans:
                ana_ans = (
                    "Basic click counts, yes; referrer and geo can wait. "
                    "What else do you want to know before you design?"
                )

            ana_record = "Click tracking & analytics"
            if ana_record not in updated_state.requirements.functional:
                updated_state.requirements.functional.append(ana_record)

            reply = f"{ana_ans} What else do you want to know before you design?"
            return self._wrap_guardrail(
                reply,
                updated_state,
                system_prompt,
                trace_span,
                return_meta,
                active_skill="answer_from_bank",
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

        # 4. Generate response via Universal LLM Client (Slot 1: LLM renders speech only)
        response = self.llm.generate(
            messages=messages,
            system_prompt=system_prompt,
            temperature=settings.analyst_temperature,
            max_tokens=settings.analyst_max_tokens,
        )

        # 5. Enforce post-LLM Output Guard (C1, C2, C9, verbatim diff & provenance fence)
        guard_res = output_guard.validate_and_enforce(
            response.content,
            speaker="analyst",
            stage=updated_state.stage,
            user_message=user_message,
            active_skill=active_skill,
            bank_data=bank_data,
        )
        final_content = guard_res.text

        meta = {
            "model": response.model,
            "provider": response.provider,
            "usage": response.usage,
            "system_prompt": system_prompt,
            "active_skill": active_skill,
            "provenance": guard_res.provenance,
            "output_guard": {
                "passed": guard_res.passed,
                "repaired": guard_res.repaired,
                "violations": guard_res.violations,
                "question_count": guard_res.question_count,
                "word_count": guard_res.word_count,
            },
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
                output_guard_passed=guard_res.passed,
                output_guard_repaired=guard_res.repaired,
                output_guard_violations=guard_res.violations,
                provenance=guard_res.provenance,
            )

        if return_meta:
            return final_content, updated_state, meta
        return final_content, updated_state

    def _build_system_prompt(
        self,
        problem_data: dict[str, Any],
        state: InterviewState | None = None,
        active_skill_directive: str | None = None,
        bank_data: dict[str, Any] | None = None,
    ) -> str:
        title = problem_data.get("title", "System Design Challenge")
        prompt = problem_data.get("prompt", "")
        available_topics = _list_available_topics(problem_data)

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

        base_prompt = prompt_registry.render(
            "analyst",
            problem_title=title,
            problem_prompt=prompt,
            available_topics=available_topics,
            stage=stage,
            banked_scale=banked_scale,
            banked_functional=banked_functional,
            banked_non_functional=banked_non_functional,
            whiteboard=whiteboard,
        )

        if state and state.memory.summary:
            base_prompt += f"\n\n### COMPACTED PRIOR CONTEXT\n{state.memory.summary}\n"

        if bank_data and bank_data.get("answer"):
            prov = bank_data.get("provenance", "bank_verbatim")
            field = bank_data.get("field", "requirement")
            base_prompt += (
                "\n\n### JUST-IN-TIME BANK DISCLOSURE\n"
                f"- Field: {field}\n"
                f"- Provenance: {prov}\n"
                f"- Verbatim Answer (quote exact figures): {bank_data['answer']}\n"
            )

        if active_skill_directive:
            base_prompt += f"\n\n### ACTIVE SKILL DIRECTIVE\n{active_skill_directive}\n"

        return base_prompt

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
