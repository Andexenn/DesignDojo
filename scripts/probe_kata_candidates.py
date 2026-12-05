#!/usr/bin/env python3
"""Probe three of the six kata candidates from the #91 research report.

This is a behaviour check, not a decision. It answers four questions per candidate:

1. **Schema + belt**: does the whole entry pass `validate_bank_entry`, and does the code-computed
   belt match `calibrated_belt`?
2. **Distinctness**: is the tuple structurally identical to another tuple in the same brief and
   belt? (Same seven-field signature = the only difference left is prose.)
3. **Reachability**: can `SessionSampler` actually hand this tuple to a candidate, or is it
   shadowed forever by an earlier tuple that ties on belt and score?
4. **Playability**: does a mock interview turn run against the tuple without raising, and do the
   replies stay inside the one-question contract (C2)?

Run from the repo root:

    $env:LLM_PROVIDER = "mock"
    .venv\\Scripts\\python.exe scripts\\probe_kata_candidates.py
"""

from __future__ import annotations

import importlib.util
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("LLM_PROVIDER", "mock")

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKEND_SRC = REPO_ROOT / "backend" / "src"
for path in (str(BACKEND_SRC), str(REPO_ROOT)):
    if path not in sys.path:
        sys.path.insert(0, path)

from designdojo.loaders.bank_math import (  # noqa: E402
    compute_difficulty_score,
    get_brief_belt_range,
)
from designdojo.loaders.problem_loader import ProblemLoader  # noqa: E402
from designdojo.loaders.session_sampler import session_sampler  # noqa: E402

CANDIDATES = REPO_ROOT / "scripts" / "kata_candidates.json"
SIGNATURE_FIELDS = (
    "num_consistency_collisions",
    "num_completeness_categories",
    "num_assumed_basis_ticks_expected",
    "architectural_thresholds_crossed",
    "num_stakeholders",
    "realtime_and_eventual_both_required",
    "canonical_architecture_survives",
)


