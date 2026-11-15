from __future__ import annotations

from typing import Any

from designdojo.models.state import ChatMessage

RUBRIC_WEIGHTS = {
    "requirements_gathering": 20,
    "data_modeling": 25,
    "scalability_reasoning": 30,
    "trade_off_articulation": 25,
}


def verify_quote(quote: str, messages: list[ChatMessage]) -> bool:
    """Verifies that a candidate quote actually exists verbatim in the candidate's transcript turns.

    Enforces HIR-002: Zero hallucinations on the scorecard.
    """
    clean_q = quote.strip().lower()
    if len(clean_q) < 5:
        return False

    for msg in messages:
        if msg.sender == "candidate" and clean_q in msg.content.lower():
            return True
    return False


def calculate_belt(score: int) -> str:
    """Computes belt ranking from 100-point calibrated score."""
    if score >= 95:
        return "black"
    if score >= 85:
        return "blue"
    if score >= 75:
        return "green"
    if score >= 60:
        return "yellow"
    return "white"


def calculate_score(scores: dict[str, int]) -> dict[str, Any]:
    """Calculates weighted 100-point score and belt ranking from 1-5 dimension grades."""
    total = 0.0
    breakdown = {}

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
    belt = calculate_belt(total_rounded)

    return {
        "total_score": total_rounded,
        "belt": belt,
        "breakdown": breakdown,
    }
