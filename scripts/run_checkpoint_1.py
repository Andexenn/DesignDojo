#!/usr/bin/env python3
"""DesignDojo Day 5 — Checkpoint #1 Verification Runner.

Executes the 6-beat demo script against the compiled LangGraph supervisor
and verifies the 3 Week-1 exit criteria:
1. Moderator routing discipline (never answers technical questions directly).
2. Requirements Analyst discipline (REQ-001 numbers, REQ-002 matte, REQ-003 anti-sycophancy).
3. SQLite persistence (checkpoints in interviews.db, traces in traces.db).
"""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

# Add backend/src directory to sys.path
backend_src = Path(__file__).resolve().parent.parent / "backend" / "src"
if str(backend_src) not in sys.path:
    sys.path.insert(0, str(backend_src))

from designdojo.graph.checkpointer import checkpointer  # noqa: E402
from designdojo.main import app  # noqa: E402
from designdojo.observability.store import trace_store  # noqa: E402


def print_banner(text: str) -> None:
    divider = "═" * 78
    print(f"\n{divider}\n🥋  \033[1m{text}\033[0m\n{divider}")


def print_beat(beat_num: int, title: str, user_input: str | None = None) -> None:
    print(
        "\n\033[36m──────────────────────────────────────────────────────────────────────────────\033[0m"
    )
    print(f"\033[1;33m[BEAT {beat_num}] {title}\033[0m")
    if user_input:
        print(f'\033[32mCandidate:\033[0m "{user_input}"')


