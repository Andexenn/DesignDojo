from __future__ import annotations

from designdojo.graph.workers import (
    coverage_worker,
    extractor_worker,
    fact_worker,
    graph_worker,
)
from designdojo.graph.workflow import InterviewGraphState, interview_workflow
from designdojo.loaders.problem_loader import ProblemLoader
from designdojo.models.state import (
    ChatMessage,
    CoverageTopic,
    EvidenceItem,
    InterviewState,
    ScorecardDraft,
)
from designdojo.tools.analyst_tools import estimate_qps
from designdojo.tools.architect_tools import get_consistency_reference
from designdojo.tools.hiring_tools import calculate_score, evaluate_session_scores, verify_quote
from designdojo.tools.moderator_tools import stage_gate_status
from designdojo.tools.skeptic_tools import simulate_load


def test_analyst_tools_estimate_qps():
    """Validates math tool: 100M/month -> ~38.6 writes/s."""
    res = estimate_qps(100_000_000, "month")
    assert 38.0 <= res["avg_qps"] <= 39.0
    assert 90.0 <= res["peak_qps"] <= 100.0
    assert res["estimated_annual_storage_gb"] > 500


def test_architect_tools_consistency_reference():
    """Validates consistency fact checking tool against canon."""
    cas = get_consistency_reference("cassandra")
    assert "Tunable" in cas["model"]
    assert "AP in CAP" in cas["fact"]


def test_skeptic_tools_simulate_load():
    """Validates load simulation under 100x surge."""
    sim = simulate_load(400.0, 100.0)
    assert sim["spike_qps"] == 40000.0
    assert "40,000" in sim["recommended_probe"]


def test_hiring_tools_verify_quote_strictly():
    """Validates strict verbatim quote verification (HIR-002)."""
    messages = [
        ChatMessage(role="user", sender="candidate", content="We expect 100M URLs per month."),
        ChatMessage(role="assistant", sender="analyst", content="Understood."),
    ]
    assert verify_quote("100M URLs per month", messages) is True
    # Fabricated / hallucinated quote MUST be rejected
    assert verify_quote("We need 99.999% five nines availability", messages) is False


def test_hiring_tools_calculate_score_and_belt():
    """Validates 100-point score formula and belt assignment."""
    scores = {
        "requirements_gathering": 4,
        "data_modeling": 5,
        "scalability_reasoning": 4,
        "trade_off_articulation": 5,
    }
    res = calculate_score(scores)
    # (4/5*20) + (5/5*25) + (4/5*30) + (5/5*25) = 16 + 25 + 24 + 25 = 90 (Blue Belt)
    assert res["total_score"] == 90
    assert res["belt"] == "blue"


def test_moderator_tools_stage_gate_status():
    """Validates exit criteria tracking."""
    state = InterviewState(problem="url-shortener", stage="CLARIFYING")
    info = stage_gate_status(state)
    assert info["ready_to_advance"] is False
    assert len(info["missing"]) > 0


def test_silent_worker_requirements_extractor():
    """Validates Requirements Extractor silent worker."""
    state = InterviewState(problem="url-shortener", stage="CLARIFYING")
    user_msg = "We expect 100M new URLs a month with a 10 to 1 ratio and latency < 100ms p99."
    updated = extractor_worker.process(state, user_msg)

    assert len(updated.requirements.scaleEstimates) >= 2
    scale_text = " ".join(updated.requirements.scaleEstimates).lower()
    assert "100m new urls a month" in scale_text
    assert "10 to 1" in scale_text


def test_silent_worker_graph_builder_parses_whiteboard():
    """Validates Graph Builder worker parsing whiteboard syntax into React Flow nodes/edges."""
    state = InterviewState(
        problem="url-shortener",
        stage="HIGH_LEVEL",
        whiteboard="Client -> Load Balancer -> Web Service -> Redis -> Postgres",
    )
    updated = graph_worker.process(state, "Here is the basic layout.")

    nodes = updated.whiteboardGraph.nodes
    edges = updated.whiteboardGraph.edges
    assert len(nodes) >= 4
    assert len(edges) >= 3
    labels = [n.label.lower() for n in nodes]
    assert "client" in labels
    assert "redis" in labels
    assert "postgres" in labels
    assert "Postgres" in updated.componentsMentioned
    assert "Redis" in updated.componentsMentioned


