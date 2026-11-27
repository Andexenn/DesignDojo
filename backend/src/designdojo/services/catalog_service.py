"""Service managing system design problem kata discovery and metadata."""

from __future__ import annotations

from typing import Any

from designdojo.loaders.problem_loader import ProblemLoader
from designdojo.loaders.session_sampler import derive_brief_labels, get_brief_belt_range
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
                floor_b, ceil_b = get_brief_belt_range(pdata)
                default_belt, derived_difficulty = derive_brief_labels(floor_b, ceil_b)
                struct_meta = pdata.get("structural_metadata", {})
                details.append(
                    ProblemDetail(
                        id=pid,
                        title=pdata.get("title", pid),
                        belt=pdata.get("belt", default_belt),
                        belt_range={"floor": floor_b, "ceiling": ceil_b},
                        floor_belt=floor_b,
                        ceiling_belt=ceil_b,
                        difficulty=pdata.get("difficulty", derived_difficulty),
                        prompt=pdata.get("prompt", ""),
                        canonical_architecture=struct_meta.get("canonical_architecture", ""),
                    )
                )
            except Exception:
                details.append(ProblemDetail(id=pid, title=pid))

        return ProblemListResponse(problems=problem_ids, details=details)

    def get_problem(self, problem_id: str) -> dict[str, Any]:
        """Loads canonical data for a specific problem kata."""
        return ProblemLoader.load_problem(problem_id)
