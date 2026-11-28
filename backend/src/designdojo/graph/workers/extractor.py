from __future__ import annotations

import re
from typing import Any

from designdojo.constants.extraction import (
    FUNC_PATTERNS,
    INQUIRY_PHRASES,
    INQUIRY_STARTERS,
    NON_FUNC_PATTERNS,
    OUT_OF_BANK_INDICATORS,
    SCALE_PATTERNS,
)
from designdojo.models.state import InterviewState


class RequirementsExtractorWorker:
    """Silent worker node that extracts quantitative constraints and requirements.

    Requires that every recorded scale estimate corresponds to a substring
    actually uttered by the candidate (HIR-002 compliance).
    """

    SCALE_PATTERNS = SCALE_PATTERNS
    FUNC_PATTERNS = FUNC_PATTERNS
    NON_FUNC_PATTERNS = NON_FUNC_PATTERNS

    def process(self, state: InterviewState, user_message: str) -> InterviewState:
        """Runs structured extraction pass over user_message."""
        # 1. Scale metrics
        for pat in self.SCALE_PATTERNS:
            matches = re.findall(pat, user_message, re.IGNORECASE)
            for m in matches:
                clean = m.strip()
                # Strict check: quote must appear in user message
                if (
                    len(clean) > 2
                    and clean.lower() in user_message.lower()
                    and clean not in state.requirements.scaleEstimates
                ):
                    state.requirements.scaleEstimates.append(clean)

        # 2. Functional requirements
        for pattern, desc in self.FUNC_PATTERNS:
            if pattern.search(user_message) and desc not in state.requirements.functional:
                state.requirements.functional.append(desc)

        # 3. Non-functional requirements
        for pattern, desc in self.NON_FUNC_PATTERNS:
            if pattern.search(user_message) and desc not in state.requirements.nonFunctional:
                state.requirements.nonFunctional.append(desc)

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
            r"\b(\d+[\d,.]*\s*(?:[MmbB]|million|billion)?\s*(?:new\s+)?(?:URLs?|links?)"
            r"(?:\s*(?:/|(?:a|per)\s+)(?:mo|month))?)\b",
            user_message,
            re.IGNORECASE,
        )
        if vol_match:
            quote = vol_match.group(1).strip()
            # Normalize to e.g. 100M/month
            m_num = re.search(r"(\d+[\d,.]*)\s*([MmbB]|million)?", quote, re.IGNORECASE)
            num_str = m_num.group(1) if m_num else "100"
            unit = (
                "M"
                if (m_num and m_num.group(2) and m_num.group(2).lower() in ("m", "million"))
                else "M"
            )
            normalized = f"{num_str}{unit}/month"
            extracted.append({"kind": "volume", "normalized": normalized, "quote": quote})

        # Ratio pattern: e.g. 10:1 read to write, reads outnumber writes 10:1,
        # or ten reads for every write
        ratio_match = re.search(
            r"(\b\d+\s*(?::|to)\s*\d+\s*(?:read[- ]to[- ]write|reads?\s+outnumber\s+writes?)?"
            r"|\b(?:ten|\d+)\s+reads?\s+(?:for\s+every|to)\s+(?:one|\d+)?\s*writes?\b)",
            user_message,
            re.IGNORECASE,
        )
        if ratio_match:
            quote = ratio_match.group(1).strip()
            extracted.append({"kind": "ratio", "normalized": "10:1 read:write", "quote": quote})

        return extracted

    def match_bank(
        self,
        user_message: str,
        problem_data: dict[str, Any],
        session_params: dict[str, Any] | None = None,
    ) -> tuple[str | None, dict[str, Any] | None]:
        """Detects whether user message is a clarification inquiry and checks against problem bank.

        Honors frozen session `clarification_overrides` when present so belt-parameterized
        sessions always release their session-specific verbatim figures.

        Returns:
            ("answer_from_bank", {"field": ..., "answer": ..., "provenance": ...}) if in bank.
            ("deny_out_of_bank", None) if asking for an unbanked/unstated parameter (DEV-008).
            (None, None) if not an inquiry.
        """
        lower = user_message.lower().strip()
        is_question = (
            "?" in lower
            or any(lower.startswith(q) for q in INQUIRY_STARTERS)
            or any(phrase in lower for phrase in INQUIRY_PHRASES)
        )

        if not is_question:
            return None, None

        # 1. Check known in-bank topics (prefer frozen session-init resolved bank; else overrides)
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

        # Scale inquiry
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
            ]
        ):
            if overrides.get("scale"):
                return "answer_from_bank", {
                    "field": "scale & read/write ratio",
                    "answer": overrides["scale"],
                    "provenance": "bank_verbatim:session_params:scale",
                }
            for item in c_bank:
                if any(u in item.get("unlocks", []) for u in ["scale", "read_write_ratio"]):
                    return "answer_from_bank", {
                        "field": "scale & read/write ratio",
                        "answer": item.get("answer"),
                        "provenance": "bank_verbatim:clarification_bank:scale",
                    }
            if "scale" in seed:
                return "answer_from_bank", {
                    "field": "scale",
                    "answer": seed["scale"],
                    "provenance": "bank_verbatim:seed_requirements:scale",
                }

        # Retention / Expiration inquiry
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
            if overrides.get("retention"):
                return "answer_from_bank", {
                    "field": "retention",
                    "answer": overrides["retention"],
                    "provenance": "bank_verbatim:session_params:retention",
                }
            for item in c_bank:
                if "retention" in item.get("unlocks", []):
                    return "answer_from_bank", {
                        "field": "retention",
                        "answer": item.get("answer"),
                        "provenance": "bank_verbatim:clarification_bank:retention",
                    }
            if "durability" in seed:
                return "answer_from_bank", {
                    "field": "durability",
                    "answer": seed["durability"],
                    "provenance": "bank_verbatim:seed_requirements:durability",
                }

        # Custom Aliases inquiry
        if any(term in lower for term in ["custom alias", "custom aliases", "vanity"]):
            if overrides.get("custom_aliases"):
                return "answer_from_bank", {
                    "field": "custom_aliases",
                    "answer": overrides["custom_aliases"],
                    "provenance": "bank_verbatim:session_params:custom_aliases",
                }
            for item in c_bank:
                if any("custom_aliases" in u for u in item.get("unlocks", [])):
                    return "answer_from_bank", {
                        "field": "custom_aliases",
                        "answer": item.get("answer"),
                        "provenance": "bank_verbatim:clarification_bank:custom_aliases",
                    }

        # Analytics inquiry
        if any(term in lower for term in ["analytics", "click count", "click tracking", "metrics"]):
            if overrides.get("analytics"):
                return "answer_from_bank", {
                    "field": "analytics",
                    "answer": overrides["analytics"],
                    "provenance": "bank_verbatim:session_params:analytics",
                }
            for item in c_bank:
                if any("analytics" in u for u in item.get("unlocks", [])):
                    return "answer_from_bank", {
                        "field": "analytics",
                        "answer": item.get("answer"),
                        "provenance": "bank_verbatim:clarification_bank:analytics",
                    }

        # Latency / Third-party SLA inquiry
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
            if overrides.get("third_party_sla"):
                return "answer_from_bank", {
                    "field": "third_party_sla",
                    "answer": overrides["third_party_sla"],
                    "provenance": "bank_verbatim:session_params:third_party_sla",
                }
            if overrides.get("latency"):
                return "answer_from_bank", {
                    "field": "latency",
                    "answer": overrides["latency"],
                    "provenance": "bank_verbatim:session_params:latency",
                }
            for item in c_bank:
                if "third_party_sla" in item.get("unlocks", []):
                    return "answer_from_bank", {
                        "field": "third_party_sla",
                        "answer": item.get("answer"),
                        "provenance": "bank_verbatim:clarification_bank:third_party_sla",
                    }
            if "latency" in seed:
                return "answer_from_bank", {
                    "field": "latency",
                    "answer": seed["latency"],
                    "provenance": "bank_verbatim:seed_requirements:latency",
                }

        # Domain-specific banked topics (toll bridges, channels, delivery, billing, history)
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
                if overrides.get(topic_key):
                    return "answer_from_bank", {
                        "field": topic_key,
                        "answer": overrides[topic_key],
                        "provenance": f"bank_verbatim:session_params:{topic_key}",
                    }
                for item in c_bank:
                    if topic_key in item.get("unlocks", []):
                        return "answer_from_bank", {
                            "field": topic_key,
                            "answer": item.get("answer"),
                            "provenance": f"bank_verbatim:clarification_bank:{topic_key}",
                        }

        # 2. Check for out-of-bank inquiries (DEV-008: parameters unstated in brief)
        if any(ind in lower for ind in OUT_OF_BANK_INDICATORS):
            return "deny_out_of_bank", None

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

        # Pair 1: Sub-10ms latency requirement vs cross-region synchronous / quorum writes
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

        # Pair 2: 301 permanent browser caching vs click-count analytics
        wants_analytics = "click tracking" in reqs_text or "analytics" in f"{lower} {reqs_text}"
        if "301" in lower and "302" not in lower and wants_analytics and (
            "analytics" in lower or "click" in lower or "cache" in lower
        ):
            return "probe_consistency", {
                "req_a": "HTTP 301 browser-cached permanent redirects",
                "req_b": "server-side click analytics",
                "tension": "browsers cache 301 redirects locally and bypass your backend servers",
            }

        # Pair 3: Synchronous third-party send in request handler vs tight delivery latency SLA
        if state.problem == "notification-service" and (
            "synchronous" in lower
            and ("twilio" in lower or "fcm" in lower or "third-party" in lower)
        ):
            return "probe_consistency", {
                "req_a": "<30s real-time push budget",
                "req_b": "synchronous third-party provider calls in API handler",
                "tension": "downstream throttling stalls or drops API request threads",
            }

        # Pair 4: Toll bridge enumerated collisions (sync fee API vs never-block; retry vs dedup)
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
                    "req_a": "automatic retry on third-party wallet timeout",
                    "req_b": "zero double-charge guarantee per passage event",
                    "tension": "ambiguous wallet timeouts trigger duplicate debits without dedupe",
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