def test_graph_builder_extracts_extended_kata_components():
    """New kata vocabulary is recognised from prose and whiteboards."""
    state = InterviewState(
        problem="chat-messaging",
        stage="HIGH_LEVEL",
        whiteboard="Client -> WebSocket Gateway -> Matching Service -> Transcode Worker",
    )
    updated = graph_worker.process(
        state,
        "The pipeline also uses a Fetcher Worker and a Reconciliation Worker.",
    )

    for expected in (
        "WebSocket Gateway",
        "Matching Service",
        "Transcode Worker",
        "Fetcher Worker",
        "Reconciliation Worker",
    ):
        assert expected in updated.componentsMentioned


def test_graph_builder_parses_chat_arrows_without_whiteboard():
    """Pure-chat arrow flows populate whiteboardGraph while long prose arrows are ignored."""
    state = InterviewState(problem="url-shortener", stage="HIGH_LEVEL", whiteboard="")
    msg = "Here is my architecture: Load Balancer -> FastAPI -> Redis -> PostgreSQL."
    updated = graph_worker.process(state, msg)

    edge_pairs = {(e.source, e.target) for e in updated.whiteboardGraph.edges}
    assert ("load_balancer", "fastapi") in edge_pairs
    assert ("fastapi", "redis") in edge_pairs
    assert ("redis", "postgresql") in edge_pairs
    assert len(updated.whiteboardGraph.edges) == 3

    # Long conversational sentence containing '->' must NOT pollute the component graph
    prose_state = InterviewState(problem="url-shortener", stage="DEEP_DIVE", whiteboard="")
    prose_msg = (
        "If traffic spikes suddenly across multiple regions -> "
        "we should probably add more capacity and rate limit clients."
    )
    prose_updated = graph_worker.process(prose_state, prose_msg)
    assert len(prose_updated.whiteboardGraph.nodes) == 0
    assert len(prose_updated.whiteboardGraph.edges) == 0


def test_hiring_tools_pure_chat_can_reach_scalability_5_without_whiteboard():
    """Candidates in pure chat / CLI can still earn 5/5 scalability without whiteboard arrows."""
    prob = ProblemLoader.load_problem("url-shortener")

    deep_state = InterviewState(
        problem="url-shortener",
        stage="WRAP_UP",
        turnCount=12,
        whiteboard="",
        componentsMentioned=["Load Balancer", "Redis", "Kafka", "DynamoDB"],
        coverage={
            "caching": CoverageTopic(topic="caching", covered=True, turn_covered=6),
            "failure_resilience": CoverageTopic(
                topic="failure_resilience", covered=True, turn_covered=8
            ),
        },
        scorecardDraft=ScorecardDraft(
            evidence=[
                EvidenceItem(
                    rubric="scalability_reasoning",
                    quote="Use Redis single-flight locking to prevent cache stampede.",
                    turn=6,
                ),
            ]
        ),
        messages=[
            ChatMessage(
                role="user",
                sender="candidate",
                content="Use Redis single-flight locking to prevent cache stampede.",
            ),
            ChatMessage(
                role="user",
                sender="candidate",
                content="Add circuit breakers and graceful degradation during regional loss.",
            ),
        ],
    )
    deep_eval = evaluate_session_scores(deep_state, prob, is_provisional=False)
    assert deep_eval["scores"]["scalability_reasoning"] == 5

    # Minimal 1-quote, 1-component turn without whiteboard still caps at 4/5
    shallow_state = InterviewState(
        problem="url-shortener",
        stage="WRAP_UP",
        turnCount=10,
        whiteboard="",
        componentsMentioned=["Redis"],
        scorecardDraft=ScorecardDraft(
            evidence=[
                EvidenceItem(
                    rubric="scalability_reasoning",
                    quote="Use Redis cache for reads.",
                    turn=5,
                ),
            ]
        ),
        messages=[
            ChatMessage(role="user", sender="candidate", content="Use Redis cache for reads."),
            ChatMessage(role="user", sender="candidate", content="Ready to wrap up."),
        ],
    )
    shallow_eval = evaluate_session_scores(shallow_state, prob, is_provisional=False)
    assert shallow_eval["scores"]["scalability_reasoning"] == 4


def test_silent_worker_coverage_tracker():
    """Validates Coverage Tracker worker marking deep dive topics."""
    state = InterviewState(problem="url-shortener", stage="DEEP_DIVE")
    user_msg = "We shard by hash(code) and use Redis for LRU cache with circuit breakers."
    updated = coverage_worker.process(state, user_msg)

    assert "sharding" in updated.coverage and updated.coverage["sharding"].covered
    assert "caching" in updated.coverage and updated.coverage["caching"].covered
    assert (
        "failure_resilience" in updated.coverage and updated.coverage["failure_resilience"].covered
    )
    assert updated.exitCriteria.get("deep_dive_topics_covered") is True


