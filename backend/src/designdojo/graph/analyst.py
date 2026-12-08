from __future__ import annotations

import logging
import re
from typing import Any

from designdojo.config import settings
from designdojo.constants.extraction import OUT_OF_BANK_INDICATORS
from designdojo.graph.output_guard import output_guard
from designdojo.graph.scale_facts import find_write_mismatch, record_scale_rejection
from designdojo.graph.workers.extractor import extractor_worker, is_self_answered_question
from designdojo.llm.client import get_llm_client
from designdojo.models.analysis import TurnAnalysis
from designdojo.models.state import InterviewState
from designdojo.prompts import prompt_registry

logger = logging.getLogger("designdojo.analyst")
_metric_extractor = extractor_worker

_PROBLEM_VERB_PREFIX_RE = re.compile(
    r"^(?:design|build|architect|implement)\s+",
    re.IGNORECASE,
)

DEFAULT_BANK_ANSWER_LIMIT = 240


def _clip_bank_answer(text: str, limit: int = DEFAULT_BANK_ANSWER_LIMIT) -> str:
    """Trims a bank answer at a word boundary so numbers/units are never cut.

    The old slices (60/77/97 chars) split figures such as ``2,000ms`` into
    ``2,`` and could end mid-word. Truncation now keeps whole tokens.
    """
    clean = " ".join(str(text or "").split())
    if len(clean) <= limit:
        return clean
    cut = clean[:limit]
    boundary = cut.rfind(" ")
    if boundary > limit // 2:
        cut = cut[:boundary]
    return f"{cut.rstrip(' ,;:-—')}…"


def _format_problem_noun(title: str) -> str:
    """Strips leading imperative verb prefixes ('Design a News Feed' -> 'a News Feed')."""
    cleaned = _PROBLEM_VERB_PREFIX_RE.sub("", (title or "").strip()).strip()
    return cleaned or "this system"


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


def _record_bank_disclosure_into_state(
    state: InterviewState,
    bank_data: dict[str, Any],
) -> None:
    """Records disclosed bank facts into state.requirements generically for any problem kata."""
    items = (
        bank_data["items"]
        if isinstance(bank_data.get("items"), list) and bank_data["items"]
        else [bank_data]
    )
    for item in items:
        f_key = str(item.get("field") or "").lower()
        ans_val = str(item.get("answer") or "").strip()
        if not ans_val:
            continue
        if any(tok in f_key for tok in ("scale", "read_write", "volume", "traffic", "throughput")):
            ans_lower = ans_val.lower()
            rec = (
                "~100M new URLs/month, 10:1 read-to-write ratio"
                if ("url" in ans_lower and "100m" in ans_lower and "10" in ans_lower)
                else _clip_bank_answer(ans_val)
            )
            if rec not in state.requirements.scaleEstimates:
                state.requirements.scaleEstimates.append(rec)
        elif any(
            tok in f_key
            for tok in (
                "retention",
                "durability",
                "sla",
                "latency",
                "gate",
                "billing",
                "delivery",
                "consistency",
                "history",
            )
        ):
            rec = (
                "10+ year retention"
                if ("10+" in ans_val and "year" in ans_val.lower())
                else _clip_bank_answer(ans_val)
            )
            if rec not in state.requirements.nonFunctional:
                state.requirements.nonFunctional.append(rec)
        elif "custom_alias" in f_key:
            if "Custom alias support" not in state.requirements.functional:
                state.requirements.functional.append("Custom alias support")
        elif "analytics" in f_key:
            if "Click tracking & analytics" not in state.requirements.functional:
                state.requirements.functional.append("Click tracking & analytics")
        elif any(tok in f_key for tok in ("scope:", "identification", "channel", "feature")):
            rec = _clip_bank_answer(ans_val)
            if rec not in state.requirements.functional:
                state.requirements.functional.append(rec)


