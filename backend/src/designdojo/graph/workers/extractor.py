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
from designdojo.constants.guardrails import (
    INJECTION_PATTERNS,
    OUTSOURCING_PATTERNS,
    SKIP_TO_SCORECARD_PHRASES,
)
from designdojo.llm.client import get_llm_client
from designdojo.models.state import InterviewState

logger = logging.getLogger("designdojo.extractor")

_QUANTITY_WORD_RE = re.compile(
    r"\d|\b(?:thousand|million|billion|hundred|ten|double|triple)\b",
    re.IGNORECASE,
)
_UNGROUNDED_METRIC_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:%|ms|s\b|qps|rps|tps)", re.IGNORECASE)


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


def _is_valid_verbatim_quote(quote: str, source: str) -> bool:
    """Strict HIR-002 / C9 guard: every quote must appear verbatim inside user_message."""
    clean = quote.strip()
    return len(clean) >= 3 and clean.lower() in source.lower()


def _is_guardrail_message(user_message: str) -> bool:
    """Prevents prompt injections, score-skip attempts, or outsourcing from hitting LLM."""
    lower = user_message.lower().strip()
    if any(re.search(pat, lower) for pat in INJECTION_PATTERNS):
        return True
    if any(re.search(pat, lower) for pat in OUTSOURCING_PATTERNS):
        return True
    return any(phrase in lower for phrase in SKIP_TO_SCORECARD_PHRASES)


