from __future__ import annotations

import re
from typing import Any

from designdojo.models.state import InterviewState

_NORM_PUNCT_RE = re.compile(r"[^a-z0-9]+")
_SCALE_QTY_RE = re.compile(
    r"\d|\b(?:thousand|million|billion|hundred|ratio|qps|rps|tps|dau|mau|ms|sec|year|month|day)\b",
    re.IGNORECASE,
)
_ARCH_WB_CUES: tuple[str, ...] = (
    "db",
    "database",
    "cache",
    "redis",
    "kafka",
    "sqs",
    "api",
    "service",
    "queue",
    "balancer",
    "store",
    "table",
    "server",
    "gateway",
    "cdn",
    "client",
    "worker",
    "postgres",
    "mysql",
    "dynamo",
    "cassandra",
    "shard",
    "replica",
    "gate",
    "rfid",
    "ledger",
)


def count_substantive_requirements(items: list[str], *, require_quantity: bool = False) -> int:
    """Counts distinct, non-trivial requirements after case/punctuation normalization (EC-013)."""
    seen: set[str] = set()
    for raw in items:
        text = str(raw or "").strip()
        if len(text) < 4:
            continue
        if require_quantity and not _SCALE_QTY_RE.search(text):
            continue
        if not require_quantity and not re.search(r"[a-zA-Z]{3,}", text):
            continue
        sig = _NORM_PUNCT_RE.sub(" ", text.lower()).strip()
        if len(sig) >= 3:
            seen.add(sig)
    return len(seen)


def has_substantive_whiteboard(state: InterviewState) -> bool:
    """Checks for genuine architectural topology rather than padded whitespace/junk (EC-013)."""
    if len(state.whiteboardGraph.nodes) >= 2 or len(state.componentsMentioned) >= 2:
        return True
    wb = state.whiteboard.strip()
    if len(wb) <= 30:
        return False
    lower = wb.lower()
    distinct_words = {w for w in re.findall(r"[a-z]{3,}", lower)}
    if len(distinct_words) < 4:
        return False
    return "->" in wb or "=>" in wb or any(cue in lower for cue in _ARCH_WB_CUES)


def stage_gate_status(state: InterviewState) -> dict[str, Any]:
    """Evaluates whether the exit criteria for the current interview stage are met."""
    stage = state.stage
    req = state.requirements

    if stage == "CLARIFYING":
        scale_cnt = count_substantive_requirements(req.scaleEstimates, require_quantity=True)
        func_cnt = count_substantive_requirements(req.functional)
        non_func_cnt = count_substantive_requirements(req.nonFunctional)
        has_scale = scale_cnt >= 2
        has_func = func_cnt >= 2
        has_non_func = non_func_cnt >= 1
        ready = has_scale and has_func and has_non_func
        return {
            "stage": stage,
            "ready_to_advance": ready,
            "next_stage": "HIGH_LEVEL" if ready else None,
            "metrics": {
                "scale_count": scale_cnt,
                "functional_count": func_cnt,
                "non_functional_count": non_func_cnt,
            },
            "missing": [
                k
                for k, v in [
                    ("scale (need >= 2)", has_scale),
                    ("functional requirements (need >= 2)", has_func),
                    ("non-functional requirements (need >= 1)", has_non_func),
                ]
                if not v
            ],
        }

    if stage == "HIGH_LEVEL":
        # Ready for deep dive if >= 2 components mentioned or substantive architecture diagram
        wb_valid = has_substantive_whiteboard(state)
        ready = len(state.componentsMentioned) >= 2 or wb_valid
        return {
            "stage": stage,
            "ready_to_advance": ready,
            "next_stage": "DEEP_DIVE" if ready else None,
            "components_count": len(state.componentsMentioned),
            "whiteboard_present": wb_valid,
        }

    if stage == "DEEP_DIVE":
        arch_turns = state.speakingTurns.get("architect", 0)
        skep_turns = state.speakingTurns.get("skeptic", 0)
        ready = arch_turns >= 2 and skep_turns >= 2 and state.turnCount >= 12
        return {
            "stage": stage,
            "ready_to_advance": ready,
            "next_stage": "WRAP_UP" if ready else None,
            "architect_turns": arch_turns,
            "skeptic_turns": skep_turns,
            "turn_count": state.turnCount,
        }

    return {"stage": stage, "ready_to_advance": False, "next_stage": None}


def speaking_balance(speaking_turns: dict[str, int]) -> dict[str, Any]:
    """Analyzes participation balance among specialist nodes."""
    arch = speaking_turns.get("architect", 0)
    skep = speaking_turns.get("skeptic", 0)

    if skep < arch:
        quietest = "skeptic"
    elif arch < skep:
        quietest = "architect"
    else:
        quietest = "balanced"

    return {
        "architect_turns": arch,
        "skeptic_turns": skep,
        "disparity": abs(arch - skep),
        "quietest_specialist": quietest,
    }
