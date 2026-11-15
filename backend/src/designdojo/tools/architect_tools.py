from __future__ import annotations

from designdojo.loaders.problem_loader import ProblemLoader

ENGINE_CONSISTENCY_MAP = {
    "cassandra": {
        "engine": "Apache Cassandra",
        "model": "Tunable / Eventual consistency",
        "fact": (
            "Cassandra is AP in CAP; it achieves tunable consistency (ONE, QUORUM, ALL), "
            "not instant global ACID consistency."
        ),
        "common_misconception": "Cassandra gives instant multi-region consistency.",
    },
    "dynamodb": {
        "engine": "Amazon DynamoDB",
        "model": "Single-region strong/eventual; global tables are eventually consistent",
        "fact": (
            "DynamoDB Global Tables use asynchronous replication with ~1s p99 replication lag; "
            "not instant multi-region strong consistency."
        ),
        "common_misconception": (
            "Global tables provide synchronized multi-region transactions without latency."
        ),
    },
    "postgres": {
        "engine": "PostgreSQL",
        "model": "ACID transactional (Read Committed / Serializable)",
        "fact": (
            "Postgres provides full ACID transactions on a single node or sync replica; "
            "sharding requires Citus or application partition keys."
        ),
        "common_misconception": "Postgres auto-shards across nodes seamlessly out-of-the-box.",
    },
    "redis": {
        "engine": "Redis",
        "model": "In-memory KV with asynchronous replication",
        "fact": (
            "Redis replication to replicas is asynchronous; a primary failover can lose "
            "recent unacknowledged writes."
        ),
        "common_misconception": "Redis replication guarantees zero data loss on primary failure.",
    },
}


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