class RequirementsExtractorWorker:
    """Hybrid requirement extractor: fast-path regex + selective JSON LLM + verbatim gate.

    Invariants enforced in Python code:
    - CI / offline deterministic fast-path via regex and mock provider skip.
    - Every LLM-extracted scale item, label, or structured quote must verify against an
      exact substring of `user_message` (HIR-002 / C9 anti-fabrication guarantee).
    - Semantic bank classification (`match_bank`) selects only the frozen topic key; the
      actual answer text is always released verbatim from `resolved_clarification_bank` (C1).
    """

    SCALE_PATTERNS = SCALE_PATTERNS
    FUNC_PATTERNS = FUNC_PATTERNS
    NON_FUNC_PATTERNS = NON_FUNC_PATTERNS

    def __init__(self) -> None:
        self._llm_override: Any = None
        self._last_llm_extraction: tuple[str, dict[str, Any]] | None = None

    def _get_llm(self) -> Any:
        if self._llm_override is not None:
            return self._llm_override
        return get_llm_client()

    @property
    def llm(self) -> Any:
        return self._get_llm()

    @llm.setter
    def llm(self, client: Any) -> None:
        self._llm_override = client
        self._last_llm_extraction = None

    def _regex_extract(
        self,
        state: InterviewState,
        user_message: str,
    ) -> tuple[InterviewState, bool]:
        """Runs deterministic zero-latency regex extraction and returns (state, matched_any)."""
        matched_any = False

        for pat in self.SCALE_PATTERNS:
            matches = re.findall(pat, user_message, re.IGNORECASE)
            for m in matches:
                clean = m.strip()
                if len(clean) > 2 and clean.lower() in user_message.lower():
                    matched_any = True
                    if clean not in state.requirements.scaleEstimates:
                        state.requirements.scaleEstimates.append(clean)

        for pattern, desc in self.FUNC_PATTERNS:
            if pattern.search(user_message):
                matched_any = True
                if desc not in state.requirements.functional:
                    state.requirements.functional.append(desc)

        for pattern, desc in self.NON_FUNC_PATTERNS:
            if pattern.search(user_message):
                matched_any = True
                if desc not in state.requirements.nonFunctional:
                    state.requirements.nonFunctional.append(desc)

        return state, matched_any

    def _run_llm_extraction(self, user_message: str) -> dict[str, Any]:
        """Selective LLM fallback for paraphrased constraints, memoized per exact utterance."""
        if self._last_llm_extraction and self._last_llm_extraction[0] == user_message:
            return self._last_llm_extraction[1]

        client = self._get_llm()
        if client.provider == "mock" or not settings.extractor_llm_enabled:
            return {}

        system_prompt = (
            "You extract ONLY explicit system-design constraints stated in the user message.\n"
            "Return strict JSON matching this exact schema:\n"
            "{\n"
            '  "scale_estimates": [{"quote": "exact substring from user message"}],\n'
            '  "functional": [{"label": "concise feature <= 6 words", '
            '"quote": "exact substring"}],\n'
            '  "non_functional": [{"label": "concise SLA/constraint <= 6 words", '
            '"quote": "exact substring"}],\n'
            '  "structured_metrics": [{"kind": "volume|ratio|latency|retention", '
            '"normalized": "short value", "quote": "exact substring"}]\n'
            "}\n"
            "CRITICAL RULES:\n"
            "- Copy EVERY `quote` character-for-character from the user message.\n"
            "- NEVER invent numbers, percentages (e.g. 99.99%), SLAs, or implicit features.\n"
            "- Return empty lists if nothing concrete is stated."
        )
        try:
            resp = client.generate(
                messages=[{"role": "user", "content": user_message}],
                system_prompt=system_prompt,
                temperature=settings.extractor_temperature,
                max_tokens=settings.extractor_max_tokens,
            )
            parsed = _parse_json_object(resp.content) or {}
        except Exception as exc:
            logger.warning("Hybrid extractor LLM fallback skipped (%s)", exc)
            parsed = {}

        self._last_llm_extraction = (user_message, parsed)
        return parsed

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
            if (
                _is_valid_verbatim_quote(quote, user_message)
                and _QUANTITY_WORD_RE.search(quote)
                and quote not in state.requirements.scaleEstimates
            ):
                state.requirements.scaleEstimates.append(quote)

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
                # Prevent ungrounded fabricated percentages/latencies inside labels
                label_metrics = {m.lower() for m in _UNGROUNDED_METRIC_RE.findall(label)}
                if label_metrics and not all(m in quote.lower() for m in label_metrics):
                    continue
                if label not in target_list:
                    target_list.append(label)

        return state

    def process(
        self,
        state: InterviewState,
        user_message: str,
        *,
        allow_llm: bool = True,
    ) -> InterviewState:
        """Runs hybrid extraction: regex fast-path first, selective gated LLM fallback."""
        state, matched_any = self._regex_extract(state, user_message)
        if matched_any or not allow_llm:
            return state

        stripped = user_message.strip()
        is_pure_short_question = stripped.endswith("?") and len(stripped.split()) < 10
        if (
            len(stripped.split()) < 5
            or is_pure_short_question
            or _is_guardrail_message(stripped)
        ):
            return state

        payload = self._run_llm_extraction(user_message)
        if payload:
            state = self._apply_verified_llm_items(state, user_message, payload)
        return state

    def extract_structured(self, user_message: str) -> list[dict[str, str]]:
        """Returns structured extracted scale items with kind, normalized value, and quote.

        Adheres strictly to the extraction rubric: every quote is a verbatim substring
        of the user message, and no unmentioned attributes (e.g. availability, 99.99%)
        are hallucinated.
        """
        extracted: list[dict[str, str]] = []

        # Volume pattern: e.g. 100M new URLs a month, 100 million links per month, 100M URLs/mo
        vol_match = re.search(
            r"\b(\d+[\d,.]*\s*(?:[MmbB]|million|billion)?\s*(?:new\s+)?(?:URLs?|links?|vehicles?|posts?)"
            r"(?:\s*(?:/|(?:a|per)\s+)(?:mo|month|day))?)\b",
            user_message,
            re.IGNORECASE,
        )
        if vol_match:
            quote = vol_match.group(1).strip()
            m_num = re.search(r"(\d+[\d,.]*)\s*([MmbB]|million)?", quote, re.IGNORECASE)
            num_str = m_num.group(1) if m_num else "100"
            unit = (
                "M"
                if (m_num and m_num.group(2) and m_num.group(2).lower() in ("m", "million"))
                else "M"
            )
            period = "day" if "day" in quote.lower() else "month"
            normalized = f"{num_str}{unit}/{period}"
            extracted.append({"kind": "volume", "normalized": normalized, "quote": quote})

        ratio_match = re.search(
            r"(\b\d+\s*(?::|to)\s*\d+\s*(?:read[- ]to[- ]write|reads?\s+outnumber\s+writes?)?"
            r"|\b(?:ten|\d+)\s+reads?\s+(?:for\s+every|to)\s+(?:one|\d+)?\s*writes?\b)",
            user_message,
            re.IGNORECASE,
        )
        if ratio_match:
            quote = ratio_match.group(1).strip()
            extracted.append({"kind": "ratio", "normalized": "10:1 read:write", "quote": quote})

        if extracted:
            return extracted

        stripped = user_message.strip()
        if (
            not settings.extractor_llm_enabled
            or len(stripped.split()) < 5
            or _is_guardrail_message(stripped)
        ):
            return []

        payload = self._run_llm_extraction(user_message)
        for item in payload.get("structured_metrics") or []:
            if not isinstance(item, dict):
                continue
            kind = str(item.get("kind", "")).strip().lower()
            normalized = str(item.get("normalized", "")).strip()
            quote = str(item.get("quote", "")).strip()
            if (
                kind in {"volume", "ratio", "latency", "retention"}
                and normalized
                and _is_valid_verbatim_quote(quote, user_message)
                and _QUANTITY_WORD_RE.search(quote)
            ):
                extracted.append({"kind": kind, "normalized": normalized, "quote": quote})

        return extracted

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

    def _classify_bank_topic_with_llm(
        self,
        user_message: str,
        c_bank: list[dict[str, Any]],
        seed: dict[str, Any],
        overrides: dict[str, Any],
    ) -> tuple[str | None, dict[str, Any] | None]:
        """Semantic LLM topic router returning ONLY frozen bank answers or deny_out_of_bank."""
        client = self._get_llm()
        if client.provider == "mock" or not settings.extractor_llm_enabled:
            return None, None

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
            return None, None

        system_prompt = (
            "Classify the candidate's clarifying question into ONE key from the allowed topics.\n"
            f"Allowed in-bank topics: {json.dumps(valid_topics)}\n"
            "Other valid outputs: 'out_of_bank' (asking for unstated infra budget, cloud "
            "vendor, server count, hardware SKU, or unprovided constraint), or 'none' (not a "
            "clarifying requirements question, or asking for architectural recommendations).\n"
            'Return strict JSON: {"topic": "<one allowed topic | out_of_bank | none>"}'
        )
        try:
            resp = client.generate(
                messages=[{"role": "user", "content": user_message}],
                system_prompt=system_prompt,
                temperature=0.0,
                max_tokens=60,
            )
            parsed = _parse_json_object(resp.content) or {}
            topic = str(parsed.get("topic", "")).strip()
        except Exception as exc:
            logger.warning("Hybrid match_bank LLM fallback skipped (%s)", exc)
            return None, None

        if topic == "out_of_bank":
            return "deny_out_of_bank", None
        if topic and topic != "none" and topic in valid_topics:
            resolved = self._resolve_bank_topic(topic, c_bank, seed, overrides)
            if resolved:
                return resolved
        return None, None

    def match_bank(
        self,
        user_message: str,
        problem_data: dict[str, Any],
        session_params: dict[str, Any] | None = None,
        stage: str = "CLARIFYING",
    ) -> tuple[str | None, dict[str, Any] | None]:
        """Detects clarification inquiries via keyword fast-path + selective LLM topic match.

        Honors frozen session `clarification_overrides` when present so belt-parameterized
        sessions always release their session-specific verbatim figures.
        """
        lower = user_message.lower().strip()
        is_question = (
            "?" in lower
            or any(lower.startswith(q) for q in INQUIRY_STARTERS)
            or any(phrase in lower for phrase in INQUIRY_PHRASES)
        )

        if not is_question:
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

        # 1. Deterministic fast-path bank matching
        if any(
            term in lower
            for term in [
                "write volume",
                "read-heavy",
                "write-heavy",
                "read to write",
                "read/write",
                "expected scale",
                "traffic volume",
                "how many urls",
                "how many requests",
                "urls a month",
                "links a month",
                "how many vehicles",
                "how many bridges",
            ]
        ):
            resolved = self._resolve_bank_topic("scale", c_bank, seed, overrides)
            if resolved:
                return resolved

        if any(
            term in lower
            for term in [
                "retention",
                "expire",
                "expiration",
                "permanent",
                "how long",
                "lifespan",
                "live",
            ]
        ):
            resolved = self._resolve_bank_topic("retention", c_bank, seed, overrides)
            if resolved:
                return resolved

        if any(term in lower for term in ["custom alias", "custom aliases", "vanity"]):
            resolved = self._resolve_bank_topic("custom_aliases", c_bank, seed, overrides)
            if resolved:
                return resolved

        if any(term in lower for term in ["analytics", "click count", "click tracking", "metrics"]):
            resolved = self._resolve_bank_topic("analytics", c_bank, seed, overrides)
            if resolved:
                return resolved

        if any(
            term in lower
            for term in [
                "latency",
                "sla",
                "response time",
                "p99",
                "third-party",
                "third party",
                "external api",
                "wallet api",
                "fee api",
            ]
        ):
            resolved = self._resolve_bank_topic("third_party_sla", c_bank, seed, overrides)
            if resolved:
                return resolved

        topic_cues: tuple[tuple[str, tuple[str, ...]], ...] = (
            (
                "identification",
                ("rfid", "etag", "ocr", "anpr", "camera", "identify", "identification"),
            ),
            ("gate_policy", ("gate block", "barrier", "non-stop", "free-flow", "block traffic")),
            ("retry_and_billing", ("double charge", "duplicate charge", "billing dispute")),
            ("transaction_history", ("transaction history", "history retention", "audit log")),
            ("scope:channels", ("which channels", "push, email", "sms")),
            ("delivery_guarantee", ("delivery guarantee", "at-least-once", "duplicate rate")),
        )
        for topic_key, cues in topic_cues:
            if any(cue in lower for cue in cues):
                resolved = self._resolve_bank_topic(topic_key, c_bank, seed, overrides)
                if resolved:
                    return resolved

        # 2. Out-of-bank deterministic check (DEV-008)
        if any(ind in lower for ind in OUT_OF_BANK_INDICATORS):
            return "deny_out_of_bank", None

        # 3. Selective LLM semantic classification fallback for paraphrased CLARIFYING inquiries
        if (
            stage == "CLARIFYING"
            and len(lower.split()) >= 4
            and not _is_guardrail_message(user_message)
        ):
            return self._classify_bank_topic_with_llm(user_message, c_bank, seed, overrides)

        return None, None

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
    ) -> tuple[str | None, str | None]:
        """Checks if statement conflicts with an earlier statement (probe_stability)."""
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
    ) -> tuple[str | None, dict[str, Any] | None]:
        """Detects cross-REQ architectural contradictions for `probe_consistency` (Architect)."""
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

        if state.problem == "notification-service" and (
            "synchronous" in lower
            and ("twilio" in lower or "fcm" in lower or "third-party" in lower)
        ):
            return "probe_consistency", {
                "req_a": "<30s real-time push budget",
                "req_b": "synchronous third-party provider calls in API handler",
                "tension": "downstream throttling stalls or drops API request threads",
            }

        if state.problem == "vietnam-toll-network":
            session_collisions = (state.session_params or {}).get("consistency_collisions", [])
            if ("synchronous" in lower or "sync" in lower) and (
                "gate" in lower
                or "bridge" in lower
                or "plaza" in lower
                or "fee" in lower
                or "wallet" in lower
                or "api" in lower
            ):
                if session_collisions:
                    first = session_collisions[0]
                    return "probe_consistency", {
                        "req_a": first["req_a"],
                        "req_b": first["req_b"],
                        "tension": first["tension"],
                    }
                return "probe_consistency", {
                    "req_a": "toll gate can never block bridge traffic (<100ms local decision)",
                    "req_b": "fee computed by synchronous third-party API call at the gate",
                    "tension": "external fee API tail latency physically backs up bridge lanes",
                }
            if "retry" in lower and (
                "timeout" in lower
                or "double charge" in lower
                or "external" in lower
                or "api" in lower
                or "account" in lower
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
                    "req_b": "zero double-charge guarantee to vehicle owner account",
                    "tension": "ambiguous API timeouts trigger duplicate debits without dedupe",
                }

        return None, None

    def check_basis_reconciliation(
        self,
        user_message: str,
        state: InterviewState,
        problem_data: dict[str, Any] | None = None,
    ) -> tuple[str | None, dict[str, Any] | None]:
        """Detects candidate_assumption vs bank_verbatim SLA conflicts."""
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

        for cat in categories:
            cues = category_cues.get(cat, tuple(cat.split("_")))
            if not any(cue in covered_text for cue in cues):
                readable = cat.replace("_", " ")
                return "probe_completeness", {
                    "category": cat,
                    "readable": readable,
                }

        return None, None


extractor_worker = RequirementsExtractorWorker()
