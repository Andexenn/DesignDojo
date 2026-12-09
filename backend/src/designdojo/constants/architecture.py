"""System design architecture taxonomy, coverage topics, CAP catalog, and sizing constants."""

from __future__ import annotations

# Sizing / QPS estimation constants (seconds & default assumptions)
SECONDS_PER_DAY = 24 * 3600
SECONDS_PER_MONTH = 30 * SECONDS_PER_DAY  # 2,592,000s
SECONDS_PER_YEAR = 365 * SECONDS_PER_DAY
DEFAULT_PEAK_FACTOR = 2.5
DEFAULT_RECORD_BYTES = 500

# Technical components that trigger premature-architecture interception in CLARIFYING
TECHNICAL_COMPONENTS: set[str] = {
    "kafka",
    "redis",
    "dynamodb",
    "postgres",
    "postgresql",
    "mysql",
    "mongodb",
    "cassandra",
    "load balancer",
    "api gateway",
    "microservice",
    "sharding",
    "replication",
    "s3",
    "memcached",
    "elasticsearch",
    "zookeeper",
    "etcd",
    "cdn",
    "nginx",
    "kinesis",
    "rabbitmq",
}

# Whiteboard node classification keywords
COMPONENT_CATEGORIES: dict[str, tuple[str, ...]] = {
    "client": ("client", "browser", "mobile", "app", "user"),
    "lb": ("load balancer", "lb", "nginx", "envoy", "gateway", "api gateway"),
    "cache": ("redis", "memcached", "cache", "cdn", "cloudfront"),
    "database": (
        "postgres",
        "mysql",
        "dynamodb",
        "cassandra",
        "mongodb",
        "database",
        "db",
        "sql",
        "kv store",
    ),
    "queue": ("kafka", "rabbitmq", "sqs", "event stream", "pubsub"),
    "service": ("api service", "service", "shortener service", "worker", "key generation", "auth"),
}

# Canonical components tracked into InterviewState.componentsMentioned
KNOWN_WHITEBOARD_COMPONENTS: tuple[str, ...] = (
    "Load Balancer",
    "API Gateway",
    "Redis",
    "Memcached",
    "CDN",
    "DNS",
    "Postgres",
    "MySQL",
    "Cassandra",
    "DynamoDB",
    "Kafka",
    "SQS",
    "S3",
    "Elasticsearch",
    "Key Generation Service",
    "Rate Limiter",
    "WebSocket Gateway",
    "Matching Service",
    "Transcode Worker",
    "Fetcher Worker",
    "Reconciliation Worker",
    "DLQ",
    "APNs",
    "FCM",
)

# Technical topics tracked in DEEP_DIVE coverage
CORE_COVERAGE_TOPICS: dict[str, list[str]] = {
    "sharding": ["shard", "partition key", "sharding", "hash(", "consistent hash"],
    "caching": ["cache", "redis", "memcached", "eviction", "ttl", "lru"],
    "failure_resilience": [
        "circuit breaker",
        "outage",
        "spof",
        "failover",
        "graceful degradation",
        "stampede",
    ],
    "replication_consistency": [
        "replication",
        "replica",
        "eventual consistency",
        "acid",
        "read-your-writes",
    ],
}

# Factual CAP / consistency reference catalog for Data Architect fact-checking
ENGINE_CONSISTENCY_MAP: dict[str, dict[str, str]] = {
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

# Resilience failure-drill catalog for Scalability Skeptic
FAILURE_CATALOG: list[dict[str, str]] = [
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