def load_validator():
    spec = importlib.util.spec_from_file_location(
        "validate_bank_entry", REPO_ROOT / "scripts" / "validate_bank_entry.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def signature(params: dict) -> tuple:
    return tuple(params.get(field) for field in SIGNATURE_FIELDS)


def collision_texts(params: dict) -> set[str]:
    return {
        str(c.get("req_a", "")).strip().lower()
        for c in params.get("consistency_collisions") or []
    }


def probe_schema(validator, problem_id: str, declared: dict) -> list[str]:
    packaged = BACKEND_SRC / "designdojo" / "data" / "problems" / f"{problem_id}.json"
    source = REPO_ROOT / "data" / "problems" / f"{problem_id}.json"
    data = json.loads(packaged.read_text(encoding="utf-8"))
    errors = validator.validate_bank_entry(
        data,
        entry_name=problem_id,
        source_path=source,
        packaged_path=packaged,
    )
    errors = [e for e in errors if e.startswith(problem_id)]
    return errors


def probe_belt(problem_id: str, declared: dict) -> tuple[bool, str]:
    data = ProblemLoader.load_problem(problem_id)
    floor_b, ceil_b = get_brief_belt_range(data)
    report = compute_difficulty_score(declared, floor_b, ceil_b)
    ok = report.belt == declared["calibrated_belt"]
    detail = (
        f"score {report.score} -> {report.belt} "
        f"(declared {declared['calibrated_belt']}, range {floor_b}..{ceil_b})"
    )
    return ok, detail


def probe_distinctness(problem_id: str, declared: dict) -> tuple[str, str]:
    """Return (level, message): level is PASS, WARN or FAIL."""
    data = ProblemLoader.load_problem(problem_id)
    belt = declared["calibrated_belt"]
    mine = signature(declared)
    my_text = collision_texts(declared)
    for other in data["structural_metadata"]["parameter_tuples"]:
        if other.get("tuple_id") == declared["tuple_id"]:
            continue
        if other.get("calibrated_belt") != belt:
            continue
        if my_text & collision_texts(other):
            return "FAIL", f"reuses a collision card verbatim from {other['tuple_id']}"
        if signature(other) == mine:
            return (
                "WARN",
                f"same seven-field signature as {other['tuple_id']}; "
                "only the collision prose differs",
            )
    return "PASS", "no same-belt tuple shares its signature or collision card"


def probe_reachability(problem_id: str) -> tuple[list[str], list[str], str]:
    """Report, per belt, what the sampler picks and who is permanently shadowed."""
    data = ProblemLoader.load_problem(problem_id)
    floor_b, ceil_b = get_brief_belt_range(data)
    order = ["white", "yellow", "green", "blue", "black"]
    start, end = order.index(floor_b), order.index(ceil_b)

    reachable: list[str] = []
    shadowed: list[str] = []
    for belt in order[start : end + 1]:
        sampled = session_sampler.sample_session(problem_id=problem_id, target_belt=belt)
        winner = sampled.params["tuple_id"]
        reachable.append(f"{belt}:{winner}")
        winner_report = sampled.difficulty_report
        for other in data["structural_metadata"]["parameter_tuples"]:
            if other.get("calibrated_belt") != belt or other.get("tuple_id") == winner:
                continue
            other_report = compute_difficulty_score(other, floor_b, ceil_b)
            if other_report.canonical_survives == winner_report.canonical_survives and (
                other_report.score == winner_report.score
            ):
                why = f"tied at {other_report.score}, earlier tuple wins"
            else:
                why = (
                    f"{other_report.score} vs {winner_report.score}, "
                    f"canonical_survives={other_report.canonical_survives}"
                )
            shadowed.append(f"{belt}:{other['tuple_id']} (shadowed by {winner}; {why})")
    return reachable, shadowed, " / ".join(reachable)


def probe_playability(problem_id: str, declared: dict) -> tuple[bool, str]:
    """Play the candidate tuple itself, not whatever the sampler would pick instead."""
    from designdojo.graph.builder import process_turn
    from designdojo.models.state import InterviewState

    data = ProblemLoader.load_problem(problem_id)
    floor_b, ceil_b = get_brief_belt_range(data)
    report = compute_difficulty_score(declared, floor_b, ceil_b)
    session_params = {
        **declared,
        "preset": declared["tuple_id"],
        "computed_belt": report.belt,
    }
    state = InterviewState(
        problem=problem_id,
        stage="CLARIFYING",
        turnCount=1,
        target_belt=report.belt,
        session_belt_floor=floor_b,
        session_belt_ceiling=ceil_b,
        difficulty_score=report.score,
        canonical_survives=report.canonical_survives,
        session_params=session_params,
        speakingTurns={
            "moderator": 1,
            "analyst": 1,
            "architect": 0,
            "skeptic": 0,
            "hiring_manager": 0,
        },
    )

    replies: list[str] = []
    for message in (
        "We need reverse-chronological feeds for about 1M daily users. What first?",
        "Reads dominate writes about 30 to 1, and a follower can be a few seconds behind.",
    ):
        speaker, text, state = process_turn(state=state, user_message=message)
        replies.append(f"{speaker}:{text}")

    problems = []
    for reply in replies:
        if not reply.split(":", 1)[1].strip():
            problems.append("empty reply")
        if reply.count("?") > 1:
            problems.append(f"more than one question mark ({reply.count('?')})")
    if state.turnCount < 2:
        problems.append("turnCount did not advance")
    if state.session_params.get("tuple_id") != declared.get("tuple_id"):
        problems.append("session_params tuple_id was not preserved")
    detail = f"played {declared['tuple_id']}; " + " | ".join(
        f"{r[:70]}..." for r in replies
    )
    return (not problems), (detail if not problems else "; ".join(problems) + " :: " + detail)


def main() -> int:
    payload = json.loads(CANDIDATES.read_text(encoding="utf-8"))
    validator = load_validator()
    failures = 0
    warnings = 0

    print(f"Probing {len(payload['candidates'])} of 6 candidates: {payload['probe_id']}\n")

    for candidate in payload["candidates"]:
        problem_id = candidate["problem_id"]
        declared = candidate["tuple"]
        tuple_id = declared["tuple_id"]
        print(f"== {tuple_id} ({problem_id}, {declared['calibrated_belt']})")

        schema_errors = probe_schema(validator, problem_id, declared)
        print(f"  schema       : {'PASS' if not schema_errors else 'FAIL'}")
        for error in schema_errors:
            print(f"                 - {error}")
        failures += bool(schema_errors)

        belt_ok, belt_detail = probe_belt(problem_id, declared)
        print(f"  belt         : {'PASS' if belt_ok else 'FAIL'}  {belt_detail}")
        failures += not belt_ok

        level, detail = probe_distinctness(problem_id, declared)
        print(f"  distinctness : {level}  {detail}")
        failures += level == "FAIL"
        warnings += level == "WARN"

        reachable, shadowed, chosen = probe_reachability(problem_id)
        print(f"  sampler      : {chosen}")
        if shadowed:
            print(f"                 {len(shadowed)} tuple(s) unreachable by belt sampling:")
            for entry in shadowed:
                print(f"                 - {entry}")
        if tuple_id not in chosen:
            print("                 CANDIDATE NOT REACHABLE today by belt sampling")
            warnings += 1
        else:
            print("                 candidate is selected at its belt")

        playable, play_detail = probe_playability(problem_id, declared)
        print(f"  playability  : {'PASS' if playable else 'FAIL'}  {play_detail}")
        failures += not playable
        print()

    print(f"Result: {failures} failure(s), {warnings} warning(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
