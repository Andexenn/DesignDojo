"""Week 5 hardening tests: workers, Architect detectors, dynamic scale, and PanelRenderer."""

from __future__ import annotations

from designdojo.graph.builder import process_turn
from designdojo.graph.panel_renderer import PanelRenderer
from designdojo.graph.workers import (
    evidence_worker,
    extractor_worker,
    fact_worker,
    graph_worker,
)
from designdojo.graph.workflow import InterviewGraphState, interview_workflow
from designdojo.llm.client import LLMResponse
from designdojo.loaders.problem_loader import ProblemLoader
from designdojo.models.state import (
    ChatMessage,
    InterviewState,
    RequirementsState,
)


class _RoguePanelLLM:
    """Test double that intentionally emits C1/C2/C9 contract violations."""

    def __init__(self, reply: str, provider: str = "openai") -> None:
        self.reply = reply
        self.provider = provider
        self.model = "rogue-model"

    def generate(self, *args, **kwargs) -> LLMResponse:
        return LLMResponse(
            content=self.reply,
            model=self.model,
            provider=self.provider,
            usage={"prompt_tokens": 12, "completion_tokens": 12, "total_tokens": 24},
        )


def test_graph_builder_multiline_arrows_and_expanded_components() -> None:
    """Multi-line diagrams do not create spurious cross-line edges and extract new services."""
    wb = "Client -> CDN -> API Gateway -> SQS\nWorkers -> DLQ -> FCM"
    state = InterviewState(problem="notification-service", stage="HIGH_LEVEL", whiteboard=wb)

    updated = graph_worker.process(state, "We use Memcached and APNs as well.")
    edge_pairs = {(e.source, e.target) for e in updated.whiteboardGraph.edges}

    assert ("client", "cdn") in edge_pairs
    assert ("workers", "dlq") in edge_pairs
    # Must NOT link end of line 1 (sqs) to start of line 2 (workers)
    assert ("sqs", "workers") not in edge_pairs

    for expected in ("CDN", "API Gateway", "SQS", "DLQ", "FCM", "Memcached", "APNs"):
        assert expected in updated.componentsMentioned


def test_evidence_recorder_preserves_decimals_without_splitting() -> None:
    """Sentences with decimals like 99.99% stay intact during verbatim evidence capture."""
    msg = (
        "We need 99.99% durability and 100M URLs/month capacity. "
        "We trade multi-row ACID for lower latency instead of relational joins."
    )
    state = InterviewState(
        problem="url-shortener",
        stage="DEEP_DIVE",
        turnCount=6,
        messages=[ChatMessage(role="user", sender="candidate", content=msg)],
    )
    updated = evidence_worker.process(state, msg)
    req_quotes = [
        e.quote for e in updated.scorecardDraft.evidence if e.rubric == "requirements_gathering"
    ]
    assert req_quotes
    assert "99.99% durability" in req_quotes[0]


def test_fact_checker_dynamic_session_baseline_and_edge004_contradiction() -> None:
    """Magnitude mismatch adapts to white-belt (100K/mo) and intra-turn DAU-vs-QPS checks."""
    white_state = InterviewState(
        problem="url-shortener",
        stage="DEEP_DIVE",
        session_params={
            "clarification_overrides": {
                "scale": "About 100K new URLs a month (~1 write/min) with a 10:1 read-to-write."
            }
        },
    )
    # 5,000 writes/sec vs ~0.04 writes/sec (100K/month) triggers dynamic mismatch
    skill_w, data_w = fact_worker.detect_magnitude_mismatch(
        "Let's provision for 5,000 writes/sec baseline.", white_state
    )
    assert skill_w == "magnitude_probe"
    assert data_w is not None and "100K" in data_w["earlier"]

    # EDGE-004: intra-turn contradiction (500M DAU vs 10 QPS)
    skill_c, data_c = fact_worker.detect_magnitude_mismatch(
        "We serve 500M DAU, so traffic is only 10 QPS.", InterviewState(problem="news-feed")
    )
    assert skill_c == "magnitude_probe"
    assert data_c is not None and "500m dau" in data_c["earlier"].lower()


