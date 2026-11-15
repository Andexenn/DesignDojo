"""Service managing system design problem kata discovery and metadata."""

from __future__ import annotations

from typing import Any

from designdojo.loaders.problem_loader import ProblemLoader
from designdojo.schemas.catalog import ProblemDetail, ProblemListResponse


class CatalogService:
    """Encapsulates problem loading, validation, and rich metadata extraction."""

    def list_problems(self) -> ProblemListResponse:
        """Returns problem IDs and rich details for catalog card rendering."""
        problem_ids = ProblemLoader.list_problems()
        details: list[ProblemDetail] = []

        for pid in problem_ids:
            try:
                pdata = ProblemLoader.load_problem(pid)
                details.append(
                    ProblemDetail(
                        id=pid,
                        title=pdata.get("title", pid),
                        belt=pdata.get("belt", "white"),
                        difficulty=pdata.get("difficulty", "medium"),
                        prompt=pdata.get("prompt", ""),
                    )
                )
            except Exception:
                details.append(ProblemDetail(id=pid, title=pid))

        return ProblemListResponse(problems=problem_ids, details=details)

    def get_problem(self, problem_id: str) -> dict[str, Any]:
        """Loads canonical data for a specific problem kata."""
        return ProblemLoader.load_problem(problem_id)
