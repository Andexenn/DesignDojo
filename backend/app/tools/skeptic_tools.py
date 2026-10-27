from __future__ import annotations

from typing import Any

FAILURE_CATALOG = [
    {
        "id": "regional_outage",
        "scenario": "Total network partition in primary datacenter / region (e.g. US-East)",
        "probe": (
            "US-East just suffered a total network partition. What happens to in-flight writes "
            "and cached reads?"
        ),
        "mitigation_criteria": (
            "Circuit breaker fail-fast, fallback to degraded read replicas, "
            "cross-region replication queue."
        ),
    },
    {
        "id": "cache_stampede",
        "scenario": "Viral hot key expires simultaneously under heavy read traffic",
        "probe": (
            "Your most popular key just expired. 50,000 requests/sec hit backend database "
            "concurrently. How do you prevent DB saturation?"
        ),
        "mitigation_criteria": (
            "Probabilistic early expiration (XFetch), mutex locking (single-flight), "
            "background warming."
        ),
    },
    {
        "id": "hot_partition",
        "scenario": "One partition key receives 80% of cluster traffic",
        "probe": (
            "A celebrity link is clicked 100,000 times/sec. The partition server's CPU hits 100%. "
            "What happens to other keys on that shard?"
        ),
        "mitigation_criteria": (
            "Salting partition keys, local in-memory caching at API tier, secondary sharding."
        ),
    },
]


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
