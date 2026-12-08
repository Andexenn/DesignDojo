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


def estimate_qps(
    volume: float,
    period: str = "month",
    *,
    peak_factor: float | None = None,
    record_bytes: int | None = None,
) -> dict[str, Any]:
    """Calculates average QPS, peak QPS, and annual storage estimates from raw volume.

    ``peak_factor``/``record_bytes`` come from the session's parameter tuple so the
    Analyst, Design Doc and Skeptic all quote the same numbers (a 10x Tet tuple must
    not fall back to the 2.5x default).
    """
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

    factor = float(peak_factor) if peak_factor and peak_factor > 0 else DEFAULT_PEAK_FACTOR
    record_size = (
        int(record_bytes) if record_bytes and record_bytes > 0 else DEFAULT_RECORD_BYTES
    )
    avg_qps = volume / seconds
    peak_qps = avg_qps * factor
    multiplier = 12 if "month" in period_lower else 365 if "day" in period_lower else 1
    # GB (1e9) to match derive_scale_metrics instead of GiB.
    storage_gb_year = (volume * multiplier * record_size) / 1e9

    return {
        "volume": volume,
        "period": period,
        "peak_factor": factor,
        "record_bytes": record_size,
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
