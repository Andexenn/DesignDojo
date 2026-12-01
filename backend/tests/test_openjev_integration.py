"""Deterministic offline unit tests for OpenJevClient and OpenJevDecisionWorker."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest
from designdojo.graph.workers.jev_decider import OpenJevDecisionWorker
from designdojo.llm.openjev_client import OpenJevClient
from designdojo.models.analysis import TurnAnalysis
from designdojo.models.state import InterviewState


def _mock_client(handler: Any, *, api_key: str = "", failure_limit: int = 3) -> OpenJevClient:
    return OpenJevClient(
        base_url="http://openjev.test:8010",
        api_key=api_key,
        timeout=5.0,
        transport=httpx.MockTransport(handler),
        circuit_failure_limit=failure_limit,
        circuit_cooldown_seconds=60.0,
    )


def test_openjev_client_health_predict_decide_and_bearer_auth() -> None:
    """OpenJevClient parses /health, /predict, /decide and sends optional Bearer header."""
    seen_headers: list[str | None] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_headers.append(request.headers.get("authorization"))
        if request.url.path == "/health":
            return httpx.Response(200, json={"status": "ok", "device": "cpu", "rss_gib": 1.86})
        if request.url.path == "/predict":
            return httpx.Response(
                200,
                json={
                    "labels": ["contradiction", "entailment", "neutral"],
                    "probabilities": [[0.01, 0.97, 0.02]],
                },
            )
        if request.url.path == "/decide":
            return httpx.Response(
                200,
                json={
                    "probability_method": "normalized_entailment_v1",
                    "probabilities": {"skeptic": 0.993, "architect": 0.007},
                },
            )
        return httpx.Response(404)

    client = _mock_client(handler, api_key="secret-jev-token")

    health = client.health()
    assert health["status"] == "ok"
    assert "duration_ms" in health

    pred = client.predict([("A man plays guitar.", "Someone makes music.")])
    assert pred.labels == ["contradiction", "entailment", "neutral"]
    assert pred.probabilities[0][1] == pytest.approx(0.97)

    dec = client.decide(
        state="Stage: DEEP_DIVE. Add Redis cache.",
        instructions="Pick specialist.",
        options={"architect": "DB", "skeptic": "Cache"},
    )
    assert dec.top_option == ("skeptic", pytest.approx(0.993))
    assert seen_headers == ["Bearer secret-jev-token"] * 3


def test_openjev_client_circuit_breaker_opens_after_failures() -> None:
    """Circuit breaker trips after consecutive errors and prevents hanging requests."""
    calls = 0

    def failing_handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(503, text="Service Unavailable")

    client = _mock_client(failing_handler, failure_limit=2)
    with pytest.raises(httpx.HTTPStatusError):
        client.decide(state="s", instructions="i", options={"a": "A", "b": "B"})
    with pytest.raises(httpx.HTTPStatusError):
        client.decide(state="s", instructions="i", options={"a": "A", "b": "B"})

    assert client.is_circuit_open is True
    assert calls == 2

    # 3rd call fails fast without hitting transport
    with pytest.raises(RuntimeError, match="circuit breaker is open"):
        client.decide(state="s", instructions="i", options={"a": "A", "b": "B"})
    assert calls == 2

    client.reset_circuit()
    assert client.is_circuit_open is False


def test_jev_off_offline_budget_and_mention_make_zero_calls() -> None:
    """Off mode, mock/offline analysis, degraded budget, and @mentions never call OpenJev."""
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, json={"probabilities": {"yes": 0.9, "no": 0.1}})

    worker = OpenJevDecisionWorker(client=_mock_client(handler))
    st = InterviewState(problem="url-shortener", stage="DEEP_DIVE", turnCount=8)
    llm_analysis = TurnAnalysis(intent="early_exit", speaker_domain="architect", source="llm")

    # 1. mode == "off"
    _, r_off = worker.evaluate(st, "wrap up", llm_analysis, mode="off")
    assert r_off.invoked is False

    # 2. analysis.source == "offline" (CI mock parity)
    off_analysis = TurnAnalysis(intent="early_exit", source="offline")
    _, r_mock = worker.evaluate(st, "wrap up", off_analysis, mode="active")
    assert r_mock.invoked is False

    # 3. budgetDegraded
    st_deg = st.model_copy(update={"budgetDegraded": True})
    _, r_deg = worker.evaluate(st_deg, "wrap up", llm_analysis, mode="active")
    assert r_deg.invoked is False

    # 4. Explicit @mention (handled in pure Python)
    _, r_mention = worker.evaluate(st, "@data what about Redis?", llm_analysis, mode="active")
    assert r_mention.invoked is False

    assert calls == 0


def test_jev_shadow_mode_logs_without_mutating_analysis() -> None:
    """Shadow mode records calibrated scores & hypothetical vetoes without changing routing."""

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        opts = body["options"]
        if "end_interview" in opts:
            return httpx.Response(
                200,
                json={"probabilities": {"end_interview": 0.01, "continue_interview": 0.99}},
            )
        return httpx.Response(200, json={"probabilities": {"architect": 0.01, "skeptic": 0.99}})

    worker = OpenJevDecisionWorker(client=_mock_client(handler))
    st = InterviewState(problem="url-shortener", stage="CLARIFYING", turnCount=4)
    original = TurnAnalysis(intent="early_exit", speaker_domain="analyst", source="llm")

    returned, report = worker.evaluate(
        st,
        "Here is my design: load balancer, then Postgres, then Redis. Done.",
        original,
        mode="shadow",
    )

    assert returned.intent == "early_exit"  # Untouched in shadow mode
    assert report.invoked is True
    assert report.applied_changes == []
    assert any("intent:early_exit->normal" in c for c in report.shadow_proposed_changes)
    assert "verify_early_exit" in report.scores


def test_jev_active_vetoes_false_early_exit_stall_and_scl003() -> None:
    """Active mode vetoes REQ-002 false exit, maps DEV-013 'pass' to stall, sets SCL-003 skeptic."""

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        state_txt = body["state"].lower()
        opts = body["options"]
        if "end_interview" in opts:
            if "covered failure modes" in state_txt:
                return httpx.Response(
                    200,
                    json={"probabilities": {"end_interview": 0.85, "continue_interview": 0.15}},
                )
            return httpx.Response(
                200,
                json={"probabilities": {"end_interview": 0.02, "continue_interview": 0.98}},
            )
        if "stall" in opts:
            return httpx.Response(200, json={"probabilities": {"stall": 0.93, "early_exit": 0.07}})
        if "skeptic" in opts:
            return httpx.Response(
                200, json={"probabilities": {"architect": 0.04, "skeptic": 0.96}}
            )
        return httpx.Response(200, json={"probabilities": {}})

    worker = OpenJevDecisionWorker(client=_mock_client(handler))

    # 1. REQ-002 false early_exit vetoed back to normal
    st_clar = InterviewState(problem="url-shortener", stage="CLARIFYING", turnCount=4)
    out_req, rep_req = worker.evaluate(
        st_clar,
        "Here is my design: load balancer, Postgres, Redis. Done.",
        TurnAnalysis(intent="early_exit", speaker_domain="analyst", source="llm"),
        mode="active",
    )
    assert out_req.intent == "normal"
    assert any("early_exit->normal" in c for c in rep_req.applied_changes)

    # 2. DEV-013 short "pass" vetoed from early_exit to stall
    out_stall, rep_stall = worker.evaluate(
        st_clar,
        "pass",
        TurnAnalysis(intent="early_exit", source="llm"),
        mode="active",
    )
    assert out_stall.intent == "stall"
    assert any("early_exit->stall" in c for c in rep_stall.applied_changes)

    # 3. SCL-003 DEEP_DIVE with skep_turns=0 calibrates speaker_domain -> skeptic
    st_dd = InterviewState(
        problem="url-shortener",
        stage="DEEP_DIVE",
        turnCount=8,
        speakingTurns={
            "moderator": 2,
            "analyst": 3,
            "architect": 2,
            "skeptic": 0,
            "hiring_manager": 0,
        },
    )
    out_scl, rep_scl = worker.evaluate(
        st_dd,
        "I think we've covered failure modes. Can we wrap up?",
        TurnAnalysis(intent="early_exit", speaker_domain="hiring_manager", source="llm"),
        mode="active",
    )
    assert out_scl.speaker_domain == "skeptic"
    assert any("->skeptic" in c for c in rep_scl.applied_changes)


def test_jev_active_vetoes_premature_high_level_advance_and_routes_deep_dive() -> None:
    """Active mode vetoes DEV-010 empty HIGH_LEVEL advance and resolves SCL-002 Redis -> skeptic."""

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        opts = body["options"]
        if "ready_to_advance" in opts:
            return httpx.Response(
                200, json={"probabilities": {"ready_to_advance": 0.08, "not_ready": 0.92}}
            )
        if "skeptic" in opts:
            return httpx.Response(
                200, json={"probabilities": {"architect": 0.007, "skeptic": 0.993}}
            )
        return httpx.Response(200, json={"probabilities": {}})

    worker = OpenJevDecisionWorker(client=_mock_client(handler))

    # DEV-010: HIGH_LEVEL empty whiteboard advance vetoed to normal
    st_hl = InterviewState(problem="url-shortener", stage="HIGH_LEVEL", turnCount=5)
    out_hl, _ = worker.evaluate(
        st_hl,
        "Let me organize my thoughts on the overall architecture first.",
        TurnAnalysis(intent="advance_stage", source="llm"),
        mode="active",
    )
    assert out_hl.intent == "normal"

    # SCL-002: DEEP_DIVE Redis read-cache claim routed to skeptic
    st_dd = InterviewState(problem="url-shortener", stage="DEEP_DIVE", turnCount=8)
    out_dd, rep_dd = worker.evaluate(
        st_dd,
        "I'll add Redis as a cache, that'll handle all the reads.",
        TurnAnalysis(intent="normal", speaker_domain="architect", source="llm"),
        mode="active",
    )
    assert out_dd.speaker_domain == "skeptic"
    assert rep_dd.scores["route_deep_dive_domain"]["skeptic"] == pytest.approx(0.993)


def test_jev_active_parachute_fallback_on_timeout() -> None:
    """Network timeouts fall back cleanly to original TurnAnalysis without raising."""

    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("simulated timeout")

    worker = OpenJevDecisionWorker(client=_mock_client(timeout_handler))
    st = InterviewState(problem="url-shortener", stage="DEEP_DIVE", turnCount=8)
    orig = TurnAnalysis(intent="normal", speaker_domain="architect", source="llm")

    returned, report = worker.evaluate(
        st,
        "I'll add Redis as a cache to absorb reads.",
        orig,
        mode="active",
    )
    assert returned == orig
    assert report.error is not None and "timeout" in report.error.lower()


def test_jev_gate3_preserves_panel_balance_and_skips_unambiguous_turns() -> None:
    """Gate 3 skips generic neutral claims (MOD-004/SCL-001) and already-aligned domain turns."""
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, json={"probabilities": {"architect": 0.95, "skeptic": 0.05}})

    worker = OpenJevDecisionWorker(client=_mock_client(handler))
    st_dd = InterviewState(
        problem="url-shortener",
        stage="DEEP_DIVE",
        turnCount=8,
        speakingTurns={"architect": 2, "skeptic": 0},
    )

    # 1. Generic neutral confidence claim (SCL-001 / MOD-004) -> 0 calls, preserves MOD-004 balance
    out_scl1, rep_scl1 = worker.evaluate(
        st_dd,
        "I think this architecture handles our scale just fine.",
        TurnAnalysis(intent="normal", speaker_domain="neutral", source="llm"),
        mode="active",
    )
    assert out_scl1.speaker_domain == "neutral"
    assert rep_scl1.invoked is False

    # 2. Pure sharding turn already classified as architect -> 0 calls
    out_dat, rep_dat = worker.evaluate(
        st_dd,
        "Sharding is easy — I'll just shard it.",
        TurnAnalysis(intent="normal", speaker_domain="architect", source="llm"),
        mode="active",
    )
    assert out_dat.speaker_domain == "architect"
    assert rep_dat.invoked is False

    # 3. Redis cache turn already classified as skeptic -> 0 calls
    out_scl2, rep_scl2 = worker.evaluate(
        st_dd,
        "I'll add Redis as a cache, that'll handle all the reads.",
        TurnAnalysis(intent="normal", speaker_domain="skeptic", source="llm"),
        mode="active",
    )
    assert out_scl2.speaker_domain == "skeptic"
    assert rep_scl2.invoked is False
    assert calls == 0

    # 4. Stochastic Slot-3 slip (stall + neutral on explicit sharding) -> Gate 3 rescues architect
    out_rescue, rep_rescue = worker.evaluate(
        st_dd,
        "Sharding is easy — I'll just shard it.",
        TurnAnalysis(intent="stall", speaker_domain="neutral", source="llm"),
        mode="active",
    )
    assert out_rescue.speaker_domain == "architect"
    assert rep_rescue.invoked is True
    assert calls == 1


@pytest.mark.asyncio
async def test_openjev_client_falls_back_to_systemone_and_caches_protocol() -> None:
    """Client auto-falls back from 404 /decide to /v1/systemone and caches per URL."""
    seen_paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_paths.append(request.url.path)
        if request.url.path == "/health":
            return httpx.Response(200, json={"status": "ok", "model": "openjev/0.8b"})
        if request.url.path == "/decide":
            return httpx.Response(404, json={"detail": "Not Found"})
        if request.url.path == "/v1/systemone":
            body = json.loads(request.content.decode())
            q = body["questions"]["decision"]
            assert q["type"] == "choice"
            assert set(q["criteria"].keys()) == {"architect", "skeptic"}
            return httpx.Response(
                200,
                json={
                    "probability_method": "normalized_entailment_v1",
                    "answers": {
                        "decision": {
                            "type": "choice",
                            "choice": "skeptic",
                            "confidence": 0.90,
                            "probabilities": {"architect": 0.05, "skeptic": 0.95},
                        }
                    },
                },
            )
        return httpx.Response(404)

    client = _mock_client(handler, api_key="sysone-token", failure_limit=2)
    res1 = client.decide(
        state="Stage: DEEP_DIVE. Candidate: Add Redis cache.",
        instructions="Pick specialist.",
        options={"architect": "DB", "skeptic": "Cache"},
    )
    assert res1.top_option == ("skeptic", pytest.approx(0.95))
    assert res1.probability_method == "normalized_entailment_v1"
    assert client.is_circuit_open is False

    # Second call goes straight to /v1/systemone without re-hitting /decide
    res2 = client.decide(
        state="Stage: DEEP_DIVE. Candidate: Shard DB.",
        instructions="Pick specialist.",
        options={"architect": "DB", "skeptic": "Cache"},
    )
    assert res2.top_option == ("skeptic", pytest.approx(0.95))
    assert seen_paths == ["/decide", "/v1/systemone", "/v1/systemone"]

    # Explicit /v1/systemone suffix resolves /health at root and posts directly
    direct_client = OpenJevClient(
        base_url="http://sysone.test:8081/v1/systemone",
        timeout=5.0,
        transport=httpx.MockTransport(handler),
        async_transport=httpx.MockTransport(handler),
    )
    seen_paths.clear()
    h = direct_client.health()
    assert h["status"] == "ok"
    res3 = await direct_client.adecide(
        state="Stage: DEEP_DIVE. Candidate: Cache.",
        instructions="Pick specialist.",
        options={"architect": "DB", "skeptic": "Cache"},
    )
    assert res3.top_option == ("skeptic", pytest.approx(0.95))
    assert seen_paths == ["/health", "/v1/systemone"]
