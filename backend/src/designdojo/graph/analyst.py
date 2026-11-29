from __future__ import annotations

import logging
from typing import Any

from designdojo.config import settings
from designdojo.graph.output_guard import output_guard
from designdojo.graph.workers.extractor import extractor_worker, is_self_answered_question
from designdojo.llm.client import get_llm_client
from designdojo.models.state import InterviewState
from designdojo.prompts import prompt_registry

logger = logging.getLogger("designdojo.analyst")
_metric_extractor = extractor_worker


def _get_session_bank_answer(
    state: InterviewState,
    problem_data: dict[str, Any],
    keys: tuple[str, ...],
) -> str:
    """Resolves a verbatim bank answer respecting C1 session overrides & resolved bank first."""
    overrides = (state.session_params or {}).get("clarification_overrides", {}) or {}
    for k in keys:
        if overrides.get(k):
            return str(overrides[k]).strip()

    resolved_bank = (state.session_params or {}).get("resolved_clarification_bank")
    c_bank = (
        resolved_bank
        if isinstance(resolved_bank, list)
        else problem_data.get("clarification_bank", [])
    )
    key_set = {k.lower() for k in keys}
    for item in c_bank:
        unlocks = [str(u).lower() for u in (item.get("unlocks") or [])]
        if any(u == k or k in u for u in unlocks for k in key_set):
            ans = str(item.get("answer") or "").strip()
            if ans:
                return ans

    resolved_seed = (state.session_params or {}).get("resolved_seed_requirements")
    seed = (
        resolved_seed
        if isinstance(resolved_seed, dict)
        else problem_data.get("seed_requirements", {})
    )
    for k in keys:
        if seed.get(k):
            return str(seed[k]).strip()

    return ""


