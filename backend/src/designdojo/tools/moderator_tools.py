from __future__ import annotations

from typing import Any

from designdojo.models.state import InterviewState


def stage_gate_status(state: InterviewState) -> dict[str, Any]:
    """Evaluates whether the exit criteria for the current interview stage are met."""
    stage = state.stage
    req = state.requirements

    if stage == "CLARIFYING":
        has_scale = len(req.scaleEstimates) >= 2
        has_func = len(req.functional) >= 2
        has_non_func = len(req.nonFunctional) >= 1
        ready = has_scale and has_func and has_non_func
        return {
            "stage": stage,
            "ready_to_advance": ready,
            "next_stage": "HIGH_LEVEL" if ready else None,
            "metrics": {
                "scale_count": len(req.scaleEstimates),
                "functional_count": len(req.functional),
                "non_functional_count": len(req.nonFunctional),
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
        # Ready for deep dive if at least 2 components mentioned or diagram contains storage/cache
        ready = len(state.componentsMentioned) >= 2 or bool(state.whiteboard)
        return {
            "stage": stage,
            "ready_to_advance": ready,
            "next_stage": "DEEP_DIVE" if ready else None,
            "components_count": len(state.componentsMentioned),
            "whiteboard_present": bool(state.whiteboard),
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
