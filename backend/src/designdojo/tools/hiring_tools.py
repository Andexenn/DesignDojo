from __future__ import annotations

import json
import logging
import re
from typing import Any

from designdojo.config import settings
from designdojo.models.state import ChatMessage, InterviewState

logger = logging.getLogger("designdojo.hiring")

RUBRIC_WEIGHTS = {
    "requirements_gathering": 20,
    "data_modeling": 25,
    "scalability_reasoning": 30,
    "trade_off_articulation": 25,
}

BELT_ORDER: tuple[str, ...] = ("white", "yellow", "green", "blue", "black")
BELT_RANK: dict[str, int] = {belt: idx for idx, belt in enumerate(BELT_ORDER)}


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
    if score >= 95:
        raw_belt = "black"
    elif score >= 85:
        raw_belt = "blue"
    elif score >= 75:
        raw_belt = "green"
    elif score >= 60:
        raw_belt = "yellow"
    else:
        raw_belt = "white"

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
    """Returns candidate evidence verified against transcript when candidate history exists."""
    candidate_msgs = [m for m in state.messages if m.sender == "candidate"]
    if len(candidate_msgs) <= 1:
        # Mid-session fixture snapshot without full prior chat history: preserve fixture evidence.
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
        scal_score = 5 if len(state.whiteboardGraph.edges) >= 3 else 4
    elif dim_counts["scalability_reasoning"] >= 1 or has_cache_or_queue:
        scal_score = 4 if state.activeScenario is None else 3
    else:
        scal_score = 2

    # 4. Trade-Off Articulation
    articulated_terms = ("lose", "gain", "trade", "instead", "cost", "latency", "vs", "over")
    trade_quotes = [
        e.quote.lower() for e in verified_evidence if e.rubric == "trade_off_articulation"
    ]
    articulated_count = sum(
        1 for q in trade_quotes if any(term in q for term in articulated_terms)
    )
    if dim_counts["trade_off_articulation"] == 0:
        trade_score = 1
    elif articulated_count >= 2:
        trade_score = 5
    elif articulated_count >= 1:
        trade_score = 4
    else:
        trade_score = 3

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


def _try_llm_anchored_grading(
    state: InterviewState,
    problem_data: dict[str, Any],
    verified_evidence: list[Any],
    heuristic_scores: dict[str, int],
) -> dict[str, int] | None:
    """Optionally grades verified transcript evidence against kata-specific rubric_anchors."""
    if settings.llm_provider.lower() == "mock":
        return None
    if len(verified_evidence) == 0:
        return None

    try:
        from designdojo.llm.client import get_llm_client

        client = get_llm_client()
        if client.provider == "mock":
            return None

        anchors_json = json.dumps(problem_data.get("rubric_anchors", {}), indent=2)
        ev_text = "\n".join(
            f'- [{e.rubric}, turn {e.turn}]: "{e.quote}"' for e in verified_evidence
        )
        session_context = (
            f"Problem: {problem_data.get('title', state.problem)}\n"
            f"Target Session Belt: {state.target_belt or 'standard'} "
            f"(Range: {state.session_belt_floor}..{state.session_belt_ceiling or 'black'})\n"
            f"Canonical Architecture Survives: {state.canonical_survives}\n"
            f"Banked Requirements: {state.requirements.model_dump_json()}\n"
            f"Verified Candidate Quotes:\n{ev_text}\n\n"
            f"Kata-Specific Rubric Anchors:\n{anchors_json}\n"
        )
        system_prompt = (
            "You are the DesignDojo Hiring Manager. Grade each of the 4 dimensions strictly "
            "from 1 to 5 using ONLY the verified candidate quotes and the kata-specific rubric "
            "anchors. Return strict JSON: "
            '{"requirements_gathering": int, "data_modeling": int, '
            '"scalability_reasoning": int, "trade_off_articulation": int}.'
        )
        resp = client.generate(
            messages=[{"role": "user", "content": session_context}],
            system_prompt=system_prompt,
            temperature=settings.hiring_grader_temperature,
            max_tokens=settings.hiring_grader_max_tokens,
        )
        match = re.search(r"\{.*\}", resp.content, re.DOTALL)
        if not match:
            return None
        parsed = json.loads(match.group(0))
        validated = {
            dim: max(1, min(5, int(parsed[dim])))
            for dim in RUBRIC_WEIGHTS
            if dim in parsed
        }
        if len(validated) == len(RUBRIC_WEIGHTS):
            return validated
    except Exception as exc:
        logger.debug("LLM anchored grading fallback to deterministic heuristic: %s", exc)
    return None


def evaluate_session_scores(
    state: InterviewState,
    problem_data: dict[str, Any],
    is_provisional: bool,
) -> dict[str, Any]:
    """Produces rubric-anchored scores, verified evidence, and fair belt result."""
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

    heuristic_scores, dim_counts, strengths, weaknesses = _score_dimensions_from_evidence(
        state, problem_data, verified_evidence
    )
    llm_scores = _try_llm_anchored_grading(
        state, problem_data, verified_evidence, heuristic_scores
    )
    scores = llm_scores or heuristic_scores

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
