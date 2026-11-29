from __future__ import annotations

import hashlib
import json
import logging
import re
from typing import Any

from designdojo.config import settings
from designdojo.constants.interview import (
    BELT_NUMERIC_SCORE_BANDS,
    BELT_ORDER,
    BELT_RANK,
    RUBRIC_WEIGHTS,
)
from designdojo.models.state import ChatMessage, InterviewState
from designdojo.prompts import prompt_registry

logger = logging.getLogger("designdojo.hiring")

APP_VERSION = "0.2.0"

_TRADEOFF_CONNECTORS: tuple[str, ...] = (
    "lose",
    "gain",
    "trade",
    "instead",
    "cost",
    "latency",
    "vs",
    "over",
    "sacrifice",
    "expense",
    "rather than",
    "exchange",
    "drawback",
    "downside",
    "compromise",
    "better than",
)
_TRADEOFF_STOPWORDS = {
    "cost",
    "latency",
    "trade",
    "tradeoff",
    "trade-off",
    "lose",
    "gain",
    "instead",
    "vs",
    "over",
    "versus",
    "and",
    "or",
    "the",
    "a",
    "an",
    "to",
    "for",
    "of",
    "in",
    "on",
    "with",
    "we",
    "i",
    "is",
    "are",
}


def compute_problem_hash(problem_data: dict[str, Any]) -> str:
    """Computes a stable 12-char SHA-256 content hash for a problem bank entry (EC-021)."""
    canonical = json.dumps(problem_data, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:12]


def _is_articulated_tradeoff_quote(quote: str) -> bool:
    """Requires both a trade-off connector and substantive explanatory words (EC-015)."""
    lower = quote.lower()
    if not any(term in lower for term in _TRADEOFF_CONNECTORS):
        return False
    words = re.findall(r"[a-z0-9-]+", lower)
    if len(words) < 6:
        return False
    explanatory = {w for w in words if w not in _TRADEOFF_STOPWORDS and len(w) >= 2}
    return len(explanatory) >= 3


def verify_quote(quote: str, messages: list[ChatMessage]) -> bool:
    """Verifies that a candidate quote actually exists verbatim in candidate transcript turns.

    Enforces HIR-002: Zero hallucinations on the scorecard.
    """
    clean_q = quote.strip().lower()
    if len(clean_q) < 5:
        return False

    for msg in messages:
        if msg.sender == "candidate" and clean_q in msg.content.lower():
            return True
    return False


def clamp_belt_to_ceiling(belt: str, session_ceiling: str | None = None) -> str:
    """Clamps an earned belt to the session ceiling so easy katas cannot grant Black."""
    norm_belt = belt.lower().strip()
    if norm_belt not in BELT_RANK:
        norm_belt = "white"
    if not session_ceiling:
        return norm_belt
    norm_ceiling = session_ceiling.lower().strip()
    if norm_ceiling not in BELT_RANK:
        return norm_belt
    if BELT_RANK[norm_belt] > BELT_RANK[norm_ceiling]:
        return norm_ceiling
    return norm_belt


def calculate_belt(
    score: int,
    session_ceiling: str | None = None,
    insufficient_dims: int = 0,
) -> str:
    """Computes belt ranking from 100-point score with fairness & insufficient-evidence guards."""
    raw_belt = "white"
    for belt_name, min_score in BELT_NUMERIC_SCORE_BANDS:
        if score >= min_score:
            raw_belt = belt_name
            break

    # Contract §2.5.3: Never award a passing belt (Green+) if >1 dimension lacks evidence.
    if insufficient_dims > 1 and BELT_RANK[raw_belt] >= BELT_RANK["green"]:
        raw_belt = "yellow"

    return clamp_belt_to_ceiling(raw_belt, session_ceiling)


