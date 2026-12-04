"""Drive a complete URL-shortener kata against a running DesignDojo server.

Plays a competent candidate end to end: scope, scale, API, data model, caching,
failure modes and trade-offs, then asks for the wrap-up so the scorecard is produced.

Usage:
    .venv\\Scripts\\python.exe scripts\\demo_url_shortener.py
    .venv\\Scripts\\python.exe scripts\\demo_url_shortener.py --pause
    .venv\\Scripts\\python.exe scripts\\demo_url_shortener.py --base-url http://127.0.0.1:8000

The turns below are written for the `url-shortener` kata. `--problem` is accepted so the
harness can be pointed elsewhere, but the answers will not match another problem's canon.
"""

from __future__ import annotations

import argparse
import sys
import time
from typing import Any

import httpx

WHITEBOARD = "\n".join(
    [
        "Client -> CDN -> Load Balancer -> API Gateway -> Redirect Service",
        "Redirect Service -> Cache Layer (Redis) -> KV Store (DynamoDB)",
        "Redirect Service -> Kafka -> Analytics Worker",
        "API Gateway -> Rate Limiter",
    ]
)

# (message, whiteboard or None) pairs, ordered as a real candidate would answer.
TURNS: list[tuple[str, str | None]] = [
    (
        "Before designing anything, let me pin the scope. The service shortens a long URL to a "
        "7-character code, redirects on a short link, and records click analytics. Expected "
        "volume is 100 million new URLs per month with a 10:1 read-to-write ratio, so roughly "
        "380 redirect reads per second on average and a p99 redirect latency target of 50 ms. "
        "Custom aliases and link expiry are out of scope for v1.",
        None,
    ),
    (
        "Non-functional requirements: 99.99% availability for the redirect path, since a dead "
        "redirect breaks every link already shared. Redirects must survive the loss of a single "
        "availability zone. I can accept eventual consistency for click analytics but not for "
        "the short-code mapping itself, because a lost mapping is a dead link. Mappings are "
        "retained for 5 years, analytics for 90 days.",
        None,
    ),
    (
        "API surface: POST /urls takes a long URL and returns a code, and it must be idempotent "
        "on a client-supplied idempotency key so a retried request does not mint a second code. "
        "GET /{code} returns a 301 redirect. GET /urls/{code}/stats returns click counts. "
        "Rate limiting belongs at the gateway with a 429 and a Retry-After header.",
        None,
    ),
    (
        "Here is the high-level shape. A client hits the CDN for hot links, then the load "
        "balancer, then the API gateway. The redirect service reads through a Redis cache in "
        "front of DynamoDB. Writes go through the key generation service and then the store, and "
        "click events go to Kafka for the analytics worker.",
        WHITEBOARD,
    ),
    (
        "For key generation I am choosing base62 over a UUID because it keeps the code at 7 "
        "characters instead of 36, which matters for link length and for cache-key size. The "
        "trade-off is that base62 needs a collision strategy, so I pre-generate codes in blocks "
        "and lease a block to each key-generation pod. A single generator would be a single point "
        "of failure, so I run several with disjoint leased ranges and a small gap on restart.",
        WHITEBOARD,
    ),
    (
        "Data model: partition key is the short code itself, hashed, so lookups are a single "
        "point read. The value holds the long URL, owner id, created_at and a TTL of 5 years. I "
        "am choosing DynamoDB over Postgres because the access pattern is a pure key lookup at "
        "high write volume, at the cost of giving up ad-hoc SQL queries and joining click data "
        "transactionally.",
        WHITEBOARD,
    ),
    (
        "Caching is cache-aside with Redis, sized for a 90% hit rate on the read path. I expect "
        "a cache stampede when a popular key expires, so I coalesce concurrent misses behind a "
        "single flight and add jittered TTLs. I am choosing Redis over an in-process cache "
        "because every redirect node must agree on invalidations, at the cost of one extra "
        "network hop of about a millisecond and a tier I have to operate.",
        WHITEBOARD,
    ),
    (
        "At scale I shard the store by short-code hash so writes spread evenly. A single hot "
        "link is the real risk: a celebrity link can hammer one shard, so I keep hot reads in "
        "Redis with a longer TTL and serve them from the CDN where possible. Click events go "
        "through Kafka, and if the analytics consumer falls behind I drop analytics events "
        "rather than slow the redirect path.",
        WHITEBOARD,
    ),
    (
        "Failure modes. If Redis is unavailable I fall back to DynamoDB behind a circuit breaker "
        "so a cache outage degrades latency instead of failing redirects. If a whole AZ dies, the "
        "load balancer shifts traffic to the surviving shards. For regional failure I run active-"
        "active with asynchronous replication, which is safe here because short codes are globally "
        "unique, so the same key never conflicts across regions.",
        WHITEBOARD,
    ),
    (
        "Two trade-offs I want to be explicit about. I am choosing asynchronous analytics writes "
        "over synchronous ones because redirect latency matters more than dashboard freshness, at "
        "the cost of up to about 60 seconds of lost click data on a crash. I am also choosing a "
        "pre-generated code pool over hashing the long URL, because hashing needs a collision "
        "check on every write and leaks information about the target.",
        WHITEBOARD,
    ),
]