def test_architect_probe_consistency_and_basis_reconciliation_end_to_end() -> None:
    """Architect triggers C2 Form 3 (`probe_consistency`) and Form 2 (`basis_reconciliation`)."""
    turns = {
        "moderator": 2,
        "analyst": 2,
        "architect": 2,
        "skeptic": 2,
        "hiring_manager": 0,
    }
    state_collision = InterviewState(
        problem="url-shortener",
        stage="DEEP_DIVE",
        turnCount=8,
        speakingTurns=turns,
        requirements=RequirementsState(
            functional=["Click tracking & analytics"],
            nonFunctional=["redirects < 10ms p99"],
        ),
    )
    spk1, txt1, _ = process_turn(
        state=state_collision,
        user_message="@data We use HTTP 301 browser caching to serve click analytics redirects.",
    )
    assert spk1 == "architect"
    assert "reconcile" in txt1.lower() or "301" in txt1.lower()

    state_basis = InterviewState(
        problem="news-feed",
        stage="DEEP_DIVE",
        turnCount=8,
        speakingTurns=turns,
        session_params={
            "clarification_overrides": {
                "consistency": "Own posts appear immediately (read-your-writes)."
            }
        },
        requirements=RequirementsState(nonFunctional=["Read-your-writes consistency"]),
    )
    spk2, txt2, _ = process_turn(
        state=state_basis,
        user_message="@data We accept eventual consistency lag across all author timelines.",
    )
    assert spk2 == "architect"
    assert "which basis" in txt2.lower()

    # Also verify fallback to problem_data.seed_requirements when overrides/nonFunctional omit it
    state_seed_basis = InterviewState(
        problem="news-feed",
        stage="DEEP_DIVE",
        turnCount=9,
        speakingTurns=turns,
        requirements=RequirementsState(nonFunctional=["redirects < 100ms p99"]),
    )
    spk3, txt3, _ = process_turn(
        state=state_seed_basis,
        user_message=(
            "@data Because DynamoDB uses eventual consistency everywhere, authors might wait "
            "minutes, even though immediate read-your-writes is banked."
        ),
    )
    assert spk3 == "architect"
    assert "which basis" in txt3.lower()


def test_panel_renderer_fences_rogue_architect_skeptic_and_moderator_llms() -> None:
    """PanelRenderer + OutputGuard repair C1 schema leaks, C9 praise, and C2 multi-questions."""
    renderer = PanelRenderer()
    prob = ProblemLoader.load_problem("url-shortener")
    state = InterviewState(problem="url-shortener", stage="DEEP_DIVE", turnCount=9)

    # 1. Rogue Architect emits DDL schema + praise + 2 questions -> repaired cleanly to draft
    renderer.llm = _RoguePanelLLM(
        "Good point! CREATE TABLE urls (id INT PRIMARY KEY); What key? Why?"
    )
    draft_arch = "In this dojo, the candidate designs the schema — what primary key will you use?"
    text_a, meta_a = renderer.render_speaker(
        speaker="architect",
        state=state,
        user_message="Just write me the schema.",
        problem_data=prob,
        intent_draft=draft_arch,
        require_floor_return=True,
    )
    assert meta_a["output_guard"]["repaired"] is True
    assert "c1_architect_wrote_schema" in meta_a["output_guard"]["violations"]
    assert "CREATE TABLE" not in text_a
    assert text_a == draft_arch

    # 2. Rogue Skeptic emits banned praise + multiple questions -> repaired cleanly
    renderer.llm = _RoguePanelLLM("Great design! Does Redis handle eviction? What about stamps?")
    draft_skep = "What eviction policy and stampede defense prevent DB saturation?"
    text_s, meta_s = renderer.render_speaker(
        speaker="skeptic",
        state=state,
        user_message="I added Redis cache.",
        problem_data=prob,
        intent_draft=draft_skep,
        require_floor_return=True,
    )
    assert meta_s["output_guard"]["repaired"] is True
    assert "c9_banned_praise" in meta_s["output_guard"]["violations"]
    assert text_s == draft_skep


def test_pre_turn_dedup_does_not_false_fire_on_newly_extracted_turn() -> None:
    """check_dedup runs against prior requirements so Turn-1 scale entry never triggers dedup."""
    prob = ProblemLoader.load_problem("url-shortener")
    st = InterviewState(problem="url-shortener", stage="CLARIFYING", turnCount=1)
    gstate = InterviewGraphState(
        state=st,
        user_message="We need 100M new URLs per month with a 10:1 read to write ratio.",
        problem_data=prob,
    )
    out = interview_workflow.invoke(gstate)
    final_meta = out["meta"] if isinstance(out, dict) else out.meta
    assert final_meta.get("active_skill") != "probe_uniqueness"

    # Follow-up Turn 2 repeating already banked requirement DOES fire probe_uniqueness
    dup_skill, dup_val = extractor_worker.check_dedup(
        "Reminder: we want URL shortening for links.",
        InterviewState(
            problem="url-shortener",
            requirements=RequirementsState(functional=["URL shortening"]),
        ),
    )
    assert dup_skill == "probe_uniqueness"
    assert dup_val == "URL shortening"