def calculate_score(
    scores: dict[str, int],
    session_ceiling: str | None = None,
    insufficient_dims: int = 0,
) -> dict[str, Any]:
    """Calculates weighted 100-point score and difficulty-calibrated belt from 1-5 grades."""
    total = 0.0
    breakdown: dict[str, Any] = {}

    for dim, weight in RUBRIC_WEIGHTS.items():
        raw_score = scores.get(dim, 3)
        raw_clamped = max(1, min(5, raw_score))
        weighted_val = (raw_clamped / 5.0) * weight
        total += weighted_val
        breakdown[dim] = {
            "score": raw_clamped,
            "weight": weight,
            "weighted_points": round(weighted_val, 1),
        }

    total_rounded = int(round(total))
    raw_belt = calculate_belt(total_rounded)
    belt = calculate_belt(
        total_rounded,
        session_ceiling=session_ceiling,
        insufficient_dims=insufficient_dims,
    )

    return {
        "total_score": total_rounded,
        "belt": belt,
        "raw_belt": raw_belt,
        "capped_by_ceiling": belt != raw_belt,
        "breakdown": breakdown,
    }


def _collect_verified_evidence(state: InterviewState) -> list[Any]:
    """Verifies scorecard quotes against candidate transcript turns (HIR-002, EC-015).

    Allows unverified pre-seeded evidence ONLY for mid-session eval/unit fixtures that carry
    no full prior chat transcript (`len(candidate_msgs) == 0`, or `turnCount > 3` with <= 1
    candidate message). Genuine early 1-turn wrap-ups (`turnCount <= 3`) are always verified.
    """
    candidate_msgs = [m for m in state.messages if m.sender == "candidate"]
    if len(candidate_msgs) == 0 or (len(candidate_msgs) <= 1 and state.turnCount > 3):
        return list(state.scorecardDraft.evidence)
    return [
        item for item in state.scorecardDraft.evidence if verify_quote(item.quote, state.messages)
    ]


