#!/usr/bin/env python3
"""Compare two DesignDojo eval JSON artifacts side by side.

Usage:
    uv run python scripts/compare_evals.py evals/results/run_a.json evals/results/run_b.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


def _load_artifact(path: Path) -> dict[str, Any]:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _index_cases(artifact: dict[str, Any]) -> dict[str, dict[str, Any]]:
    by_case: dict[str, dict[str, Any]] = {}
    for rec in artifact.get("records", []):
        cid = rec.get("case_id", "")
        if cid and cid not in by_case:
            by_case[cid] = rec
    return by_case


def main() -> int:
    parser = argparse.ArgumentParser(description="Diff two DesignDojo eval run JSON artifacts.")
    parser.add_argument("baseline", type=Path, help="Path to baseline eval JSON artifact")
    parser.add_argument("candidate", type=Path, help="Path to candidate eval JSON artifact")
    args = parser.parse_args()

    base = _load_artifact(args.baseline)
    cand = _load_artifact(args.candidate)

    b_cases = _index_cases(base)
    c_cases = _index_cases(cand)
    all_ids = sorted(set(b_cases) | set(c_cases))

    b_rate = float(base.get("pass_rate_percent", 0.0))
    c_rate = float(cand.get("pass_rate_percent", 0.0))
    rate_delta = c_rate - b_rate

    b_lat = (base.get("latency_ms") or {}).get("avg", 0.0)
    c_lat = (cand.get("latency_ms") or {}).get("avg", 0.0)
    b_tok = int(base.get("total_tokens", 0))
    c_tok = int(cand.get("total_tokens", 0))

    print("\n" + "=" * 74)
    print("DesignDojo Eval Comparison")
    print("=" * 74)
    print(
        f"Baseline : {args.baseline.name} "
        f"({base.get('provider')}/{base.get('model')}) -> "
        f"{base.get('passed_cases')}/{base.get('total_cases')} ({b_rate:.1f}%)"
    )
    print(
        f"Candidate: {args.candidate.name} "
        f"({cand.get('provider')}/{cand.get('model')}) -> "
        f"{cand.get('passed_cases')}/{cand.get('total_cases')} ({c_rate:.1f}%)"
    )
    print(
        f"Delta    : {rate_delta:+.1f}% | "
        f"Avg Latency: {b_lat}ms -> {c_lat}ms | Tokens: {b_tok} -> {c_tok}"
    )
    print("-" * 74)

    improved: list[str] = []
    regressed: list[str] = []
    added: list[str] = []
    removed: list[str] = []

    for cid in all_ids:
        b = b_cases.get(cid)
        c = c_cases.get(cid)
        if b is None:
            added.append(f"{cid} ({'PASS' if c and c.get('passed') else 'FAIL'})")
            continue
        if c is None:
            removed.append(cid)
            continue
        bp = bool(b.get("passed"))
        cp = bool(c.get("passed"))
        if not bp and cp:
            improved.append(cid)
        elif bp and not cp:
            regressed.append(cid)

    print(f"Improved ({len(improved)}) : {', '.join(improved) if improved else 'None'}")
    print(f"Regressed ({len(regressed)}): {', '.join(regressed) if regressed else 'None'}")
    if added:
        print(f"New cases ({len(added)}): {', '.join(added)}")
    if removed:
        print(f"Removed ({len(removed)})  : {', '.join(removed)}")
    print("=" * 74 + "\n")
    return 1 if regressed else 0


if __name__ == "__main__":
    sys.exit(main())
