from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from designdojo.config import settings

# Resolve data path whether executing from repo root or backend directory
POSSIBLE_DATA_DIRS = [
    Path(__file__).resolve().parent.parent / "data" / "problems",
    Path.cwd() / "data" / "problems",
    Path.cwd().parent / "data" / "problems",
    Path(__file__).resolve().parent.parent.parent.parent / "data" / "problems",
    Path("/app/data/problems"),
]


def get_problems_dir() -> Path:
    if settings.problems_dir:
        configured = Path(settings.problems_dir)
        if configured.exists() and configured.is_dir():
            return configured
        raise FileNotFoundError(f"Configured problems_dir not found: {configured}")

    for candidate in POSSIBLE_DATA_DIRS:
        if candidate.exists() and candidate.is_dir():
            return candidate
    raise FileNotFoundError(
        f"Problems directory not found. Checked: {[str(p) for p in POSSIBLE_DATA_DIRS]}"
    )


class ProblemLoader:
    _cache: dict[str, dict[str, Any]] = {}

    @classmethod
    def load_problem(cls, problem_id: str) -> dict[str, Any]:
        if problem_id in cls._cache:
            return cls._cache[problem_id]

        problems_dir = get_problems_dir()
        problem_file = problems_dir / f"{problem_id}.json"

        if not problem_file.exists():
            available = [p.stem for p in problems_dir.glob("*.json")]
            raise ValueError(f"Problem '{problem_id}' not found. Available problems: {available}")

        with open(problem_file, encoding="utf-8") as f:
            data = json.load(f)

        cls._cache[problem_id] = data
        return data

    @classmethod
    def list_problems(cls) -> list[str]:
        problems_dir = get_problems_dir()
        return sorted([p.stem for p in problems_dir.glob("*.json")])