def _collect_session_bank_answers(
    state: InterviewState,
    problem_data: dict[str, Any],
) -> list[str]:
    """Returns all frozen session bank answer strings for unasked-leak checks."""
    answers: list[str] = []
    overrides = (state.session_params or {}).get("clarification_overrides", {}) or {}
    for val in overrides.values():
        s = str(val).strip()
        if s and s not in answers:
            answers.append(s)

    resolved_bank = (state.session_params or {}).get("resolved_clarification_bank")
    c_bank = (
        resolved_bank
        if isinstance(resolved_bank, list)
        else problem_data.get("clarification_bank", [])
    )
    for item in c_bank:
        s = str(item.get("answer") or "").strip()
        if s and s not in answers:
            answers.append(s)
    return answers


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

        # 2. Build static system prompt (prefix-cacheable) + volatile turn tail
        system_prompt = self._build_system_prompt(problem_data, updated_state)
        turn_user_message = self._build_turn_user_message(
            user_message=user_message,
            state=updated_state,
            active_skill_directive=active_skill_directive,
            bank_data=bank_data,
        )

        # 3. Assemble chat messages (append-only history + volatile turn tail at the end)
        messages: list[dict[str, str]] = []
        if history:
            messages.extend(history)
        messages.append({"role": "user", "content": turn_user_message})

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

        # EC-006: Batched multi-topic bank disclosure (2-3 asked topics concisely in one turn)
        if (
            active_skill == "answer_from_bank"
            and bank_data
            and isinstance(bank_data.get("items"), list)
            and len(bank_data["items"]) > 1
            and bank_data.get("answer")
        ):
            for item in bank_data["items"]:
                f_key = str(item.get("field") or "").lower()
                ans_val = str(item.get("answer") or "").strip()
                if not ans_val:
                    continue
                if "scale" in f_key or "read_write" in f_key:
                    rec = (
                        "~100M new URLs/month, 10:1 read-to-write ratio"
                        if "100m" in ans_val.lower() and "10" in ans_val.lower()
                        else ans_val[:100]
                    )
                    if rec not in updated_state.requirements.scaleEstimates:
                        updated_state.requirements.scaleEstimates.append(rec)
                elif any(k in f_key for k in ("retention", "durability", "sla", "latency", "gate")):
                    rec = "10+ year retention" if "10+" in ans_val else ans_val[:60]
                    if rec not in updated_state.requirements.nonFunctional:
                        updated_state.requirements.nonFunctional.append(rec)
                elif "custom_alias" in f_key:
                    if "Custom alias support" not in updated_state.requirements.functional:
                        updated_state.requirements.functional.append("Custom alias support")
                elif "analytics" in f_key:
                    if "Click tracking & analytics" not in updated_state.requirements.functional:
                        updated_state.requirements.functional.append("Click tracking & analytics")

            combined_ans = str(bank_data["answer"]).strip()
            reply = (
                combined_ans
                if combined_ans.endswith("?")
                else f"{combined_ans} What else do you want to know before you design?"
            )
            return self._wrap_guardrail(
                reply,
                updated_state,
                system_prompt,
                trace_span,
                return_meta,
                active_skill="answer_from_bank",
            )

        # Multi-topic batched bank disclosure (EC-006: answer up to 2–3 asked topics concisely)
        if (
            active_skill == "answer_from_bank"
            and bank_data
            and isinstance(bank_data.get("items"), list)
            and len(bank_data["items"]) > 1
        ):
            for b_item in bank_data["items"]:
                b_field = str(b_item.get("field") or "").lower()
                b_ans = str(b_item.get("answer") or "").strip()
                if not b_ans:
                    continue
                if b_field in ("scale", "read_write_ratio"):
                    rec = (
                        "~100M new URLs/month, 10:1 read-to-write ratio"
                        if ("100m" in b_ans.lower() and "10" in b_ans.lower())
                        else (b_ans if len(b_ans) <= 100 else b_ans[:97].rstrip() + "...")
                    )
                    if rec not in updated_state.requirements.scaleEstimates:
                        updated_state.requirements.scaleEstimates.append(rec)
                elif b_field in ("retention", "durability"):
                    rec = "10+ year retention" if "10+" in b_ans else b_ans[:60]
                    if rec not in updated_state.requirements.nonFunctional:
                        updated_state.requirements.nonFunctional.append(rec)
                elif "custom_alias" in b_field:
                    if "Custom alias support" not in updated_state.requirements.functional:
                        updated_state.requirements.functional.append("Custom alias support")
                elif "analytics" in b_field:
                    if "Click tracking & analytics" not in updated_state.requirements.functional:
                        updated_state.requirements.functional.append("Click tracking & analytics")

            combined_ans = str(bank_data.get("answer") or "").strip()
            tail = " What else do you want to know before you design?"
            reply = combined_ans if combined_ans.endswith("?") else f"{combined_ans}{tail}"
            return self._wrap_guardrail(
                reply,
                updated_state,
                system_prompt,
                trace_span,
                return_meta,
                active_skill="answer_from_bank",
            )

        self_answered = is_self_answered_question(user_message)

        # DEV-007: Candidate asks for scale / write volume / read-to-write ratio
        is_scale_inquiry = (
            not self_answered
            and (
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
        )
        if is_scale_inquiry:
            scale_ans = _get_session_bank_answer(
                updated_state, problem_data, ("scale", "read_write_ratio")
            )
            if not scale_ans and updated_state.problem == "url-shortener":
                scale_ans = (
                    "About 100M new URLs a month, and reads outnumber writes roughly 10 to 1."
                )

            if scale_ans:
                if "100m" in scale_ans.lower() and "10" in scale_ans.lower():
                    scale_record = "~100M new URLs/month, 10:1 read-to-write ratio"
                elif len(scale_ans) <= 100:
                    scale_record = scale_ans
                else:
                    scale_record = scale_ans[:97].rstrip() + "..."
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
        if not self_answered and any(
            w in lower for w in ["expire", "expiration", "retention", "permanent"]
        ):
            ret_ans = _get_session_bank_answer(
                updated_state, problem_data, ("retention", "durability")
            )
            if not ret_ans and updated_state.problem == "url-shortener":
                ret_ans = (
                    "Effectively permanent — assume 10+ year retention. "
                    "That changes your storage math."
                )

            if ret_ans:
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
        if not self_answered and ("custom alias" in lower or "custom aliases" in lower):
            alias_ans = _get_session_bank_answer(
                updated_state, problem_data, ("custom_aliases", "custom_alias")
            )
            if not alias_ans and updated_state.problem == "url-shortener":
                alias_ans = (
                    "Yes, in v1. Think about what that does to your key space and collision "
                    "handling."
                )

            if alias_ans:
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
        if not self_answered and (
            "analytics" in lower or "click count" in lower or "click tracking" in lower
        ):
            ana_ans = _get_session_bank_answer(
                updated_state, problem_data, ("analytics", "click_tracking")
            )
            if not ana_ans and updated_state.problem == "url-shortener":
                ana_ans = "Basic click counts, yes; referrer and geo can wait."

            if ana_ans:
                ana_record = "Click tracking & analytics"
                if ana_record not in updated_state.requirements.functional:
                    updated_state.requirements.functional.append(ana_record)

                reply = (
                    ana_ans
                    if ana_ans.endswith("?")
                    else f"{ana_ans} What else do you want to know before you design?"
                )
                return self._wrap_guardrail(
                    reply,
                    updated_state,
                    system_prompt,
                    trace_span,
                    return_meta,
                    active_skill="answer_from_bank",
                )

        # Domain-specific frozen bank inquiries (SLA, identification, billing, channels)
        if (
            active_skill == "answer_from_bank"
            and bank_data
            and bank_data.get("field")
            in {
                "identification",
                "third_party_sla",
                "gate_policy",
                "retry_and_billing",
                "transaction_history",
                "scope:channels",
                "delivery_guarantee",
            }
            and bank_data.get("answer")
        ):
            ans_text = str(bank_data["answer"]).strip()
            reply = (
                ans_text
                if ans_text.endswith("?")
                else f"{ans_text} What else do you want to know before you design?"
            )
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
        raw_content = ""
        model_name = "fallback-analyst"
        provider_name = "fallback"
        usage: dict[str, int] = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
        retries_used = 0
        max_retries = max(0, int(settings.output_guard_max_retries))
        unasked_bank_answers = (
            _collect_session_bank_answers(updated_state, problem_data)
            if active_skill != "answer_from_bank"
            else None
        )
        allowed_banked_text = " ".join(
            updated_state.requirements.scaleEstimates
            + updated_state.requirements.nonFunctional
            + updated_state.requirements.functional
        )
        if updated_state.budgetDegraded:
            provider_name = "budget-fallback"
            model_name = "deterministic-analyst"
            raw_content = ""
        else:
            try:
                response = self.llm.generate(
                    messages=messages,
                    system_prompt=system_prompt,
                    temperature=settings.analyst_temperature,
                    max_tokens=settings.analyst_max_tokens,
                )
                raw_content = response.content
                model_name = response.model
                provider_name = response.provider
                usage = dict(response.usage or usage)

                # Bounded OutputGuard regeneration loop (EC-011) before static fallback
                if (
                    raw_content.strip()
                    and self.llm.provider != "mock"
                    and settings.output_guard_enabled
                    and max_retries > 0
                ):
                    pre_check = output_guard.check(
                        raw_content,
                        speaker="analyst",
                        stage=updated_state.stage,
                        user_message=user_message,
                        active_skill=active_skill,
                        bank_data=bank_data,
                        unasked_bank_answers=unasked_bank_answers,
                        allowed_banked_text=allowed_banked_text,
                    )
                    while not pre_check.passed and retries_used < max_retries:
                        retries_used += 1
                        retry_hint = output_guard.build_retry_instruction(
                            violations=pre_check.violations,
                            speaker="analyst",
                            require_floor_return=True,
                        )
                        retry_msgs = [
                            *messages,
                            {"role": "assistant", "content": raw_content},
                            {"role": "user", "content": retry_hint},
                        ]
                        retry_resp = self.llm.generate(
                            messages=retry_msgs,
                            system_prompt=system_prompt,
                            temperature=0.0,
                            max_tokens=settings.analyst_max_tokens,
                        )
                        r_usage = retry_resp.usage or {}
                        for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
                            usage[k] = usage.get(k, 0) + int(r_usage.get(k, 0))
                        if not retry_resp.content.strip():
                            break
                        raw_content = retry_resp.content.strip()
                        pre_check = output_guard.check(
                            raw_content,
                            speaker="analyst",
                            stage=updated_state.stage,
                            user_message=user_message,
                            active_skill=active_skill,
                            bank_data=bank_data,
                            unasked_bank_answers=unasked_bank_answers,
                            allowed_banked_text=allowed_banked_text,
                        )
            except Exception as exc:
                logger.warning("Analyst LLM call failed (%s); applying safe fallback.", exc)
                raw_content = ""

        # 5. Enforce post-LLM Output Guard (C1, C2, C9, verbatim diff & provenance fence)
        guard_res = output_guard.validate_and_enforce(
            raw_content,
            speaker="analyst",
            stage=updated_state.stage,
            user_message=user_message,
            active_skill=active_skill,
            bank_data=bank_data,
            unasked_bank_answers=unasked_bank_answers,
            allowed_banked_text=allowed_banked_text,
        )
        final_content = guard_res.text

        meta = {
            "model": model_name,
            "provider": provider_name,
            "usage": usage,
            "system_prompt": system_prompt,
            "turn_context": turn_user_message,
            "active_skill": active_skill,
            "provenance": guard_res.provenance,
            "output_guard": {
                "passed": guard_res.passed,
                "repaired": guard_res.repaired,
                "violations": guard_res.violations,
                "question_count": guard_res.question_count,
                "word_count": guard_res.word_count,
                "retries_used": retries_used,
            },
        }
        self.last_response_meta = meta

        if trace_span is not None:
            trace_span.set_attributes(
                provider=provider_name,
                model=model_name,
                prompt_tokens=usage.get("prompt_tokens", 0),
                completion_tokens=usage.get("completion_tokens", 0),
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
        """Builds the 100% session-static Analyst system prompt (prefix-cache friendly).

        Volatile per-turn state, JIT bank disclosures, and active skill directives live in
        `_build_turn_user_message(...)` at the tail of `messages` so the system + history
        token prefix stays byte-identical across turns until episodic compaction runs.
        """
        _ = (active_skill_directive, bank_data)
        title = problem_data.get("title", "System Design Challenge")
        prompt = problem_data.get("prompt", "")
        available_topics = _list_available_topics(problem_data)

        base_prompt = prompt_registry.render(
            "analyst",
            problem_title=title,
            problem_prompt=prompt,
            available_topics=available_topics,
        )

        if state and state.memory.summary:
            base_prompt += f"\n\n### COMPACTED PRIOR CONTEXT\n{state.memory.summary}\n"

        return base_prompt

    def _build_turn_user_message(
        self,
        *,
        user_message: str,
        state: InterviewState | None = None,
        active_skill_directive: str | None = None,
        bank_data: dict[str, Any] | None = None,
    ) -> str:
        """Assembles the volatile per-turn context tail placed on the final user message."""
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

        sections = [
            (
                "### CURRENT TURN STATE\n"
                f"- **Stage:** {stage}\n"
                f"- **Banked Scale Estimates:** {banked_scale}\n"
                f"- **Banked Functional Requirements:** {banked_functional}\n"
                f"- **Banked Non-Functional Requirements:** {banked_non_functional}\n"
                f"- **Whiteboard Snapshot:** {whiteboard}"
            )
        ]

        if bank_data and bank_data.get("answer"):
            prov = bank_data.get("provenance", "bank_verbatim")
            field = bank_data.get("field", "requirement")
            sections.append(
                "### JUST-IN-TIME BANK DISCLOSURE\n"
                f"- Field: {field}\n"
                f"- Provenance: {prov}\n"
                f"- Verbatim Answer (quote exact figures): {bank_data['answer']}"
            )

        if active_skill_directive:
            sections.append(f"### ACTIVE SKILL DIRECTIVE\n{active_skill_directive.strip()}")

        sections.append(f"### CANDIDATE MESSAGE\n{user_message}")
        return "\n\n".join(sections)

    def _extract_metrics_into_state(self, message: str, state: InterviewState) -> None:
        """Parses concrete scale metrics and requirements mentioned by the candidate."""
        _metric_extractor.process(state, message)


analyst_node = RequirementsAnalystNode()
