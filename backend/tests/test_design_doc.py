"""Issue #31: the live design doc is engine-sourced and never regresses."""

from __future__ import annotations

from designdojo.graph.workers.design_doc import DesignDocWorker
from designdojo.models.state import (
    ChatMessage,
    CoverageTopic,
    GraphEdge,
    GraphNode,
    InterviewState,
    RequirementsState,
    ToolExecutionRecord,
    WhiteboardGraph,
)


def _state() -> InterviewState:
    state = InterviewState(problem="url-shortener", turnCount=4)
    state.requirements = RequirementsState(
        functional=["URL shortening", "Custom alias support"],
        nonFunctional=["Low latency targets"],
        scaleEstimates=["100M URLs per month", "10:1 read/write ratio"],
    )
    state.messages = [
        ChatMessage(role="user", sender="candidate", content="POST /links creates a short link."),
        ChatMessage(role="assistant", sender="analyst", content="How do you resolve GET /{code}?"),
        ChatMessage(
            role="user",
            sender="candidate",
            content="GET /{code} redirects to the target.",
        ),
    ]
    state.whiteboardGraph = WhiteboardGraph(
        nodes=[
            GraphNode(id="svc", label="Link Service", category="service"),
            GraphNode(id="db", label="Links", category="database"),
        ],
        edges=[GraphEdge(source="svc", target="db", label="reads/writes")],
    )
    state.coverage = {
        "sharding": CoverageTopic(
            topic="sharding",
            covered=True,
            turn_covered=3,
            evidence_quote="We shard by the short code prefix.",
        )
    }
    state.toolCalls = [
        ToolExecutionRecord(
            tool="estimate_qps",
            caller="analyst",
            turn=4,
            result={"summary": "40 writes/s average (~80 peak); ~120 GB/year"},
        )
    ]
    return state


def test_design_doc_uses_engine_state_for_every_section() -> None:
    state = DesignDocWorker().process(_state(), "")

    doc = state.designDoc
    assert [item.text for item in doc.functional] == [
        "URL shortening",
        "Custom alias support",
    ]
    assert [item.text for item in doc.non_functional] == ["Low latency targets"]
    assert "100M URLs per month" in [item.text for item in doc.capacity]
    assert "40 writes/s average (~80 peak); ~120 GB/year" in [
        item.text for item in doc.capacity
    ]

    assert {(api.method, api.path) for api in doc.apis} == {
        ("POST", "/links"),
        ("GET", "/{code}"),
    }
    assert doc.data_model[0].name == "Links"
    assert doc.data_model[0].relationships == ["Link Service → Links"]
    assert doc.tradeoffs[0].topic == "sharding"
    assert "short code prefix" in doc.tradeoffs[0].decision


def test_design_doc_never_regresses_on_a_later_empty_turn() -> None:
    worker = DesignDocWorker()
    state = worker.process(_state(), "")
    before = state.designDoc.model_dump()

    state.turnCount = 5
    state.messages.append(
        ChatMessage(role="user", sender="candidate", content="No new design details.")
    )
    state = worker.process(state, "")

    after = state.designDoc.model_dump()
    for key in ("functional", "non_functional", "capacity", "apis", "data_model", "tradeoffs"):
        assert after[key] == before[key]
    assert state.designDoc.updated_at_turn == 5


def test_design_doc_stays_empty_when_the_engine_has_nothing() -> None:
    state = DesignDocWorker().process(InterviewState(turnCount=1), "")

    doc = state.designDoc
    assert doc.functional == []
    assert doc.non_functional == []
    assert doc.capacity == []
    assert doc.apis == []
    assert doc.data_model == []
    assert doc.tradeoffs == []


def test_cache_nodes_are_not_data_model_entities() -> None:
    """A CDN/Redis node is infrastructure, not a data-model entity (issue from UI)."""
    from designdojo.models.state import GraphEdge, GraphNode, WhiteboardGraph

    state = InterviewState(problem="url-shortener", turnCount=4)
    state.whiteboardGraph = WhiteboardGraph(
        nodes=[
            GraphNode(id="cdn", label="CDN", category="cache"),
            GraphNode(id="db", label="Links", category="database"),
        ],
        edges=[GraphEdge(source="cdn", target="db")],
    )

    doc = DesignDocWorker().process(state, "").designDoc

    assert [entity.name for entity in doc.data_model] == ["Links"]