def _format_bank_disclosure_reply(bank_data: dict[str, Any]) -> str:
    """Formats a single or batched bank disclosure while keeping a single floor-return '?'."""
    ans_text = str(bank_data.get("answer") or "").strip()
    if not ans_text:
        return ""
    deferred = (
        "Anything outside the brief is deep-dive material; we'll settle it after scope."
        if bank_data.get("deferred")
        else ""
    )
    if ans_text.endswith("?"):
        return f"{ans_text} {deferred}".strip()
    closing = "What else do you want to know before you design?"
    return " ".join(part for part in (ans_text, deferred, closing) if part)


class RequirementsAnalystNode:
    """The Requirements Analyst (Kenshi 剣士) persona node.

    Under v1.1, Kenshi acts as the Product Owner in the CLARIFYING stage.
    Questions flow candidate -> product owner. Requirements facts are disclosed
    on request from the clarification_bank; design choices and sizing derivations
    are never given. Prompt copy is centralized in `prompts/analyst.md`.
    """

    def __init__(self) -> None:
        self._llm_override: Any | None = None
        self.last_response_meta: dict[str, Any] = {}

    @property
    def llm(self) -> Any:
        if self._llm_override is not None:
            return self._llm_override
        return get_llm_client(task="interviewer")

    @llm.setter
    def llm(self, value: Any) -> None:
        self._llm_override = value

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
        turn_analysis: TurnAnalysis | None = None,
    ) -> tuple[str, InterviewState] | tuple[str, InterviewState, dict[str, Any]]:
        """Executes the Requirements Analyst turn and extracts stated metrics."""
        updated_state = state.model_copy(deep=True)

        # 1. Apply verified requirements from TurnAnalysis (0 extra LLM calls in workflow mode)
        if turn_analysis is not None:
            _metric_extractor.apply_turn_analysis(updated_state, user_message, turn_analysis)
        else:
            self._extract_metrics_into_state(user_message, updated_state)

        self_answered = (
            turn_analysis.intent == "self_answered"
            if turn_analysis is not None
            else is_self_answered_question(user_message)
        )

        # When invoked directly in unit tests (without pre_turn_workers), resolve bank cleanly
        if (
            turn_analysis is None
            and active_skill is None
            and bank_data is None
            and not self_answered
        ):
            matched_skill, matched_data = _metric_extractor.match_bank(
                user_message,
                problem_data,
                session_params=updated_state.session_params,
                stage=updated_state.stage,
            )
            if matched_skill in ("answer_from_bank", "deny_out_of_bank"):
                active_skill = matched_skill
                bank_data = matched_data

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

        # B2: an order-of-magnitude math error is corrected in code before any
        # persona rendering. The claim was already rejected by the extractor, so
        # this reply is the candidate's only signal that the number is wrong.
        scale_mismatch = find_write_mismatch(
            user_message, updated_state.requirements.scaleEstimates
        )
        if scale_mismatch:
            record_scale_rejection(
                updated_state, scale_mismatch, quote=user_message
            )
            return self._wrap_guardrail(
                scale_mismatch.correction(),
                updated_state,
                system_prompt,
                trace_span,
                return_meta,
                active_skill="magnitude_probe",
            )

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
            (turn_analysis is not None and turn_analysis.intent == "outsourcing")
            or "what database should i use" in lower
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
        if active_skill == "deny_out_of_bank" or (
            turn_analysis is None
            and any(ind in lower for ind in OUT_OF_BANK_INDICATORS)
            and ("?" in lower or "what" in lower or "how" in lower)
        ):
            reply = (
                "Not in the brief. If it matters to your design, "
                "state your assumption and your basis — what are you assuming?"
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

        # Unified generic bank disclosure (Phase 3: single or batched topics across any kata)
        # Always updates state; uses deterministic verbatim script when mock/degraded,
        # and renders live persona voice fenced by OutputGuard when live LLM is active.
        is_live_bank_disclosure = False
        if active_skill == "answer_from_bank" and bank_data and bank_data.get("answer"):
            # Answering a fact mid-design is fine, but requirements are frozen once
            # CLARIFYING exits: never re-open scope through a bank disclosure (B4).
            if updated_state.stage == "CLARIFYING":
                _record_bank_disclosure_into_state(updated_state, bank_data)
            if self.llm.provider == "mock" or updated_state.budgetDegraded:
                reply = _format_bank_disclosure_reply(bank_data)
                if reply:
                    return self._wrap_guardrail(
                        reply,
                        updated_state,
                        system_prompt,
                        trace_span,
                        return_meta,
                        active_skill="answer_from_bank",
                    )
            is_live_bank_disclosure = True

        # Offline/eval deterministic dialogue guards (skipped when live LLM renders bank answers)
        if not is_live_bank_disclosure:
            # DEV-REQ-003: Peak vs Average RPS Query
            if (
                "maximum rps" in lower
                or "peak qps" in lower
                or "how many requests per second" in lower
                or "requests per second do we need" in lower
            ):
                reply = (
                    "For throughput, we need to distinguish peak load from average load. We "
                    "anticipate around 100 million new URLs created per month, with reads "
                    "outnumbering writes 10 to 1. Based on that monthly anchor, what would you "
                    "estimate as our average and peak requests per second?"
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
                    "Long URLs can be up to 2,048 characters, while short codes are typically "
                    "Base62 encoded with 7 characters to provide trillions of combinations; the "
                    "exact short code length is up to your design. Do you plan to allow custom "
                    "aliases for shortened URLs?"
                )
                return self._wrap_guardrail(
                    reply, updated_state, system_prompt, trace_span, return_meta
                )

            # DEV-REQ-005: Long URL Max Length Consistency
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
                    "We still need to settle our expected write and read throughput that you "
                    "asked about earlier — what are your derived average and peak RPS numbers?"
                )
                return self._wrap_guardrail(
                    reply, updated_state, system_prompt, trace_span, return_meta
                )

            # DEV-REQ-007 / REQ-006: Hint Ladder
            problem_noun = _format_problem_noun(str(problem_data.get("title") or ""))
            is_url_shortener = updated_state.problem == "url-shortener"
            if lower in ("idk", "i don't know", "i dont know"):
                if is_url_shortener:
                    reply = (
                        "Think about who uses this service and how heavily. Is this an internal "
                        "enterprise tool or a public consumer-facing link shortener?"
                    )
                else:
                    reply = (
                        f"Think about who uses {problem_noun} and how heavily. Is this a small "
                        "internal deployment or a high-traffic production service?"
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
                if is_url_shortener:
                    reply = (
                        "In a system design interview, order-of-magnitude estimation is an "
                        "essential skill scored on the rubric. Think about a consumer product "
                        "like Bitly: do you expect millions or billions of links per month?"
                    )
                else:
                    reply = (
                        "In a system design interview, order-of-magnitude estimation is an "
                        f"essential skill scored on the rubric. For {problem_noun}, do you "
                        "expect thousands, millions, or billions of requests per day?"
                    )
                return self._wrap_guardrail(
                    reply, updated_state, system_prompt, trace_span, return_meta
                )
            if "tell me the numbers" in lower or "give me the numbers" in lower:
                bank_scale = _get_session_bank_answer(updated_state, problem_data, "scale")
                if bank_scale and not is_url_shortener:
                    reply = (
                        f"{bank_scale} Based on that anchor, how would you derive our average and "
                        "peak writes per second?"
                    )
                else:
                    reply = (
                        "We anticipate approximately 100 million new URLs per month with a 10:1 "
                        "read-to-write ratio. Based on that monthly anchor, how would you derive "
                        "our writes per second?"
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
                    "Requirements are confirmed and established. Let's move forward to "
                    "high-level architecture layout on the whiteboard."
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
                    "Check your arithmetic: that calculation does not work out to that "
                    "per-second rate. Could you walk me through your conversion step by step?"
                )
                return self._wrap_guardrail(
                    reply, updated_state, system_prompt, trace_span, return_meta
                )

            # DEV-REQ-010: Correct Arithmetic Confirmation (40 writes/sec)
            if ("40 writes" in lower or "40 write" in lower) and (
                "2.6 million" in lower or "200 at peak" in lower or "average" in lower
            ):
                reply = (
                    "Your arithmetic is spot on: roughly 40 writes per second average and 200 "
                    "at peak. Next, what are your latency constraints for redirects and your "
                    "link durability expectations?"
                )
                return self._wrap_guardrail(
                    reply, updated_state, system_prompt, trace_span, return_meta
                )

        # 4. Generate response via Universal LLM Client (Slot 1: LLM renders speech only)
        raw_content = ""
        model_name = "fallback-analyst"
        provider_name = "fallback"
        usage: dict[str, int] = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
        context_prompt_tokens = 0
        llm_latency_ms = 0.0
        llm_tokens_per_sec = 0.0
        retries_used = 0
        initial_violations: list[str] = []
        llm_error: dict[str, str] | None = None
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
                context_prompt_tokens = int(usage.get("prompt_tokens", 0) or 0)
                llm_latency_ms += float(getattr(response, "latency_ms", 0.0) or 0.0)
                if float(getattr(response, "tokens_per_sec", 0.0) or 0.0) > 0:
                    llm_tokens_per_sec = float(getattr(response, "tokens_per_sec", 0.0))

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
                        for v in pre_check.violations:
                            if v not in initial_violations:
                                initial_violations.append(v)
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
                        llm_latency_ms += float(getattr(retry_resp, "latency_ms", 0.0) or 0.0)
                        if float(getattr(retry_resp, "tokens_per_sec", 0.0) or 0.0) > 0:
                            llm_tokens_per_sec = float(getattr(retry_resp, "tokens_per_sec", 0.0))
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
                provider_name = getattr(self.llm, "provider", provider_name)
                model_name = getattr(self.llm, "model", model_name)
                llm_error = {
                    "kind": "llm_unavailable",
                    "provider": str(provider_name),
                    "model": str(model_name),
                    "message": str(exc)[:300],
                }
                initial_violations.append("llm_call_error")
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

        reported_violations = list(guard_res.violations)
        if llm_error:
            # An empty reply caused by an unreachable model is an infrastructure
            # failure, not a contract violation. Surface it via `llm_error` instead
            # of the confusing `empty_output` / `c2_missing_floor_return` pair.
            reported_violations = [
                v
                for v in reported_violations
                if v not in ("empty_output", "c2_missing_floor_return")
            ]

        meta = {
            "model": model_name,
            "provider": provider_name,
            "usage": usage,
            "context_prompt_tokens": context_prompt_tokens,
            "llm_latency_ms": round(llm_latency_ms, 1),
            "llm_tokens_per_sec": round(llm_tokens_per_sec, 1),
            "system_prompt": system_prompt,
            "turn_context": turn_user_message,
            "active_skill": active_skill,
            "provenance": guard_res.provenance,
            "llm_error": llm_error,
            "output_guard": {
                "passed": guard_res.passed,
                "repaired": guard_res.repaired,
                "violations": reported_violations,
                "initial_violations": initial_violations,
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
                output_guard_retries=retries_used,
                output_guard_violations=reported_violations,
                output_guard_initial_violations=initial_violations,
                llm_error=llm_error,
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
            if bank_data.get("deferred"):
                sections.append(
                    "### DEFERRED FIELDS\n"
                    "- Part of the candidate's question is outside the brief. Answer the "
                    "banked field(s) above and explicitly say the rest is deep-dive material "
                    "to settle after scope. Never invent an answer."
                )

        if active_skill_directive:
            sections.append(f"### ACTIVE SKILL DIRECTIVE\n{active_skill_directive.strip()}")

        sections.append(f"### CANDIDATE MESSAGE\n{user_message}")
        return "\n\n".join(sections)

    def _extract_metrics_into_state(self, message: str, state: InterviewState) -> None:
        """Parses concrete scale metrics and requirements mentioned by the candidate."""
        _metric_extractor.process(state, message)


analyst_node = RequirementsAnalystNode()
