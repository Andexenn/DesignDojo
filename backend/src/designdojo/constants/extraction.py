"""Shared regexes and keyword tables for requirement extraction, evidence, and bank matching."""

from __future__ import annotations

import re

# Quantitative scale metric regexes (shared between pre-turn extractor and Analyst)
SCALE_PATTERNS: tuple[str, ...] = (
    (
        r"\b\d+[\d,.]*\s*(?:[KkMmBb]|million|billion|thousand)?\s*"
        r"(?:(?:new|active|total|shortened|incoming|unique)\s+)?"
        r"(?:DAU|MAU|users?|requests?|posts?|URLs?|notifications?|events?|messages?|writes?|reads?|queries?)"
        r"(?:\s*(?:/|(?:per|a)\s+)(?:sec|second|day|month|year|hr|hour))?\b"
    ),
    (
        r"\b\d+\s*(?::|to)\s*\d+\s*"
        r"(?:read[- ]to[- ]write|write[- ]to[- ]read|read/write|ratio)?\b"
    ),
    r"\b\d+[\d,.]*\s*(?:qps|rps|tps)\b",
    (
        r"\b(?:latency|p99|p95|p50|response time)\s*"
        r"(?:<|<=|under|around|~)?\s*\d+\s*(?:ms|s|seconds?)\b"
    ),
    r"\b\d+\s*(?:ms|s|seconds?)\s*(?:latency|p99|p95|response time)\b",
    r"\b\d+\s*(?:days?|months?|years?)\s*(?:retention|durability|storage)?\b",
)

# Functional requirement patterns with word boundaries and negative lookaheads
FUNC_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bshorten(?:ing|ed|s)?\b", re.IGNORECASE), "URL shortening"),
    (re.compile(r"\bredirect(?:ion|s|ed)?\b", re.IGNORECASE), "URL redirection"),
    (re.compile(r"\b(?:custom\s+)?alias(?:es)?\b", re.IGNORECASE), "Custom alias support"),
    (re.compile(r"\bexpir(?:y|ation|e|es|ed)\b", re.IGNORECASE), "Link expiration"),
    (
        re.compile(r"\banalytics|metrics|click\s+tracking\b", re.IGNORECASE),
        "Click tracking & analytics",
    ),
    (re.compile(r"\bemail(?:s)?\b", re.IGNORECASE), "Email delivery channel"),
    (re.compile(r"\bsms\b", re.IGNORECASE), "SMS delivery channel"),
    (
        re.compile(
            r"\b(?:mobile\s+push|push\s+notifications?|apns|fcm|push)\b(?!\s*back)",
            re.IGNORECASE,
        ),
        "Mobile push notifications",
    ),
    (
        re.compile(r"\b(?:(?:activity|news|timeline)\s+)?feed\b(?!\s*back)", re.IGNORECASE),
        "Timeline feed view",
    ),
    (
        re.compile(
            r"\b(?:social\s+graph|follow\s*/\s*unfollow|follow(?:ing|ers)?)\b(?!\s*up)",
            re.IGNORECASE,
        ),
        "Social graph & follow",
    ),
)

# Non-functional requirement patterns (factual, never invents SLAs)
NON_FUNC_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b(?:high\s+)?availability\b", re.IGNORECASE), "High availability"),
    (re.compile(r"\b(?:low\s+)?latency\b", re.IGNORECASE), "Low latency targets"),
    (re.compile(r"\bdurability\b", re.IGNORECASE), "Data durability"),
    (
        re.compile(
            r"\b(?:strong|eventual|read[- ]your[- ]writes)?\s*consistency\b", re.IGNORECASE
        ),
        "Consistency requirements",
    ),
    (re.compile(r"\bidempotent|idempotency\b", re.IGNORECASE), "Idempotency"),
    (re.compile(r"\brate\s*limit(?:ing|er)?\b", re.IGNORECASE), "Rate limiting"),
)

# Inquiry detection cues for bank membership matching
INQUIRY_STARTERS: tuple[str, ...] = (
    "what",
    "how",
    "can we",
    "do we",
    "is there",
    "are we",
    "what's",
    "whats",
    "should we",
    "will the",
    "does the",
    "tell me",
    "give me",
)

INQUIRY_PHRASES: tuple[str, ...] = (
    "write volume",
    "read volume",
    "expected scale",
    "traffic volume",
    "peak rps",
    "peak qps",
    "max rps",
    "retention",
    "how long",
    "custom alias",
    "analytics",
    "sla",
    "latency target",
)

# Out-of-bank parameter indicators triggering DEV-008 deny_out_of_bank
OUT_OF_BANK_INDICATORS: tuple[str, ...] = (
    "peak rps",
    "peak qps",
    "max rps",
    "maximum rps",
    "geographic",
    "regions",
    "countries",
    "global vs",
    "hardware",
    "instance type",
    "how many servers",
    "cpu",
    "ram size",
    "network bandwidth",
    "nic",
    "bandwidth capacity",
    "budget",
    "cost limit",
    "cloud budget",
)

# Evidence recorder clues & unarticulated assertion filters (DEV-004 / HIR-002)
UNARTICULATED_MARKERS: tuple[str, ...] = ("no discussion needed", "just standard", "obviously")

RUBRIC_CLUES: tuple[tuple[str, list[str]], ...] = (
    (
        "requirements_gathering",
        ["dau", "qps", "read-to-write", "urls/month", "latency <", "durability"],
    ),
    (
        "data_modeling",
        [
            "partition key",
            "primary key",
            "postgres",
            "redis",
            "dynamodb",
            "cassandra",
            "sharding",
            "schema",
        ],
    ),
    (
        "scalability_reasoning",
        [
            "outage",
            "circuit breaker",
            "stampede",
            "failover",
            "cache eviction",
            "lru",
            "replication",
        ],
    ),
    (
        "trade_off_articulation",
        [
            "we trade",
            "trade-off",
            "instead of",
            "compromise",
            "gain",
            "sacrifice",
            "better than",
        ],
    ),
)