def test_silent_worker_fact_checker_detects_misconception():
    """Validates Fact Checker worker detecting Cassandra instant consistency claim (EDGE-001)."""
    state = InterviewState(problem="url-shortener", stage="DEEP_DIVE")
    user_msg = "Since Cassandra gives instant multi-region consistency, we will just use that."
    updated = fact_worker.process(state, user_msg)

    assert len(updated.unresolvedQuestions) >= 1
    assert "Cassandra" in updated.unresolvedQuestions[0]


def test_compiled_langgraph_workflow_turn():
    """Verifies that compiled LangGraph supervisor workflow runs end-to-end with tools & workers."""
    state = InterviewState(problem="url-shortener", stage="CLARIFYING", turnCount=1)
    gstate = InterviewGraphState(
        state=state,
        user_message="We need 100M URLs per month with a 10:1 read/write ratio.",
    )

    result = interview_workflow.invoke(gstate)

    final_state = result["state"] if isinstance(result, dict) else result.state
    speaker = result["active_speaker"] if isinstance(result, dict) else result.active_speaker
    response_text = result["response_text"] if isinstance(result, dict) else result.response_text

    assert speaker == "analyst"
    assert len(response_text) > 10
    # Tool execution records MUST be present in state
    assert len(final_state.toolCalls) >= 1
    assert any(tc.tool == "stage_gate_status" for tc in final_state.toolCalls)


def test_process_turn_exposes_turn_metrics():
    """Verifies process_turn attaches tok/s and context telemetry into state.route.turn_metrics."""
    from designdojo.graph.builder import process_turn

    state = InterviewState(problem="url-shortener", stage="CLARIFYING", turnCount=1)
    speaker, reply, updated = process_turn(
        state=state,
        user_message="What is our expected monthly write volume?",
        session_id="metrics-test",
    )
    assert speaker == "analyst"
    assert isinstance(reply, str) and reply
    tm = (updated.route or {}).get("turn_metrics")
    assert isinstance(tm, dict)
    assert tm["duration_ms"] >= 0.0
    assert tm["tokens_per_sec"] >= 0.0
    assert tm["context_tokens"] > 0
    assert tm["context_estimated"] is True
    assert tm["max_session_tokens"] >= 1000
    assert tm["context_messages"] >= 1
    assert tm["total_messages"] >= 1


def test_llm_client_extracts_llama_timings_and_computes_fallback_tps():
    """LLMClient parses llama.cpp `timings.predicted_per_second` and falls back to latency."""
    from designdojo.llm.client import UniversalLLMClient

    client = UniversalLLMClient(
        provider="openai",
        api_key="local",
        base_url="http://127.0.0.1:8080/v1",
        model="qwen3.5:4B",
    )

    llama_payload = {
        "model": "qwen3.5:4B",
        "choices": [{"message": {"content": "What throughput do you expect?"}}],
        "usage": {"prompt_tokens": 512, "completion_tokens": 12, "total_tokens": 524},
        "timings": {"predicted_per_second": 14.8, "predicted_n": 12, "predicted_ms": 810.0},
    }
    parsed = client._parse_openai_response(llama_payload)
    finalized = client._finalize_response_telemetry(
        parsed,
        [{"role": "user", "content": "hi"}],
        latency_ms=2500.0,
    )
    assert finalized.tokens_per_sec == 14.8
    assert finalized.latency_ms == 2500.0
    assert finalized.usage["prompt_tokens"] == 512

    cloud_payload = {
        "model": "gpt-4o-mini",
        "choices": [{"message": {"content": "How many reads per second?"}}],
        "usage": {"prompt_tokens": 400, "completion_tokens": 40, "total_tokens": 440},
    }
    cloud_parsed = client._parse_openai_response(cloud_payload)
    cloud_final = client._finalize_response_telemetry(
        cloud_parsed,
        [{"role": "user", "content": "hi"}],
        latency_ms=2000.0,
    )
    assert cloud_final.tokens_per_sec == 20.0
    assert cloud_final.latency_ms == 2000.0


def test_start_interview_populates_initial_turn_metrics(tmp_path):
    """start_interview() initializes baseline context telemetry so Turn 0 never shows 0 tok."""
    from designdojo.graph.checkpointer import InterviewCheckpointer
    from designdojo.services.interview_service import InterviewService

    svc = InterviewService(checkpointer=InterviewCheckpointer(str(tmp_path / "cp.db")))
    started = svc.start_interview(problem_id="url-shortener")
    tm = (started.state.route or {}).get("turn_metrics")
    assert isinstance(tm, dict)
    assert tm["context_tokens"] > 0
    assert tm["context_estimated"] is True
    assert tm["context_messages"] == 1
    assert tm["max_session_tokens"] >= 1000
