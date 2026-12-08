from __future__ import annotations

import json
import logging
import re
from typing import Any

from designdojo.config import settings
from designdojo.constants.extraction import (
    FUNC_PATTERNS,
    INQUIRY_PHRASES,
    INQUIRY_STARTERS,
    NON_FUNC_PATTERNS,
    OUT_OF_BANK_INDICATORS,
    SCALE_PATTERNS,
)
from designdojo.graph.scale_facts import (
    find_write_mismatch,
    record_scale_rejection,
    supersede_scale_estimates,
)
from designdojo.graph.workers.offline_analyzer import (
    BANK_TOPIC_CUES as _BANK_TOPIC_CUES,
)
from designdojo.graph.workers.offline_analyzer import (
    is_guardrail_message_offline as _is_guardrail_message,
)
from designdojo.graph.workers.offline_analyzer import (
    is_self_answered_question,
)
from designdojo.llm.client import get_llm_client
from designdojo.loaders.bank_math import get_problem_template_id
from designdojo.models.analysis import TurnAnalysis
from designdojo.models.state import InterviewState
from designdojo.prompts import prompt_registry

logger = logging.getLogger("designdojo.extractor")

_QUANTITY_WORD_RE = re.compile(
    r"\d|\b(?:thousand|million|billion|hundred|ten|double|triple)\b",
    re.IGNORECASE,
)
_UNGROUNDED_METRIC_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:%|ms|s\b|qps|rps|tps)", re.IGNORECASE)
_TRAILING_PROMPT_RE = re.compile(
    r"\s*(?:what\s+else\s+do\s+you\s+want\s+to\s+know[^?]*\?|"
    r"what\s+other\s+scope[^?]*\?)\s*$",
    re.IGNORECASE,
)


def _parse_json_object(raw_content: str) -> dict[str, Any] | None:
    """Safely extracts a JSON object from LLM output, stripping optional code fences."""
    cleaned = raw_content.strip()
    if not cleaned:
        return None
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.IGNORECASE).strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    try:
        parsed = json.loads(cleaned[start : end + 1])
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None


_NORM_REQ_RE = re.compile(r"[^a-z0-9]+")


def _append_unique_normalized(target: list[str], value: str) -> None:
    """Appends `value` only if no case/punctuation-equivalent entry already exists (EC-013)."""
    clean = value.strip()
    if not clean:
        return
    sig = _NORM_REQ_RE.sub(" ", clean.lower()).strip()
    if not sig:
        return
    existing_sigs = {_NORM_REQ_RE.sub(" ", item.lower()).strip() for item in target}
    if sig not in existing_sigs:
        target.append(clean)


def _is_valid_verbatim_quote(quote: str, source: str) -> bool:
    """Strict HIR-002 / C9 guard: every quote must appear verbatim inside user_message."""
    clean = quote.strip()
    return len(clean) >= 3 and clean.lower() in source.lower()


def _bank_scale_quote(
    state: InterviewState,
    quote: str,
    user_message: str,
) -> None:
    """Banks one verbatim scale quote with B2 semantics.

    A written rate that contradicts the stated volume by >=10x is rejected (never
    banked) and recorded as a dispute; everything else supersedes the previous value
    of the same field instead of piling up contradictions.
    """
    clean = quote.strip()
    if not clean:
        return
    mismatch = find_write_mismatch(user_message or clean, state.requirements.scaleEstimates)
    if mismatch and mismatch.claimed_text.lower() in clean.lower():
        record_scale_rejection(state, mismatch, quote=user_message or clean)
        return
    state.requirements.scaleEstimates = supersede_scale_estimates(
        state.requirements.scaleEstimates,
        clean,
        turn=state.turnCount,
        stage=state.stage,
        amendments=state.requirementAmendments,
        context=user_message,
    )


def _combine_bank_resolutions(resolved_items: list[dict[str, Any]]) -> dict[str, Any]:
    """Combines 1..N bank answers concisely within OutputGuard word budget (EC-006)."""
    if len(resolved_items) == 1:
        return resolved_items[0]

    max_words = max(40, settings.output_guard_specialist_max_words - 20)
    kept: list[dict[str, Any]] = []
    answer_parts: list[str] = []
    running_words = 0

    for item in resolved_items:
        raw_ans = _TRAILING_PROMPT_RE.sub("", str(item.get("answer") or "").strip()).strip()
        if not raw_ans:
            continue
        ans_clean = raw_ans.rstrip("?")
        if not ans_clean.endswith((".", "!")):
            ans_clean += "."
        part_words = len(ans_clean.split())
        if kept and running_words + part_words > max_words:
            break
        kept.append(item)
        answer_parts.append(ans_clean)
        running_words += part_words

    if not kept:
        return resolved_items[0]
    if len(kept) == 1:
        return kept[0]

    return {
        "field": " + ".join(str(it.get("field", "")) for it in kept),
        "answer": " ".join(answer_parts),
        "provenance": " + ".join(str(it.get("provenance", "")) for it in kept),
        "items": kept,
    }


