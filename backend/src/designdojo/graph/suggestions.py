"""Deterministic quick-reply suggestions for the interview composer.

The panel answers in code, so the chips a candidate can click are derived from the
same state the Moderator routes on: the current stage, the requirements already
banked, and the turn budget. No LLM is called and no answer is revealed — every
chip is a *move* the candidate may choose (an intent or a topic), not a scorecard
hint.

Suggestions are published on ``InterviewState.route["suggested_replies"]`` so the
non-streaming turn response, the SSE ``done`` frame, the start response and a
reloaded session all carry the same list.
"""

from __future__ import annotations

from designdojo.models.state import InterviewState
from designdojo.tools.moderator_tools import stage_gate_status

SUGGESTION_LIMIT = 4
MAX_SUGGESTION_CHARS = 48


def _clean(chips: list[str], *, limit: int = SUGGESTION_LIMIT) -> list[str]:
    """Trims, de-duplicates and caps the chip list in priority order."""
    seen: set[str] = set()
    cleaned: list[str] = []
    for chip in chips:
        text = " ".join(str(chip).split()).strip()
        if not text or len(text) > MAX_SUGGESTION_CHARS:
            continue
        key = text.lower()
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(text)
        if len(cleaned) >= max(1, limit):
            break
    return cleaned


def _clarifying_chips(state: InterviewState) -> list[str]:
    gate = stage_gate_status(state)
    metrics = gate.get("metrics") or {}
    func_cnt = int(metrics.get("functional_count", 0))
    scale_cnt = int(metrics.get("scale_count", 0))
    non_func_cnt = int(metrics.get("non_functional_count", 0))

    chips: list[str] = []
    if func_cnt < 2:
        chips.append("Scope first, then scale")
    if scale_cnt < 2:
        chips.append("Assume 100M requests per month")
        chips.append("Read/write ratio 10:1")
    if non_func_cnt < 1:
        chips.append("Latency under 200ms")
        chips.append("Strong consistency for writes")
    # Offer the advance chip only when the shared C6 gate actually allows it.
    if gate.get("ready_to_advance"):
        chips.append("Move to high-level design")
    if not chips:
        chips.append("Scope first, then scale")
    return chips


def _high_level_chips(state: InterviewState) -> list[str]:
    chips = [
        "Sketch client → gateway → service → store",
        "Add a load balancer and cache",
        "Move to deep dive",
    ]
    if not state.componentsMentioned:
        chips.insert(0, "Here's my high-level sketch")
    return chips


def _deep_dive_chips(state: InterviewState) -> list[str]:
    chips: list[str] = []
    if state.speakingTurns.get("architect", 0) <= state.speakingTurns.get("skeptic", 0):
        chips.append("@architect, tighten the data model")
    else:
        chips.append("@skeptic, stress-test this design")
    chips.append("Partition by user_id")
    if state.activeScenario:
        chips.append("Resolve the failure scenario")
    elif state.turnCount >= 12:
        chips.append("Let's wrap up")
    else:
        chips.append("Cache hot reads in Redis")
    return chips


def _wrap_up_chips(state: InterviewState) -> list[str]:
    if state.finalScorecard is not None:
        return []
    return ["Give me my scorecard"]


def suggest_replies(
    state: InterviewState,
    last_message: str = "",
    *,
    limit: int = SUGGESTION_LIMIT,
) -> list[str]:
    """Returns 2-4 clickable candidate moves for the current stage.

    ``last_message`` is accepted so callers can pass the specialist's reply, but
    the rules stay state-driven: a chip is offered only when the stage or the banked
    requirements make it a legal next move. Demo sessions expose no chips because
    they are replayed fixtures, not live interviews.
    """
    if state.demo_stage is not None:
        return []
    if state.finalScorecard is not None:
        return []

    if state.stage == "CLARIFYING":
        chips = _clarifying_chips(state)
    elif state.stage == "HIGH_LEVEL":
        chips = _high_level_chips(state)
    elif state.stage == "DEEP_DIVE":
        chips = _deep_dive_chips(state)
    else:
        chips = _wrap_up_chips(state)
    return _clean(chips, limit=limit)
