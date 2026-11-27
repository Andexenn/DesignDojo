from __future__ import annotations

from typing import Any

from designdojo.constants.architecture import (
    DEFAULT_PEAK_FACTOR,
    DEFAULT_RECORD_BYTES,
    SECONDS_PER_DAY,
    SECONDS_PER_MONTH,
    SECONDS_PER_YEAR,
)
from designdojo.loaders.problem_loader import ProblemLoader
from designdojo.loaders.session_sampler import derive_scale_facts


def estimate_qps(volume: float, period: str = "month") -> dict[str, Any]:
    """Calculates average QPS, peak QPS, and annual storage estimates from raw volume."""
    period_lower = period.lower()
    if "month" in period_lower:
        seconds = SECONDS_PER_MONTH
    elif "day" in period_lower:
        seconds = SECONDS_PER_DAY
    elif "sec" in period_lower:
        seconds = 1
    elif "year" in period_lower:
        seconds = SECONDS_PER_YEAR
    else:
        seconds = SECONDS_PER_MONTH

    avg_qps = volume / seconds
    peak_qps = avg_qps * DEFAULT_PEAK_FACTOR
    multiplier = 12 if "month" in period_lower else 365 if "day" in period_lower else 1
    storage_gb_year = (volume * multiplier * DEFAULT_RECORD_BYTES) / (1024**3)

    return {
        "volume": volume,
        "period": period,
        "avg_qps": round(avg_qps, 2),
        "peak_qps": round(peak_qps, 2),
        "estimated_annual_storage_gb": round(storage_gb_year, 2),
        "summary": (
            f"{round(avg_qps, 1)} writes/s average (~{round(peak_qps, 0)} peak); "
            f"~{round(storage_gb_year, 0)} GB/year"
        ),
    }


def get_scale_facts(
    problem_id: str,
    session_params: dict[str, Any] | None = None,
) -> list[str]:
    """Derives session-accurate scale facts from `scale_input` tuples (never static prose)."""
    if session_params and session_params.get("derived_scale_facts"):
        return list(session_params["derived_scale_facts"])
    try:
        pdata = ProblemLoader.load_problem(problem_id)
        return derive_scale_facts(pdata, session_params)
    except Exception:
        return []