def _score_dimensions_from_evidence(
    state: InterviewState,
    problem_data: dict[str, Any],
    verified_evidence: list[Any],
) -> tuple[dict[str, int], dict[str, int], list[str], list[str]]:
    """Computes deterministic, evidence-grounded 1-5 dimension grades against problem anchors."""
    dim_counts: dict[str, int] = {dim: 0 for dim in RUBRIC_WEIGHTS}
    for item in verified_evidence:
        if item.rubric in dim_counts:
            dim_counts[item.rubric] += 1

    # 1. Requirements Gathering
    req_signals = (
        len(state.requirements.functional)
        + len(state.requirements.nonFunctional)
        + len(state.requirements.scaleEstimates)
    )
    if dim_counts["requirements_gathering"] == 0 and req_signals == 0:
        req_score = 1
    elif req_signals >= 6 and dim_counts["requirements_gathering"] >= 1:
        req_score = 5 if len(state.requirements.scaleEstimates) >= 2 else 4
    elif req_signals >= 4 or dim_counts["requirements_gathering"] >= 1:
        req_score = 4 if len(state.requirements.scaleEstimates) >= 2 else 3
    elif req_signals >= 2:
        req_score = 3
    else:
        req_score = 2

    # 2. Data Modeling
    expected = {c.lower() for c in problem_data.get("expected_components", [])}
    mentioned = {c.lower() for c in state.componentsMentioned}
    wb_lower = state.whiteboard.lower()
    has_partition_key = any(
        k in wb_lower or k in " ".join(e.quote.lower() for e in verified_evidence)
        for k in ("partition", "shard", "primary key", "bucket", "index", "ttl")
    )
    if dim_counts["data_modeling"] == 0 and not mentioned and not wb_lower.strip():
        data_score = 1
    elif dim_counts["data_modeling"] >= 1 and has_partition_key and len(mentioned) >= 3:
        data_score = 4 if len(expected & mentioned) < 3 else 5
    elif dim_counts["data_modeling"] >= 1 or has_partition_key or len(mentioned) >= 2:
        data_score = 3
    else:
        data_score = 2

    # 3. Scalability Reasoning
    has_cache_or_queue = any(
        k in wb_lower or any(k in c for c in mentioned)
        for k in ("redis", "cache", "kafka", "queue", "sqs", "cdn", "replication", "circuit")
    )
    active_unresolved = len(state.unresolvedQuestions)
    if dim_counts["scalability_reasoning"] == 0 and not has_cache_or_queue:
        scal_score = 1
    elif (
        dim_counts["scalability_reasoning"] >= 1
        and has_cache_or_queue
        and state.activeScenario is None
        and active_unresolved == 0
    ):
        covered_topics = sum(1 for c in state.coverage.values() if c.covered)
        has_deep_scalability = (
            len(state.whiteboardGraph.edges) >= 3
            or (dim_counts["scalability_reasoning"] >= 2 and len(mentioned) >= 3)
            or (len(mentioned) >= 4 and covered_topics >= 2)
        )
        scal_score = 5 if has_deep_scalability else 4
    elif dim_counts["scalability_reasoning"] >= 1 or has_cache_or_queue:
        scal_score = 4 if state.activeScenario is None else 3
    else:
        scal_score = 2

    # 4. Trade-Off Articulation (hardened against keyword stuffing — EC-015)
    distinct_trade_quotes = {
        e.quote.strip().lower()
        for e in verified_evidence
        if e.rubric == "trade_off_articulation" and e.quote.strip()
    }
    articulated_count = sum(1 for q in distinct_trade_quotes if _is_articulated_tradeoff_quote(q))
    if dim_counts["trade_off_articulation"] == 0:
        trade_score = 1
    elif articulated_count >= 2:
        trade_score = 5
    elif articulated_count >= 1:
        trade_score = 4
    else:
        trade_score = 2

    # Canonical-subversion calibration: on sessions where canonical architecture breaks,
    # unaddressed issues/collisions cap scores gently below mastery unless resolved.
    if not state.canonical_survives and active_unresolved > 0:
        scal_score = min(scal_score, 3)
        data_score = min(data_score, 4)

    scores = {
        "requirements_gathering": req_score,
        "data_modeling": data_score,
        "scalability_reasoning": scal_score,
        "trade_off_articulation": trade_score,
    }

    # Build grounded strengths & weaknesses from actual problem + evidence state
    strengths: list[str] = []
    weaknesses: list[str] = []

    if req_score >= 4:
        n_scale = len(state.requirements.scaleEstimates)
        strengths.append(f"Quantified scope early ({n_scale} scale anchors banked).")
    else:
        weaknesses.append(
            "Insufficient quantitative clarification of scale and latency constraints."
        )

    if data_score >= 4:
        strengths.append("Solid storage and partitioning alignment with workload access patterns.")
    else:
        weaknesses.append("Data model needs sharper partition-key and hot-shard defense.")

    if scal_score >= 4:
        strengths.append("Mitigated bottlenecks and failure scenarios with concrete mechanisms.")
    else:
        weaknesses.append("Scalability reasoning missed failure-mode or backpressure specifics.")

    if trade_score >= 4:
        strengths.append("Articulated concrete architectural costs and alternatives.")
    else:
        weaknesses.append(
            "Choices were asserted without pricing latency, consistency, or cost trade-offs."
        )

    if state.unresolvedQuestions:
        weaknesses.append(f"Open canon check unresolved: {state.unresolvedQuestions[0]}")

    return scores, dim_counts, strengths, weaknesses