def post(client: httpx.Client, path: str, payload: dict[str, Any]) -> dict[str, Any]:
    """POSTs JSON and prints the server's error body instead of raising on 4xx/5xx."""
    response = client.post(path, json=payload)
    if response.status_code >= 400:
        print(f"\n[HTTP {response.status_code}] {path}\n{response.text}\n")
        sys.exit(1)
    return response.json()


def summarise_state(state: dict[str, Any]) -> str:
    """One-line progress readout from the returned interview state."""
    requirements = state.get("requirements") or {}
    functional = len(requirements.get("functional") or [])
    scale = len(requirements.get("scaleEstimates") or [])
    return (
        f"stage={state.get('stage')} turn={state.get('turnCount')} "
        f"functional={functional} scale={scale} "
        f"components={len(state.get('componentsMentioned') or [])}"
    )


def main() -> int:
    # Line-buffer so progress appears while a turn is still running under a pipe or a file.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--problem", default="url-shortener")
    parser.add_argument("--target-belt", default=None)
    parser.add_argument(
        "--turns",
        type=int,
        default=len(TURNS),
        help=f"How many of the {len(TURNS)} scripted turns to send",
    )
    parser.add_argument(
        "--pause",
        action="store_true",
        help="Wait for Enter between turns so you can follow along in the browser",
    )
    parser.add_argument("--timeout", type=float, default=180.0)
    args = parser.parse_args()

    limits = max(1, min(args.turns, len(TURNS)))
    with httpx.Client(base_url=args.base_url, timeout=args.timeout) as client:
        try:
            client.get("/health").raise_for_status()
        except Exception as exc:  # noqa: BLE001 - surfaced to the operator verbatim
            print(f"Cannot reach {args.base_url}: {exc}")
            print("Start the app first:  .venv\\Scripts\\python.exe -m designdojo.cli web")
            return 1

        print(f"DesignDojo demo driver -> {args.base_url} ({args.problem})")
        started = post(
            client,
            "/interview/start",
            {"problem": args.problem, "target_belt": args.target_belt},
        )
        session_id = started["session_id"]
        print(f"session: {session_id}\n")
        print(f"PANEL: {started['message']}\n")

        for index, (message, whiteboard) in enumerate(TURNS[:limits], start=1):
            if args.pause:
                input(f"[turn {index}] press Enter to send...")
            payload = {
                "session_id": session_id,
                "user_message": message,
                "whiteboard": whiteboard,
                "action": "chat",
            }
            t0 = time.perf_counter()
            result = post(client, "/interview/turn", payload)
            elapsed = (time.perf_counter() - t0) * 1000
            print(f"[turn {index}] {elapsed:,.0f} ms  {summarise_state(result['state'])}")
            print(f"CANDIDATE: {message}")
            print(f"PANEL: {result['response']}\n")

        print("Requesting wrap-up to force the scorecard...")
        wrap = post(
            client,
            "/interview/turn",
            {
                "session_id": session_id,
                "user_message": "That is my design. I would like the wrap-up and my scorecard.",
                "whiteboard": WHITEBOARD,
                "action": "request_wrap_up",
            },
        )
        print(f"PANEL: {wrap['response']}\n")

        final = client.get(f"/interview/{session_id}").json()
        state = final.get("state", final)
        print(summarise_state(state))
        print(f"stage: {state.get('stage')}")

        scorecard = state.get("finalScorecard")
        if scorecard:
            print(f"\nBELT: {str(scorecard.get('belt') or '').upper()}")
            print(f"TOTAL: {scorecard.get('total_score')}/100")
            for name, dimension in (scorecard.get("dimensions") or {}).items():
                score = dimension.get("score")
                note = dimension.get("justification") or dimension.get("reason") or ""
                print(f"  {name:26} {score}/5  {note}")
            if scorecard.get("status") == "provisional":
                print("(provisional scorecard)")
        else:
            draft = state.get("scorecardDraft") or {}
            print("\nNo final scorecard in state. Draft evidence captured:")
            for item in draft.get("evidence") or []:
                print(f"  [{item.get('rubric')}] {item.get('quote')}")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
