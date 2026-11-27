from __future__ import annotations

from typing import Any

from designdojo.constants.architecture import FAILURE_CATALOG


def simulate_load(base_qps: float, multiplier: float = 100.0) -> dict[str, Any]:
    """Calculates load metrics under sudden traffic spikes (e.g. 10x or 100x)."""
    spike_qps = base_qps * multiplier
    conn_limit_standard = 5000
    db_connections_needed = int(spike_qps * 0.05)  # assuming 50ms query duration

    return {
        "base_qps": base_qps,
        "multiplier": multiplier,
        "spike_qps": spike_qps,
        "estimated_concurrent_db_queries": db_connections_needed,
        "connection_pool_exhaustion_risk": db_connections_needed > conn_limit_standard,
        "recommended_probe": (
            f"At {int(spike_qps):,} QPS (a {int(multiplier)}x surge), what breaks first: "
            "the connection pool or disk IOPS?"
        ),
    }


def get_failure_catalog() -> list[dict[str, str]]:
    """Returns catalog of resilience stress tests."""
    return FAILURE_CATALOG