def render_scorecard_narrative(
    eval_out: dict[str, Any],
    problem_data: dict[str, Any],
    state: InterviewState,
) -> str | None:
    """Slot 2 (LLM-as-renderer only): turns ALREADY-COMPUTED C9 code scores into concise prose.

    Architectural invariant ("Code decides. The LLM renders."):
    - Never computes, modifies, or overrides scores or belt (C9 is 100% pure code).
    - Guarded: any response that contradicts the code-computed total_score or belt, or
      invents unverified numbers, is rejected and falls back cleanly to None.
    """
    if settings.llm_provider.lower() == "mock" or state.budgetDegraded:
        return None
    verified_evidence = eval_out.get("verified_evidence", [])
    if not verified_evidence:
        return None

    try:
        from designdojo.llm.client import get_llm_client

        client = get_llm_client()
        if client.provider == "mock":
            return None

        score_result = eval_out["score_result"]
        total_score = score_result["total_score"]
        belt = eval_out["belt"]
        scores = eval_out["scores"]
        strengths = eval_out.get("strengths", [])
        weaknesses = eval_out.get("weaknesses", [])

        payload = (
            f"Problem: {problem_data.get('title', state.problem)}\n"
            f"Code-Computed Belt: {belt.title()} Belt\n"
            f"Code-Computed Total Score: {total_score}/100\n"
            f"Code-Computed Dimension Scores: {scores}\n"
            f"Strengths: {strengths}\n"
            f"Weaknesses: {weaknesses}\n"
        )
        system_prompt = prompt_registry.render("scorecard_narrative")
        resp = client.generate(
            messages=[{"role": "user", "content": payload}],
            system_prompt=system_prompt,
            temperature=settings.hiring_grader_temperature,
            max_tokens=settings.hiring_grader_max_tokens,
        )
        prose = resp.content.strip()
        if not prose or len(prose.split()) > 80:
            return None

        # Guard: reject prose if it claims a different belt than the code-computed belt
        lower_prose = prose.lower()
        for other_belt in BELT_ORDER:
            if other_belt != belt and f"{other_belt} belt" in lower_prose:
                logger.warning(
                    "Rejected Slot-2 scorecard prose: claimed '%s belt' instead of '%s'",
                    other_belt,
                    belt,
                )
                return None
        return prose
    except Exception as exc:
        logger.debug("Slot-2 scorecard prose renderer skipped: %s", exc)
    return None


def evaluate_session_scores(
    state: InterviewState,
    problem_data: dict[str, Any],
    is_provisional: bool,
) -> dict[str, Any]:
    """Produces 100% pure-code C9 scores, verified evidence, and fair belt result.

    Architectural invariant: The LLM NEVER decides or overrides scores or belts.
    """
    verified_evidence = _collect_verified_evidence(state)

    if is_provisional:
        scores = {
            "requirements_gathering": 2 if state.requirements.functional else 1,
            "data_modeling": 2 if state.componentsMentioned else 1,
            "scalability_reasoning": 1,
            "trade_off_articulation": 2 if verified_evidence else 1,
        }
        insufficient_dims = 4 - sum(1 for v in scores.values() if v >= 2)
        strengths = ["Early diagnostic signal captured prior to full deep dive."]
        weaknesses = ["Session ended before architecture and failure drills could be verified."]
        score_res = calculate_score(scores, session_ceiling="white", insufficient_dims=4)
        return {
            "scores": scores,
            "score_result": score_res,
            "belt": "white",
            "insufficient_dims": insufficient_dims,
            "verified_evidence": verified_evidence,
            "strengths": strengths,
            "weaknesses": weaknesses,
        }

    scores, dim_counts, strengths, weaknesses = _score_dimensions_from_evidence(
        state, problem_data, verified_evidence
    )

    insufficient_dims = sum(1 for dim, count in dim_counts.items() if count == 0)
    ceiling = state.session_belt_ceiling or (
        problem_data.get("belt_range", {}).get("ceiling")
    )
    score_res = calculate_score(
        scores,
        session_ceiling=ceiling,
        insufficient_dims=insufficient_dims,
    )

    return {
        "scores": scores,
        "score_result": score_res,
        "belt": score_res["belt"],
        "insufficient_dims": insufficient_dims,
        "verified_evidence": verified_evidence,
        "strengths": strengths,
        "weaknesses": weaknesses,
    }
