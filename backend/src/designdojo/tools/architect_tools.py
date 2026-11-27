from __future__ import annotations

from designdojo.constants.architecture import ENGINE_CONSISTENCY_MAP
from designdojo.loaders.problem_loader import ProblemLoader


def get_canon_pitfalls(problem_id: str) -> list[str]:
    """Retrieves canonical architectural pitfalls for the problem."""
    try:
        pdata = ProblemLoader.load_problem(problem_id)
        return pdata.get("common_pitfalls", [])
    except Exception:
        return []


def get_consistency_reference(storage_engine: str) -> dict[str, str]:
    """Retrieves factual consistency model descriptions to fact-check candidate claims."""
    key = storage_engine.lower().strip()
    return ENGINE_CONSISTENCY_MAP.get(
        key,
        {
            "engine": storage_engine,
            "model": "Standard distributed store",
            "fact": f"Evaluate CAP trade-offs and replication lag for {storage_engine}.",
            "common_misconception": "No documented misconceptions in local catalog.",
        },
    )
