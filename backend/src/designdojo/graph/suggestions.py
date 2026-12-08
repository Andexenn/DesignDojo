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

from designdojo.loaders.problem_loader import ProblemLoader
from designdojo.models.state import InterviewState
from designdojo.tools.moderator_tools import stage_gate_status

SUGGESTION_LIMIT = 4
MAX_SUGGESTION_CHARS = 48

_SCALE_UNLOCKS = {"scale", "read_write_ratio", "graph_shape"}
_FUNCTIONAL_UNLOCKS = {"identification", "gate_policy"}
_NON_FUNCTIONAL_UNLOCKS = {
    "retention",
    "latency",
    "third_party_sla",
    "consistency",
    "delivery_guarantee",
    "retry_and_billing",
    "transaction_history",
    "sla",
    "durability",
}


def _short_question(text: str) -> str:
    """Shortens a bank question to one chip-sized clause, keeping the '?'.

    "What's the expected write volume, and is this read-heavy or write-heavy?"
    becomes "What's the expected write volume?" instead of a truncated fragment.
    """
    question = " ".join(str(text or "").split()).strip()
    if not question:
        return ""
    if len(question) <= MAX_SUGGESTION_CHARS:
        return question if question.endswith("?") else f"{question}?"

    head = question
    for separator in (" — ", " – ", ", ", "; ", " and "):
        index = question.find(separator)
        if 15 <= index <= MAX_SUGGESTION_CHARS - 1:
            head = question[:index]
            break
    head = head.strip().rstrip(" ,;:-—–")
    if len(head) > MAX_SUGGESTION_CHARS - 1:
        head = head[: MAX_SUGGESTION_CHARS - 1].rsplit(" ", 1)[0].rstrip(" ,;:-—–")
    elif head == question:
        head = question[: MAX_SUGGESTION_CHARS - 1].rsplit(" ", 1)[0].rstrip(" ,;:-—–")
    return f"{head}?" if head else ""


def _bucket_for_unlocks(unlocks: list[object]) -> str | None:
    for raw in unlocks:
        unlock = str(raw or "").lower()
        if unlock.startswith("scope:") or unlock.startswith("functional:"):
            return "functional"
        if unlock in _SCALE_UNLOCKS:
            return "scale"
        if unlock in _FUNCTIONAL_UNLOCKS:
            return "functional"
        if unlock in _NON_FUNCTIONAL_UNLOCKS:
            return "non_functional"
    return None


def _bank_questions(state: InterviewState, missing: dict[str, bool]) -> dict[str, str]:
    """Returns one still-relevant bank question per missing requirement bucket."""
    try:
        problem = ProblemLoader.load_problem(state.problem)
    except Exception:  # noqa: BLE001 - suggestions must never break a turn
        return {}
    bank = problem.get("clarification_bank") if isinstance(problem, dict) else None
    if not isinstance(bank, list):
        return {}

    picked: dict[str, str] = {}
    for item in bank:
        if not isinstance(item, dict):
            continue
        bucket = _bucket_for_unlocks(list(item.get("unlocks") or []))
        if bucket is None or not missing.get(bucket) or bucket in picked:
            continue
        chip = _short_question(str(item.get("question") or ""))
        if chip:
            picked[bucket] = chip
    return picked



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
    missing = {
        "functional": func_cnt < 2,
        "scale": scale_cnt < 2,
        "non_functional": non_func_cnt < 1,
    }

    # Prefer the kata's own bank questions so a chip never invents numbers that
    # contradict the session tuple (e.g. "Assume 100M/month" on a 10M/day run).
    picked = _bank_questions(state, missing)
    chips = [
        picked[bucket]
        for bucket in ("scale", "non_functional", "functional")
        if bucket in picked
    ]
    if missing["scale"] and "scale" not in picked:
        chips.append("What's the write volume and read/write ratio?")
    if missing["non_functional"] and "non_functional" not in picked:
        chips.append("What latency and durability targets apply?")
    if missing["functional"] and "functional" not in picked and not chips:
        chips.append("Which user flows are in scope?")

    # Offer the advance chip only when the shared C6 gate actually allows it.
    if gate.get("ready_to_advance"):
        chips.append("Move to high-level design")
    if not chips:
        chips.append("Which user flows are in scope?")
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