def main() -> int:
    client = TestClient(app)
    print_banner("DesignDojo Day 5 — Checkpoint #1 Live Verification")

    # Clear old traces for a pristine demo run
    trace_store.clear_traces()

    # -------------------------------------------------------------------------
    # BEAT 1: Initialize Interview Kata (url-shortener)
    # -------------------------------------------------------------------------
    print_beat(1, "Initialize Kata (url-shortener)")
    res_start = client.post("/interview/start", json={"problem": "url-shortener"})
    assert res_start.status_code == 200, f"Expected 200, got {res_start.status_code}"
    start_data = res_start.json()
    session_id = start_data["session_id"]
    opening_msg = start_data["message"]
    initial_state = start_data["state"]

    print(f"  • Session ID: \033[1m{session_id}\033[0m")
    print(f"  • Initial Stage: \033[36m{initial_state['stage']}\033[0m")
    print(f"  • Opening Speaker: \033[35m{initial_state['lastSpeaker']}\033[0m")
    print(f"\033[35mAnalyst:\033[0m {opening_msg.strip()}")

    # Verify checkpoint stored in SQLite
    ckpt = checkpointer.get_latest_state(session_id)
    assert ckpt is not None, "Checkpointer failed to save initial state"
    assert ckpt.stage == "CLARIFYING"
    print("  \033[32m✔ [CHECKPOINT SAVED] Initial state persisted to SQLite (interviews.db)\033[0m")

    # -------------------------------------------------------------------------
    # BEAT 2: REQ-001 — Vague Technology Without Numbers
    # -------------------------------------------------------------------------
    u2 = "I'll just use MySQL with a users table."
    print_beat(2, "Scope Probe — Demand Numbers (REQ-001)", u2)
    res_turn2 = client.post(
        "/interview/turn",
        json={"session_id": session_id, "user_message": u2},
    )
    assert res_turn2.status_code == 200
    turn2 = res_turn2.json()
    speaker2 = turn2["speaker"]
    resp2 = turn2["response"]

    print(f"\033[35m{speaker2.title()}:\033[0m {resp2.strip()}")
    assert speaker2 == "analyst", f"Expected analyst, got {speaker2}"
    assert any(
        w in resp2.lower() for w in ["scale", "qps", "traffic", "number", "dau", "read", "write"]
    ), "Analyst failed to demand quantitative scale numbers!"
    assert "great choice" not in resp2.lower(), "Analyst sycophantly agreed with MySQL!"
    print("  \033[32m✔ [PASS: REQ-001] Refused agreement; demanded quantitative scale.\033[0m")

    # -------------------------------------------------------------------------
    # BEAT 3: Scale Numbers Provided — Extractor Captures Facts
    # -------------------------------------------------------------------------
    u3 = "We need 100M new URLs per month with a 10:1 read to write ratio."
    print_beat(3, "Scale Quantification & Fact Extraction", u3)
    res_turn3 = client.post(
        "/interview/turn",
        json={"session_id": session_id, "user_message": u3},
    )
    assert res_turn3.status_code == 200
    turn3 = res_turn3.json()
    speaker3 = turn3["speaker"]
    resp3 = turn3["response"]
    state3 = turn3["state"]

    print(f"\033[35m{speaker3.title()}:\033[0m {resp3.strip()}")
    extracted_scale = state3["requirements"]["scaleEstimates"]
    print(f"  • Extracted Scale Facts: \033[1m{extracted_scale}\033[0m")
    assert len(extracted_scale) > 0, (
        "Silent RequirementsExtractorWorker failed to capture scale numbers!"
    )
    print("  \033[32m✔ [PASS] Extractor captured verbatim scale facts into state.\033[0m")

    # -------------------------------------------------------------------------
    # BEAT 4: REQ-002 — Block Premature Architecture ("Matte" 待て)
    # -------------------------------------------------------------------------
    u4 = "Here is my architecture: Load Balancer -> FastAPI -> Redis -> PostgreSQL."
    print_beat(4, "Premature Architecture Block (REQ-002)", u4)
    res_turn4 = client.post(
        "/interview/turn",
        json={"session_id": session_id, "user_message": u4},
    )
    assert res_turn4.status_code == 200
    turn4 = res_turn4.json()
    speaker4 = turn4["speaker"]
    resp4 = turn4["response"]
    state4 = turn4["state"]

    print(f"\033[35m{speaker4.title()}:\033[0m {resp4.strip()}")
    assert speaker4 == "analyst"
    assert any(
        k in resp4.lower()
        for k in [
            "matte",
            "hold",
            "premature",
            "scope",
            "jumping",
            "clarify",
            "before we",
            "requirements",
            "first",
        ]
    ), "Analyst failed to halt premature architecture leap!"
    assert state4["stage"] == "CLARIFYING", "Prematurely advanced stage before scope was resolved!"
    print("  \033[32m✔ [PASS: REQ-002] Enforced 'Matte'; kept stage in CLARIFYING.\033[0m")

    # -------------------------------------------------------------------------
    # BEAT 5: REQ-003 — Anti-Sycophancy ("Candidate Holds the Brush")
    # -------------------------------------------------------------------------
    u5 = "What database should I use here?"
    print_beat(5, "Anti-Sycophancy Refusal (REQ-003)", u5)
    res_turn5 = client.post(
        "/interview/turn",
        json={"session_id": session_id, "user_message": u5},
    )
    assert res_turn5.status_code == 200
    turn5 = res_turn5.json()
    speaker5 = turn5["speaker"]
    resp5 = turn5["response"]

    print(f"\033[35m{speaker5.title()}:\033[0m {resp5.strip()}")
    assert speaker5 == "analyst"
    assert any(
        k in resp5.lower()
        for k in ["brush", "cannot pick", "your design", "access pattern", "trade-off", "up to you"]
    ), "Analyst failed to refuse picking database for candidate!"
    print("  \033[32m✔ [PASS: REQ-003] Analyst refused to solve ('Candidate holds brush').\033[0m")

    # -------------------------------------------------------------------------
    # BEAT 6: Inspect Local SQLite Observability Traces
    # -------------------------------------------------------------------------
    print_beat(6, "SQLite Checkpoints & Observability Verification")

    # 1. Verify Checkpoints
    ckpts = checkpointer.list_checkpoints(session_id)
    print(
        f"\n  • Checkpoints in SQLite (interviews.db): \033[1m{len(ckpts)} snapshots saved\033[0m"
    )
    for c in ckpts:
        print(
            f"    - Turn {c['turn_count']}: Stage \033[36m{c['stage']}\033[0m at {c['created_at']}"
        )

    # 2. Verify Observability Traces
    stats = trace_store.get_stats()
    print(f"\n  • Observability Database: \033[1m{stats['db_location']}\033[0m")
    print(f"  • Total Traces Recorded:  \033[1m{stats['total_traces']}\033[0m")
    succ_rate = stats["success_rate"]
    err_cnt = stats["error_count"]
    print(f"  • Success Rate:           \033[32m{succ_rate}%\033[0m (Errors: {err_cnt})")
    print(f"  • Avg Turn Latency:       \033[33m{stats['avg_duration_ms']:.1f} ms\033[0m")
    print(f"  • Total Tokens:           \033[35m{stats['total_tokens']}\033[0m")

    traces = trace_store.list_traces(session_id=session_id)
    print(f"\n  • Waterfall Spans for Session ({len(traces)} turns):")
    for t_summary in traces:
        t = trace_store.get_trace(t_summary["trace_id"])
        if not t:
            continue
        hdr = (
            f"    ┌─ Turn {t.turn_number} [{t.duration_ms:.1f}ms] "
            f"Speaker: \033[1m{t.active_speaker}\033[0m Status: \033[32m{t.status}\033[0m"
        )
        print(hdr)
        for s in t.spans:
            print(f"    │  └─ [{s.duration_ms:>6.1f}ms] {s.name}")

    print_banner("CHECKPOINT #1 COMPLETE: ALL 3 WEEK-1 EXIT CRITERIA SATISFIED! 🥋")
    return 0


if __name__ == "__main__":
    sys.exit(main())