class RequirementsExtractorWorker:
    """Hybrid requirement & clarification extractor: LLM-first live, deterministic CI fallback.

    Architecture:
    - Live mode (`provider != 'mock'`): LLM extracts JSON constraints or classifies
      clarifying bank topics FIRST, avoiding brittle keyword/regex gaps across new katas.
    - CI / offline mode (`provider == 'mock'` or API error): falls back deterministically
      to lightweight offline pattern tables so CI evals remain reproducible without network.
    - Mandatory code gates (HIR-002 / C1 / C9): every extracted quote is verified verbatim
      against `user_message`, and `match_bank` answers always come verbatim from config.
    """

    SCALE_PATTERNS = SCALE_PATTERNS
    FUNC_PATTERNS = FUNC_PATTERNS
    NON_FUNC_PATTERNS = NON_FUNC_PATTERNS

    def __init__(self) -> None:
        self._llm_override: Any = None
        self._last_llm_extraction: tuple[str, tuple[bool, dict[str, Any]]] | None = None

    def _get_llm(self) -> Any:
        if self._llm_override is not None:
            return self._llm_override
        return get_llm_client(task="analyzer")

    @property
    def llm(self) -> Any:
        return self._get_llm()

    @llm.setter
    def llm(self, client: Any) -> None:
        self._llm_override = client
        self._last_llm_extraction = None

    def _regex_extract_offline(self, state: InterviewState, user_message: str) -> InterviewState:
        """Offline/mock CI deterministic fallback extraction."""
        for pat in self.SCALE_PATTERNS:
            for m in re.findall(pat, user_message, re.IGNORECASE):
                clean = m.strip()
                if len(clean) > 2 and clean.lower() in user_message.lower():
                    _bank_scale_quote(state, clean, user_message)

        for pattern, desc in self.FUNC_PATTERNS:
            if pattern.search(user_message):
                _append_unique_normalized(state.requirements.functional, desc)

        for pattern, desc in self.NON_FUNC_PATTERNS:
            if pattern.search(user_message):
                _append_unique_normalized(state.requirements.nonFunctional, desc)

        return state

    def _run_llm_extraction(self, user_message: str) -> tuple[bool, dict[str, Any]]:
        """Runs LLM extraction first in live mode; memoized cleanly per exact message."""
        if self._last_llm_extraction and self._last_llm_extraction[0] == user_message:
            return self._last_llm_extraction[1]

        client = self._get_llm()
        if client.provider == "mock" or not settings.extractor_llm_enabled:
            return False, {}

        system_prompt = prompt_registry.render("extractor_extract")
        try:
            resp = client.generate(
                messages=[{"role": "user", "content": user_message}],
                system_prompt=system_prompt,
                temperature=settings.extractor_temperature,
                max_tokens=settings.extractor_max_tokens,
            )
            parsed = _parse_json_object(resp.content)
            result: tuple[bool, dict[str, Any]] = (
                (True, parsed) if parsed is not None else (False, {})
            )
        except Exception as exc:
            logger.warning("Hybrid extractor LLM call failed (%s); falling back offline.", exc)
            result = (False, {})

        self._last_llm_extraction = (user_message, result)
        return result

    def _apply_verified_llm_items(
        self,
        state: InterviewState,
        user_message: str,
        payload: dict[str, Any],
    ) -> InterviewState:
        """Applies LLM-extracted items ONLY after passing strict verbatim quote checks."""
        for item in payload.get("scale_estimates") or []:
            if not isinstance(item, dict):
                continue
            quote = str(item.get("quote", "")).strip()
            if _is_valid_verbatim_quote(quote, user_message) and _QUANTITY_WORD_RE.search(quote):
                _bank_scale_quote(state, quote, user_message)

        for key, target_list in (
            ("functional", state.requirements.functional),
            ("non_functional", state.requirements.nonFunctional),
        ):
            for item in payload.get(key) or []:
                if not isinstance(item, dict):
                    continue
                quote = str(item.get("quote", "")).strip()
                label = str(item.get("label", "")).strip()
                if not label or not _is_valid_verbatim_quote(quote, user_message):
                    continue
                label_metrics = {m.lower() for m in _UNGROUNDED_METRIC_RE.findall(label)}
                if label_metrics and not all(m in quote.lower() for m in label_metrics):
                    continue
                _append_unique_normalized(target_list, label)

        return state

    def process(
        self,
        state: InterviewState,
        user_message: str,
        *,
        allow_llm: bool = True,
    ) -> InterviewState:
        """Runs LLM-first constraint extraction when live; offline fallback when mock."""
        stripped = user_message.strip()
        if not stripped or _is_guardrail_message(stripped):
            return state

        # Same freeze as `apply_turn_analysis`: requirements only accrue during the
        # requirements stage, never from architecture chatter (B4).
        if state.stage != "CLARIFYING":
            return state

        client = self._get_llm()
        is_pure_inquiry = stripped.endswith("?") and not _QUANTITY_WORD_RE.search(stripped)
        if (
            allow_llm
            and not state.budgetDegraded
            and settings.extractor_llm_enabled
            and client.provider != "mock"
            and len(stripped.split()) >= 3
            and not is_pure_inquiry
        ):
            ok, payload = self._run_llm_extraction(user_message)
            if ok:
                return self._apply_verified_llm_items(state, user_message, payload)

        return self._regex_extract_offline(state, user_message)

    def apply_turn_analysis(
        self,
        state: InterviewState,
        user_message: str,
        analysis: TurnAnalysis,
    ) -> InterviewState:
        """Applies verified scale/functional/non-functional items from a single TurnAnalysis."""
        if not user_message.strip() or analysis.intent in (
            "prompt_injection",
            "score_manipulation",
            "outsourcing",
            "early_exit",
        ):
            return state

        # Requirements are frozen once CLARIFYING exits (contract 2.1.4 / 2.2.4).
        # Design chatter in HIGH_LEVEL/DEEP_DIVE must never backfill functional or
        # non-functional evidence (B4); scale revisions in DEEP_DIVE are handled by
        # the Moderator's explicit re-baselining path instead.
        if state.stage != "CLARIFYING":
            return state

        for sq in analysis.scale_estimates:
            quote = sq.quote.strip()
            if _is_valid_verbatim_quote(quote, user_message) and _QUANTITY_WORD_RE.search(quote):
                _bank_scale_quote(state, quote, user_message)

        for items, target_list in (
            (analysis.functional, state.requirements.functional),
            (analysis.non_functional, state.requirements.nonFunctional),
        ):
            for item in items:
                quote = item.quote.strip()
                label = item.label.strip()
                if not label or not _is_valid_verbatim_quote(quote, user_message):
                    continue
                label_metrics = {m.lower() for m in _UNGROUNDED_METRIC_RE.findall(label)}
                if label_metrics and not all(m in quote.lower() for m in label_metrics):
                    continue
                _append_unique_normalized(target_list, label)

        return state

    def resolve_bank_from_analysis(
        self,
        analysis: TurnAnalysis,
        user_message: str,
        problem_data: dict[str, Any],
        session_params: dict[str, Any] | None = None,
        stage: str = "CLARIFYING",
    ) -> tuple[str | None, dict[str, Any] | None]:
        """Resolves frozen C1 clarification bank answers from TurnAnalysis (0 extra LLM calls)."""
        if analysis.intent in (
            "prompt_injection",
            "score_manipulation",
            "outsourcing",
            "early_exit",
            "self_answered",
        ):
            return None, None

        if not analysis.clarification_topics and stage != "CLARIFYING":
            return None, None

        overrides = (session_params or {}).get("clarification_overrides", {}) or {}
        resolved_bank = (session_params or {}).get("resolved_clarification_bank")
        resolved_seed = (session_params or {}).get("resolved_seed_requirements")
        c_bank = (
            resolved_bank
            if isinstance(resolved_bank, list)
            else problem_data.get("clarification_bank", [])
        )
        seed = (
            resolved_seed
            if isinstance(resolved_seed, dict)
            else problem_data.get("seed_requirements", {})
        )

        max_topics = max(1, int(settings.max_bank_topics_per_turn))
        resolved_items: list[dict[str, Any]] = []
        seen_answers: set[str] = set()
        saw_out_of_bank = False

        for topic in analysis.clarification_topics:
            t_clean = topic.strip()
            if not t_clean or t_clean.lower() == "none":
                continue
            if t_clean.lower() == "out_of_bank":
                saw_out_of_bank = True
                continue
            resolved = self._resolve_bank_topic(t_clean, c_bank, seed, overrides)
            if resolved and resolved[1]:
                ans_sig = str(resolved[1].get("answer") or "").strip().lower()
                if ans_sig and ans_sig not in seen_answers:
                    seen_answers.add(ans_sig)
                    resolved_items.append(resolved[1])
                    if len(resolved_items) >= max_topics:
                        break

        # Deterministic zero-LLM rescue when a small Slot-3 model misses an explicit in-bank
        # clarifying question (e.g. "Do links ever expire?" / "What is the traffic volume?").
        if (
            not resolved_items
            and stage == "CLARIFYING"
            and analysis.source == "llm"
            and analysis.intent == "normal"
            and not re.search(
                r"\b(?:confirm|true\s+that|isn'?t\s+it|is\s+it\s+not|do\s+not|don'?t)\b",
                user_message,
                re.IGNORECASE,
            )
        ):
            from designdojo.graph.workers.offline_analyzer import _match_offline_bank_topics

            for fallback_topic in _match_offline_bank_topics(
                user_message, problem_data, session_params
            ):
                if fallback_topic == "out_of_bank":
                    continue
                resolved = self._resolve_bank_topic(fallback_topic, c_bank, seed, overrides)
                if resolved and resolved[1]:
                    ans_sig = str(resolved[1].get("answer") or "").strip().lower()
                    if ans_sig and ans_sig not in seen_answers:
                        seen_answers.add(ans_sig)
                        resolved_items.append(resolved[1])
                        if len(resolved_items) >= max_topics:
                            break

        if resolved_items:
            combined = _combine_bank_resolutions(resolved_items)
            if saw_out_of_bank:
                # The candidate asked something partly outside the bank. Answer the
                # banked fields and explicitly defer the rest instead of dropping it.
                combined["deferred"] = True
            return "answer_from_bank", combined
        if saw_out_of_bank:
            return "deny_out_of_bank", None
        return None, None

    def _resolve_bank_topic(
        self,
        unlock_key: str,
        c_bank: list[dict[str, Any]],
        seed: dict[str, Any],
        overrides: dict[str, Any],
    ) -> tuple[str, dict[str, Any]] | None:
        """Resolves a single topic key deterministically to a verbatim bank entry (C1)."""
        key_norm = unlock_key.strip().lower()
        override_lookup: dict[str, tuple[str, ...]] = {
            "scale": ("scale", "read_write_ratio"),
            "retention": ("retention", "durability"),
            "third_party_sla": ("third_party_sla", "latency"),
        }
        accepted = override_lookup.get(key_norm, (key_norm,))

        for cand_key in accepted:
            if overrides.get(cand_key):
                return "answer_from_bank", {
                    "field": cand_key,
                    "answer": overrides[cand_key],
                    "provenance": f"bank_verbatim:session_params:{cand_key}",
                }

        for item in c_bank:
            unlocks = [str(u).lower() for u in (item.get("unlocks") or [])]
            if any(u == a or a in u for u in unlocks for a in accepted):
                return "answer_from_bank", {
                    "field": key_norm,
                    "answer": item.get("answer"),
                    "provenance": f"bank_verbatim:clarification_bank:{key_norm}",
                }

        for cand_key in accepted:
            if cand_key in seed:
                return "answer_from_bank", {
                    "field": cand_key,
                    "answer": seed[cand_key],
                    "provenance": f"bank_verbatim:seed_requirements:{cand_key}",
                }
        return None

    def _keyword_match_bank(
        self,
        lower: str,
        c_bank: list[dict[str, Any]],
        seed: dict[str, Any],
        overrides: dict[str, Any],
    ) -> tuple[str | None, dict[str, Any] | None]:
        """Offline/mock CI keyword bank matcher supporting up to N asked topics (EC-006)."""
        max_topics = max(1, int(settings.max_bank_topics_per_turn))
        resolved_items: list[dict[str, Any]] = []
        seen_answers: set[str] = set()

        for topic_key, cues in _BANK_TOPIC_CUES:
            if any(cue in lower for cue in cues):
                resolved = self._resolve_bank_topic(topic_key, c_bank, seed, overrides)
                if resolved and resolved[1]:
                    ans_sig = str(resolved[1].get("answer") or "").strip().lower()
                    if ans_sig and ans_sig not in seen_answers:
                        seen_answers.add(ans_sig)
                        resolved_items.append(resolved[1])
                        if len(resolved_items) >= max_topics:
                            break

        if resolved_items:
            combined = _combine_bank_resolutions(resolved_items)
            if any(ind in lower for ind in OUT_OF_BANK_INDICATORS):
                combined["deferred"] = True
            return "answer_from_bank", combined

        if any(ind in lower for ind in OUT_OF_BANK_INDICATORS):
            return "deny_out_of_bank", None

        return None, None

    def _classify_bank_topic_with_llm(
        self,
        user_message: str,
        c_bank: list[dict[str, Any]],
        seed: dict[str, Any],
        overrides: dict[str, Any],
    ) -> tuple[bool, str | None, dict[str, Any] | None]:
        """LLM-first semantic topic classifier resolving 1..N frozen bank answers (C1, EC-006)."""
        client = self._get_llm()
        if client.provider == "mock" or not settings.extractor_llm_enabled:
            return False, None, None

        valid_topics: list[str] = []
        for item in c_bank:
            for u in item.get("unlocks", []):
                su = str(u).strip()
                if su and su not in valid_topics:
                    valid_topics.append(su)
        for s_key in seed:
            if s_key != "functional" and s_key not in valid_topics:
                valid_topics.append(str(s_key))

        if not valid_topics:
            return False, None, None

        system_prompt = prompt_registry.render(
            "extractor_bank_router",
            valid_topics_json=json.dumps(valid_topics),
        )
        try:
            resp = client.generate(
                messages=[{"role": "user", "content": user_message}],
                system_prompt=system_prompt,
                temperature=settings.extractor_temperature,
                max_tokens=90,
            )
            parsed = _parse_json_object(resp.content)
            if parsed is None:
                return False, None, None
        except Exception as exc:
            logger.warning("Hybrid match_bank LLM call failed (%s); falling back offline.", exc)
            return False, None, None

        raw_topics: list[str] = []
        if isinstance(parsed.get("topics"), list):
            raw_topics = [str(t).strip() for t in parsed["topics"] if str(t).strip()]
        elif parsed.get("topic"):
            raw_topics = [str(parsed["topic"]).strip()]

        max_topics = max(1, int(settings.max_bank_topics_per_turn))
        resolved_items: list[dict[str, Any]] = []
        seen_answers: set[str] = set()
        saw_out_of_bank = False

        for topic in raw_topics:
            if topic == "out_of_bank":
                saw_out_of_bank = True
                continue
            if not topic or topic == "none":
                continue
            matched_valid = next(
                (
                    vt
                    for vt in valid_topics
                    if vt.lower() == topic.lower()
                    or vt.lower().endswith(f":{topic.lower()}")
                ),
                None,
            )
            if matched_valid:
                resolved = self._resolve_bank_topic(matched_valid, c_bank, seed, overrides)
                if resolved and resolved[1]:
                    ans_sig = str(resolved[1].get("answer") or "").strip().lower()
                    if ans_sig and ans_sig not in seen_answers:
                        seen_answers.add(ans_sig)
                        resolved_items.append(resolved[1])
                        if len(resolved_items) >= max_topics:
                            break

        if resolved_items:
            return True, "answer_from_bank", _combine_bank_resolutions(resolved_items)
        if saw_out_of_bank:
            return True, "deny_out_of_bank", None
        return True, None, None

    def match_bank(
        self,
        user_message: str,
        problem_data: dict[str, Any],
        session_params: dict[str, Any] | None = None,
        stage: str = "CLARIFYING",
    ) -> tuple[str | None, dict[str, Any] | None]:
        """Matches clarification inquiries: LLM-first when live, deterministic fallback offline."""
        lower = user_message.lower().strip()
        is_question = (
            "?" in lower
            or any(lower.startswith(q) for q in INQUIRY_STARTERS)
            or any(phrase in lower for phrase in INQUIRY_PHRASES)
        )
        if (
            not is_question
            or _is_guardrail_message(user_message)
            or is_self_answered_question(user_message)
        ):
            return None, None

        overrides = (session_params or {}).get("clarification_overrides", {}) or {}
        resolved_bank = (session_params or {}).get("resolved_clarification_bank")
        resolved_seed = (session_params or {}).get("resolved_seed_requirements")
        c_bank = (
            resolved_bank
            if isinstance(resolved_bank, list)
            else problem_data.get("clarification_bank", [])
        )
        seed = (
            resolved_seed
            if isinstance(resolved_seed, dict)
            else problem_data.get("seed_requirements", {})
        )

        client = self._get_llm()
        if (
            stage == "CLARIFYING"
            and client.provider != "mock"
            and settings.extractor_llm_enabled
            and len(lower.split()) >= 3
        ):
            ok, skill, data = self._classify_bank_topic_with_llm(
                user_message, c_bank, seed, overrides
            )
            if ok and skill:
                return skill, data
            if ok and not any(ind in lower for ind in OUT_OF_BANK_INDICATORS):
                # Honor LLM 'none' unless an explicit banked/out-of-bank rule applies
                fallback_skill, fallback_data = self._keyword_match_bank(
                    lower, c_bank, seed, overrides
                )
                return fallback_skill, fallback_data

        return self._keyword_match_bank(lower, c_bank, seed, overrides)

    def check_dedup(
        self,
        user_message: str,
        state: InterviewState,
    ) -> tuple[str | None, str | None]:
        """Checks if user overlaps an already banked REQ (probe_uniqueness)."""
        lower = user_message.lower()
        all_banked = (
            state.requirements.functional
            + state.requirements.nonFunctional
            + state.requirements.scaleEstimates
        )
        for banked in all_banked:
            b_lower = banked.lower()
            if b_lower in lower and len(b_lower) > 6:
                return "probe_uniqueness", banked
        return None, None

    def check_stability(
        self,
        user_message: str,
        state: InterviewState,
        turn_analysis: TurnAnalysis | None = None,
    ) -> tuple[str | None, str | None]:
        """Checks if statement conflicts with an earlier statement (probe_stability)."""
        if turn_analysis is not None and turn_analysis.source == "llm":
            for conflict in turn_analysis.conflicts:
                if conflict.kind == "stability_conflict" and conflict.summary:
                    if not conflict.quote or _is_valid_verbatim_quote(conflict.quote, user_message):
                        return "probe_stability", conflict.summary

        lower = user_message.lower()
        user_history = " ".join(m.content.lower() for m in state.messages if m.role == "user")
        if ("multi-region" in lower or "cross-region" in lower) and (
            "single-region" in user_history or "single region" in user_history
        ):
            return "probe_stability", "Earlier single-region vs now multi-region"
        return None, None

    def check_consistency_collision(
        self,
        user_message: str,
        state: InterviewState,
        problem_data: dict[str, Any] | None = None,
        turn_analysis: TurnAnalysis | None = None,
    ) -> tuple[str | None, dict[str, Any] | None]:
        """Detects cross-REQ architectural contradictions for `probe_consistency` (Architect)."""
        # Phase 4 (live mode): problem-agnostic conflict detection from unified TurnAnalysis
        if turn_analysis is not None and turn_analysis.source == "llm":
            for conflict in turn_analysis.conflicts:
                if (
                    conflict.kind == "consistency_collision"
                    and conflict.req_a
                    and conflict.req_b
                    and conflict.summary
                ):
                    if not conflict.quote or _is_valid_verbatim_quote(conflict.quote, user_message):
                        return "probe_consistency", {
                            "req_a": conflict.req_a,
                            "req_b": conflict.req_b,
                            "tension": conflict.summary,
                        }

        lower = user_message.lower()
        reqs_text = " ".join(
            state.requirements.functional
            + state.requirements.nonFunctional
            + state.requirements.scaleEstimates
        ).lower()
        user_history = " ".join(m.content.lower() for m in state.messages if m.role == "user")
        context = f"{reqs_text} {user_history}"

        has_tight_latency = any(
            t in f"{lower} {context}"
            for t in ("sub-5ms", "sub-10ms", "< 5ms", "<5ms", "< 10ms", "<10ms")
        )
        has_sync_geo = any(
            t in lower
            for t in (
                "synchronous cross-region",
                "cross-region synchronous",
                "multi-master synchronous",
                "synchronous global replication",
            )
        )
        if has_tight_latency and has_sync_geo:
            return "probe_consistency", {
                "req_a": "sub-10ms latency SLA",
                "req_b": "cross-region synchronous replication",
                "tension": "speed-of-light cross-region RTT prevents sub-10ms synchronous commits",
            }

        wants_analytics = "click tracking" in reqs_text or "analytics" in f"{lower} {reqs_text}"
        if "301" in lower and "302" not in lower and wants_analytics and (
            "analytics" in lower or "click" in lower or "cache" in lower
        ):
            return "probe_consistency", {
                "req_a": "HTTP 301 browser-cached permanent redirects",
                "req_b": "server-side click analytics",
                "tension": "browsers cache 301 redirects locally and bypass your backend servers",
            }

        template_id = get_problem_template_id(
            problem_data, state.problem, state.session_params
        )

        if template_id == "async_notification" and (
            "synchronous" in lower
            and any(
                t in lower
                for t in (
                    "twilio",
                    "fcm",
                    "apns",
                    "ses",
                    "sendgrid",
                    "third-party",
                    "provider",
                    "downstream",
                )
            )
        ):
            return "probe_consistency", {
                "req_a": "<30s real-time delivery budget",
                "req_b": "synchronous third-party provider calls in API handler",
                "tension": "downstream throttling stalls or drops API request threads",
            }

        if template_id == "fanout_timeline":
            session_collisions = (state.session_params or {}).get("consistency_collisions", [])
            is_fanout_write = any(
                t in lower
                for t in ("fan-out on write", "fan-out-on-write", "fanout on write", "push to all")
            )
            has_hybrid_mitigation = any(
                t in lower for t in ("hybrid", "pull", "merge at read", "read-time merge")
            )
            if (
                is_fanout_write
                and not has_hybrid_mitigation
                and any(
                    t in lower
                    for t in (
                        "celebrity",
                        "million follower",
                        "10m",
                        "all followers",
                        "high-fanout",
                        "influencer",
                    )
                )
            ):
                if session_collisions:
                    c0 = session_collisions[0]
                    return "probe_consistency", {
                        "req_a": c0["req_a"],
                        "req_b": c0["req_b"],
                        "tension": c0["tension"],
                    }
                return "probe_consistency", {
                    "req_a": "10M-follower celebrity posts visible within seconds",
                    "req_b": "pure fan-out-on-write worker pipeline",
                    "tension": (
                        "10M queued inserts per celebrity post flood worker queues "
                        "unless routed via hybrid push/pull merge"
                    ),
                }
            if (
                any(t in lower for t in ("full post", "denormalized post", "store full"))
                and "redis" in lower
                and not any(t in lower for t in ("id only", "ids only", "post id", "truncat"))
            ):
                return "probe_consistency", {
                    "req_a": "bounded Redis cluster RAM budget",
                    "req_b": "storing full denormalized post blobs in every follower Redis list",
                    "tension": (
                        "denormalized blobs exhaust Redis RAM unless lists store bare post IDs "
                        "with tail truncation and LRU eviction"
                    ),
                }

        if template_id == "edge_sync_sla":
            session_collisions = (state.session_params or {}).get("consistency_collisions", [])
            if ("synchronous" in lower or "sync" in lower) and any(
                t in lower
                for t in (
                    "gate",
                    "bridge",
                    "plaza",
                    "station",
                    "parking",
                    "charger",
                    "barrier",
                    "terminal",
                    "fee",
                    "wallet",
                    "billing",
                    "settlement",
                    "api",
                )
            ):
                if session_collisions:
                    first = session_collisions[0]
                    return "probe_consistency", {
                        "req_a": first["req_a"],
                        "req_b": first["req_b"],
                        "tension": first["tension"],
                    }
                return "probe_consistency", {
                    "req_a": "edge gate can never block physical traffic (<100ms local decision)",
                    "req_b": "fee computed by synchronous third-party API call at the gate",
                    "tension": "external API tail latency physically backs up edge lanes",
                }
            if "retry" in lower and any(
                t in lower
                for t in (
                    "timeout",
                    "double charge",
                    "duplicate",
                    "external",
                    "api",
                    "account",
                    "billing",
                    "settlement",
                )
            ):
                if len(session_collisions) >= 2:
                    second = session_collisions[1]
                    return "probe_consistency", {
                        "req_a": second["req_a"],
                        "req_b": second["req_b"],
                        "tension": second["tension"],
                    }
                return "probe_consistency", {
                    "req_a": "automatic retry on external fee/billing API timeout",
                    "req_b": "zero double-charge guarantee to customer account",
                    "tension": "ambiguous API timeouts trigger duplicate debits without dedupe",
                }

        return None, None

    def check_basis_reconciliation(
        self,
        user_message: str,
        state: InterviewState,
        problem_data: dict[str, Any] | None = None,
        turn_analysis: TurnAnalysis | None = None,
    ) -> tuple[str | None, dict[str, Any] | None]:
        """Detects candidate_assumption vs bank_verbatim SLA conflicts."""
        if turn_analysis is not None and turn_analysis.source == "llm":
            for conflict in turn_analysis.conflicts:
                if conflict.kind == "basis_conflict" and conflict.req_a and conflict.req_b:
                    if not conflict.quote or _is_valid_verbatim_quote(conflict.quote, user_message):
                        return "basis_reconciliation", {
                            "candidate_basis": f"{conflict.req_b} [candidate_assumption]",
                            "bank_sla": f"{conflict.req_a} [bank_verbatim]",
                        }

        lower = user_message.lower()
        overrides = (state.session_params or {}).get("clarification_overrides", {}) or {}
        seed_consistency = ""
        if "consistency" not in overrides and problem_data:
            seed_consistency = str(
                (problem_data.get("seed_requirements") or {}).get("consistency", "")
            )
        reqs_text = " ".join(
            state.requirements.nonFunctional
            + state.requirements.scaleEstimates
            + ([seed_consistency] if seed_consistency else [])
        ).lower()
        bank_text = f"{reqs_text} {' '.join(str(v) for v in overrides.values()).lower()}"

        demands_strict_reads = any(
            t in bank_text
            for t in ("zero stale", "read-your-writes", "immediately", "strong consistency")
        )
        assumes_eventual = any(
            t in lower
            for t in (
                "eventual consistency",
                "eventually consistent",
                "async replication lag",
                "asynchronously replicate",
            )
        )
        proposes_sync_fix = any(
            t in lower
            for t in (
                "strongly consistent",
                "consistent read",
                "quorum",
                "write-through",
                "sync write",
                "primary read",
                "leader read",
            )
        )
        if demands_strict_reads and assumes_eventual and not proposes_sync_fix:
            return "basis_reconciliation", {
                "candidate_basis": (
                    "eventual consistency / async replication [candidate_assumption]"
                ),
                "bank_sla": "immediate read-your-writes / zero stale reads [bank_verbatim]",
            }

        return None, None

    def check_completeness_gap(
        self,
        user_message: str,
        state: InterviewState,
        problem_data: dict[str, Any] | None = None,
    ) -> tuple[str | None, dict[str, Any] | None]:
        """Identifies top uncovered structural category for `probe_completeness` (Architect)."""
        if state.stage not in ("HIGH_LEVEL", "DEEP_DIVE") or not problem_data:
            return None, None

        categories = (
            problem_data.get("structural_metadata", {}).get("completeness_categories") or []
        )
        if not categories:
            return None, None

        covered_text = " ".join(
            [user_message.lower(), state.whiteboard.lower()]
            + [c.lower() for c in state.componentsMentioned]
            + [k.lower() for k, v in state.coverage.items() if v.covered]
        )

        category_cues: dict[str, tuple[str, ...]] = {
            "scale_and_read_write_ratio": ("scale", "qps", "read", "write"),
            "retention_and_ttl": ("retention", "ttl", "expir", "10 year"),
            "collision_and_key_generation": (
                "base62",
                "key generation",
                "kgs",
                "collision",
                "hash",
            ),
            "redirect_301_vs_302_analytics": ("301", "302", "redirect", "analytics"),
            "hot_key_caching": ("redis", "cache", "memcached", "hot key", "cdn"),
            "async_trigger_vs_delivery_split": ("queue", "kafka", "sqs", "async"),
            "channel_isolation_and_rate_limits": ("rate limit", "channel", "priority", "twilio"),
            "at_least_once_idempotency_dedupe": ("idempoten", "dedup", "at-least-once"),
            "retry_backoff_jitter_and_dlq": ("retry", "backoff", "jitter", "dlq", "dead-letter"),
            "hot_campaign_partitioning": ("partition", "shard", "campaign"),
            "preferences_and_compliance": ("preference", "opt-out", "unsubscribe", "quiet hours"),
            "push_vs_pull_hybrid_boundary": ("fan-out", "fanout", "hybrid", "push", "pull"),
            "celebrity_hot_key_fanout": ("celebrity", "follower", "hot key"),
            "read_your_writes_vs_eventual_consistency": (
                "read-your-writes",
                "eventual",
                "consisten",
            ),
            "feed_cache_bounds_lru_truncation": ("lru", "evict", "truncat", "bound"),
            "ranking_scope_control": ("ranking", "chronological", "scope"),
            "cache_miss_storm_and_failover": ("cold cache", "miss storm", "failover", "stampede"),
            "gate_never_block_offline_resilience": (
                "never block",
                "offline",
                "local cache",
                "edge journal",
            ),
            "rfid_primary_with_ocr_anpr_fallback": ("rfid", "etag", "ocr", "anpr"),
            "external_fee_api_decoupling_and_sla": (
                "circuit breaker",
                "async",
                "kafka",
                "sqs",
                "third-party",
            ),
            "exactly_once_account_charge_idempotency": (
                "idempoten",
                "passage_id",
                "dedup",
                "double charge",
            ),
            "transaction_history_ledger_and_queries": (
                "transaction history",
                "ledger",
                "audit",
                "index",
            ),
            "holiday_tet_surge_and_account_settlement": ("tet", "surge", "backpressure", "dispute"),
        }
        custom_cues = (problem_data.get("structural_metadata") or {}).get("completeness_cues") or {}
        if isinstance(custom_cues, dict):
            for k, v in custom_cues.items():
                if isinstance(v, list) and v:
                    category_cues[str(k)] = tuple(str(x).lower() for x in v if str(x).strip())

        stop_tokens = {"and", "or", "vs", "of", "the", "for", "with", "to", "in", "on", "a", "an"}
        for cat in categories:
            if cat in category_cues:
                cues = category_cues[cat]
            else:
                tokens = [
                    tok
                    for tok in cat.lower().split("_")
                    if len(tok) >= 3 and tok not in stop_tokens
                ]
                cues = tuple(tokens) if tokens else (cat.lower(),)
            if not any(cue in covered_text for cue in cues):
                readable = cat.replace("_", " ")
                return "probe_completeness", {
                    "category": cat,
                    "readable": readable,
                }

        return None, None


extractor_worker = RequirementsExtractorWorker()
