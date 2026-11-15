from __future__ import annotations

from typing import Any

from designdojo.loaders.problem_loader import ProblemLoader


def estimate_qps(volume: float, period: str = "month") -> dict[str, Any]:
    """Calculates average QPS, peak QPS, and annual storage estimates from raw volume."""
    period_lower = period.lower()
    if "month" in period_lower:
        seconds = 30 * 24 * 3600  # 2,592,000s
    elif "day" in period_lower:
        seconds = 24 * 3600  # 86,400s
    elif "sec" in period_lower:
        seconds = 1
    elif "year" in period_lower:
        seconds = 365 * 24 * 3600
    else:
        seconds = 30 * 24 * 3600

    avg_qps = volume / seconds
    peak_qps = avg_qps * 2.5  # Standard 2.5x peak factor
    # Standard estimate: 500 bytes per record
    multiplier = 12 if "month" in period_lower else 365 if "day" in period_lower else 1
    storage_gb_year = (volume * multiplier * 500) / (1024**3)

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


def get_scale_facts(problem_id: str) -> list[str]:
    """Retrieves canonical scale facts for the problem to sanity-check candidate math."""
    try:
        pdata = ProblemLoader.load_problem(problem_id)
        return pdata.get("scale_facts", [])
    except Exception:
        return []
