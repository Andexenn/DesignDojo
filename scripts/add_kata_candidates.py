#!/usr/bin/env python3
"""Add the kata probe tuples to both data copies (idempotent).

Reads `scripts/kata_candidates.json` and appends each candidate's `tuple` to its brief's
`structural_metadata.parameter_tuples`, in the repo-root copy (`data/problems/`) and the packaged
copy (`backend/src/designdojo/data/problems/`) that the validator requires to stay byte-identical.

Re-running is a no-op: an existing `tuple_id` is left exactly as it is.

    python scripts/add_kata_candidates.py            # add
    python scripts/add_kata_candidates.py --check    # report only, change nothing
    python scripts/add_kata_candidates.py --revert   # remove the probe tuples
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
CANDIDATES = REPO_ROOT / "scripts" / "kata_candidates.json"
DATA_ROOTS = (
    REPO_ROOT / "data" / "problems",
    REPO_ROOT / "backend" / "src" / "designdojo" / "data" / "problems",
)


def load_candidates() -> list[dict]:
    payload = json.loads(CANDIDATES.read_text(encoding="utf-8"))
    return list(payload["candidates"])


def read_problem(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_problem(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def tuple_ids(data: dict) -> list[str]:
    return [
        str(t.get("tuple_id"))
        for t in data["structural_metadata"]["parameter_tuples"]
    ]


def apply(mode: str) -> int:
    candidates = load_candidates()
    changed = 0
    for root in DATA_ROOTS:
        for candidate in candidates:
            problem_id = candidate["problem_id"]
            new_tuple = candidate["tuple"]
            tuple_id = new_tuple["tuple_id"]
            path = root / f"{problem_id}.json"
            if not path.exists():
                print(f"FAIL missing data file: {path}")
                return 1
            data = read_problem(path)
            present = tuple_id in tuple_ids(data)

            if mode == "check":
                state = "present" if present else "absent"
                print(f"  {root.parent.parent.name}/{path.name}: {tuple_id} {state}")
                continue

            if mode == "revert":
                if not present:
                    continue
                data["structural_metadata"]["parameter_tuples"] = [
                    t
                    for t in data["structural_metadata"]["parameter_tuples"]
                    if str(t.get("tuple_id")) != tuple_id
                ]
                write_problem(path, data)
                changed += 1
                print(f"  removed {tuple_id} from {path}")
                continue

            if present:
                print(f"  skip   {tuple_id} already in {path}")
                continue
            data["structural_metadata"]["parameter_tuples"].append(new_tuple)
            write_problem(path, data)
            changed += 1
            print(f"  added  {tuple_id} to {path}")

    if mode == "add" and changed:
        print(f"\n{changed} file(s) updated.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true", help="report only")
    group.add_argument("--revert", action="store_true", help="remove the probe tuples")
    args = parser.parse_args()
    mode = "check" if args.check else "revert" if args.revert else "add"
    return apply(mode)


if __name__ == "__main__":
    sys.exit(main())
