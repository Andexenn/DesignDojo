"""Comprehensive regression tests for Edge-Case Execution Plan Stages 3–5 (EC-013 to EC-021)."""

from __future__ import annotations

import copy
import sys
from pathlib import Path

import yaml
from designdojo import config as config_mod
from designdojo.constants.guardrails import (
    NON_ENGLISH_NOTICE,
    NON_ENGLISH_TRANSLATED_NOTICE,
    contains_non_english_input,
)
from designdojo.graph.analyst import RequirementsAnalystNode
from designdojo.graph.builder import process_turn
from designdojo.graph.moderator import ModeratorNode
from designdojo.graph.panel_renderer import PanelRenderer
from designdojo.graph.workers import evidence_worker, extractor_worker, translator_worker
from designdojo.llm.client import LLMResponse
from designdojo.loaders.problem_loader import ProblemLoader
from designdojo.main import app
from designdojo.models.state import (
    ChatMessage,
    EvidenceItem,
    InterviewState,
    RequirementsState,
    ScorecardDraft,
)
from designdojo.observability.store import trace_store
from designdojo.tools.hiring_tools import (
    APP_VERSION,
    compute_problem_hash,
    evaluate_session_scores,
)
from designdojo.tools.moderator_tools import has_substantive_whiteboard, stage_gate_status
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from validate_bank_entry import validate_bank_entry  # noqa: E402
from validate_data import validate_eval_suite  # noqa: E402


class _CountingLiveLLM:
    provider = "openai"
    model = "counting-stub"

    def __init__(self) -> None:
        self.calls = 0

    def generate(self, *args, **kwargs) -> LLMResponse:
        self.calls += 1
        return LLMResponse(
            content="Budget check stub response?",
            model=self.model,
            provider=self.provider,
            usage={"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
        )


def test_ec013_quality_gates_block_duplicate_req_flooding_and_junk_whiteboard() -> None:
    """EC-013: Duplicate/trivial reqs and padded junk whiteboards cannot unlock stage gates."""
    flooded_state = InterviewState(
        problem="url-shortener",
        stage="CLARIFYING",
        requirements=RequirementsState(
            scaleEstimates=[
                "100M URLs/month",
                "100m urls/month!",
                "  100M URLs/month. ",
                "very big scale",
                "lots of traffic",
            ],
            functional=["URL shortening", "url shortening.", "x", "ab"],
            nonFunctional=["High availability", "high availability!"],
        ),
    )
    gate = stage_gate_status(flooded_state)
    assert gate["metrics"]["scale_count"] == 1
    assert gate["metrics"]["functional_count"] == 1
    assert gate["metrics"]["non_functional_count"] == 1
    assert gate["ready_to_advance"] is False

    # Junk whitespace or repeated characters must NOT unlock HIGH_LEVEL -> DEEP_DIVE
    junk_wb_state = InterviewState(
        problem="url-shortener",
        stage="HIGH_LEVEL",
        whiteboard="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    )
    assert has_substantive_whiteboard(junk_wb_state) is False
    mod = ModeratorNode()
    dec = mod.decide(junk_wb_state, "Still thinking about the layout.")
    assert dec.advance_stage is False

    # Real arrow topology unlocks cleanly
    good_wb_state = InterviewState(
        problem="url-shortener",
        stage="HIGH_LEVEL",
        whiteboard="Client -> Load Balancer -> API Service -> PostgreSQL",
    )
    assert has_substantive_whiteboard(good_wb_state) is True


def test_ec014_stage_exit_snapshots_immutable_and_verbatim_scale_amendments() -> None:
    """EC-014: Transition snapshots freeze counts; DEEP_DIVE revisions stay verbatim."""
    st = InterviewState(
        problem="url-shortener",
        stage="CLARIFYING",
        turnCount=3,
        requirements=RequirementsState(
            functional=["URL shortening", "URL redirection"],
            nonFunctional=["High availability"],
            scaleEstimates=["100M URLs/month", "10:1 read/write"],
        ),
    )
    _, _, st_hl = process_turn(
        st,
        "Requirements are locked down. Let's move to high-level design.",
    )
    assert st_hl.stage == "HIGH_LEVEL"
    assert "CLARIFYING" in st_hl.stageExitSnapshots
    snap_before = dict(st_hl.stageExitSnapshots["CLARIFYING"])
    assert snap_before["scale_count"] == 2
    assert snap_before["next_stage"] == "HIGH_LEVEL"

    # Mutating scale later must NOT alter the frozen CLARIFYING exit snapshot
    st_hl.requirements.scaleEstimates.append("500M URLs/month")
    assert st_hl.stageExitSnapshots["CLARIFYING"]["scale_count"] == 2

    # DEEP_DIVE scale revision stores verbatim quote & amendment log (no synthetic spike string)
    st_deep = InterviewState(
        problem="url-shortener",
        stage="DEEP_DIVE",
        turnCount=9,
        requirements=RequirementsState(scaleEstimates=["100M URLs/month"]),
    )
    _, _, st_rev = process_turn(st_deep, "Actually, traffic is 50M DAU for a viral launch.")
    assert not any("scale revision spike" in s.lower() for s in st_rev.requirements.scaleEstimates)
    assert any("50m dau" in s.lower() for s in st_rev.requirements.scaleEstimates)
    assert st_rev.requirementAmendments
    assert "50m dau" in st_rev.requirementAmendments[-1]["quote"].lower()


def test_ec015_anti_keyword_farming_news_feed_collisions_and_verify_quote_guard() -> None:
    """EC-015: Keyword stuffing blocked, news-feed collisions detected, 1-turn verify_quote held."""
    prob = ProblemLoader.load_problem("url-shortener")

    # 1. Buzzword-only stuffing cannot capture trade-off evidence or earn 5/5
    stuff_msg = "cost vs latency over lose gain trade instead tradeoff"
    st_stuff = InterviewState(
        problem="url-shortener",
        stage="DEEP_DIVE",
        turnCount=8,
        messages=[
            ChatMessage(role="user", sender="candidate", content="Earlier turn message."),
            ChatMessage(role="user", sender="candidate", content=stuff_msg),
        ],
    )
    st_after = evidence_worker.process(st_stuff, stuff_msg)
    assert len(st_after.scorecardDraft.evidence) == 0

    # Even if pre-injected, buzzword-only trade-off quotes cannot reach 4/5 or 5/5
    st_pre = InterviewState(
        problem="url-shortener",
        stage="WRAP_UP",
        turnCount=12,
        scorecardDraft=ScorecardDraft(
            evidence=[
                EvidenceItem(rubric="trade_off_articulation", quote=stuff_msg, turn=5),
                EvidenceItem(
                    rubric="trade_off_articulation",
                    quote="latency vs cost instead lose gain",
                    turn=6,
                ),
            ]
        ),
    )
    eval_stuffed = evaluate_session_scores(st_pre, prob, is_provisional=False)
    assert eval_stuffed["scores"]["trade_off_articulation"] <= 2

    # 2. news-feed consistency collisions fire for celebrity pure fan-out & denormalized Redis blobs
    st_feed = InterviewState(problem="news-feed", stage="DEEP_DIVE", turnCount=7)
    prob_feed = ProblemLoader.load_problem("news-feed")
    sk1, d1 = extractor_worker.check_consistency_collision(
        "We use pure fan-out-on-write to push 10M celebrity posts to all followers immediately.",
        st_feed,
        prob_feed,
    )
    assert sk1 == "probe_consistency"
    assert d1 is not None and "fan-out" in d1["req_b"].lower()

    sk2, d2 = extractor_worker.check_consistency_collision(
        "We store full post blobs inside every user's Redis timeline cache.",
        st_feed,
        prob_feed,
    )
    assert sk2 == "probe_consistency"
    assert d2 is not None and "redis" in d2["req_a"].lower()

    # 3. Genuine 1-turn early wrap-up (turnCount <= 3) strictly enforces verify_quote
    st_smuggle = InterviewState(
        problem="url-shortener",
        stage="WRAP_UP",
        turnCount=2,
        messages=[ChatMessage(role="user", sender="candidate", content="Wrap up now please.")],
        scorecardDraft=ScorecardDraft(
            evidence=[
                EvidenceItem(
                    rubric="data_modeling",
                    quote="Fabricated DynamoDB partition key quote never spoken.",
                    turn=1,
                )
            ]
        ),
    )
    smuggle_eval = evaluate_session_scores(st_smuggle, prob, is_provisional=False)
    assert smuggle_eval["verified_evidence"] == []


def test_ec016_bank_validator_enforces_renderability_belt_reachability_and_distinct_tiers() -> None:
    """EC-016: validate_bank_entry catches OutputGuard-breaking bank text & unreachable belts."""
    base = copy.deepcopy(ProblemLoader.load_problem("url-shortener"))

    # 1. Banned praise + multiple '?' inside clarification_bank
    bad_bank = copy.deepcopy(base)
    bad_bank["clarification_bank"][0]["answer"] = (
        "Great question! About 100M URLs? And what about retention?"
    )
    errs_bank = validate_bank_entry(bad_bank, entry_name="bad_bank.json")
    assert any("C9 banned praise" in e for e in errs_bank)
    assert any("violates C2" in e for e in errs_bank)

    # 2. Belt range [white..green] missing yellow tuple -> unreachable belt error
    bad_reach = copy.deepcopy(base)
    bad_reach["structural_metadata"]["parameter_tuples"] = [
        t
        for t in bad_reach["structural_metadata"]["parameter_tuples"]
        if t.get("calibrated_belt") != "yellow"
    ]
    errs_reach = validate_bank_entry(bad_reach, entry_name="bad_reach.json")
    assert any("unreachable belt" in e and "yellow" in e for e in errs_reach)

    # 3. Duplicate rubric anchor tiers
    bad_tiers = copy.deepcopy(base)
    bad_tiers["rubric_anchors"]["data_modeling"]["3"] = (
        bad_tiers["rubric_anchors"]["data_modeling"]["5"]
    )
    errs_tiers = validate_bank_entry(bad_tiers, entry_name="bad_tiers.json")
    assert any("tiers 1/3/5 must be distinct" in e for e in errs_tiers)


def test_ec017_non_english_auto_translates_to_english_and_falls_back_offline() -> None:
    """EC-017: Non-English turns translate to English live, keep raw copy, and fallback offline."""
    assert contains_non_english_input("Hệ thống cần xử lý lưu lượng bao nhiêu mỗi ngày?") is True
    assert contains_non_english_input("デザインについて教えてください") is True
    assert (
        contains_non_english_input(
            "We expect a 5x Tet surge on Việt Nam bridges with <100ms local gate decision."
        )
        is False
    )

    # 1. Live translation path: Vietnamese -> technical English -> routed & answered in English
    class _TranslatorStub:
        provider = "openai"
        model = "translator-stub"

        def __init__(self, output: str) -> None:
            self.output = output
            self.calls = 0

        def generate(self, *args, **kwargs) -> LLMResponse:
            self.calls += 1
            return LLMResponse(
                content=self.output,
                model=self.model,
                provider=self.provider,
                usage={"prompt_tokens": 20, "completion_tokens": 15, "total_tokens": 35},
            )

    prev_override = translator_worker._llm_override
    try:
        stub_tr = _TranslatorStub(
            "We handle 10M vehicles/day across 30 bridges using RFID tags and never block traffic."
        )
        translator_worker.llm = stub_tr
        raw_vi = (
            "Hệ thống xử lý 10M xe mỗi ngày qua 30 cây cầu dùng thẻ RFID "
            "và không bao giờ chặn xe."
        )
        _, reply_translated, st_translated = process_turn(
            InterviewState(problem="vietnam-toll-network", stage="CLARIFYING", turnCount=1),
            raw_vi,
        )
        assert stub_tr.calls == 1
        assert reply_translated.startswith(NON_ENGLISH_TRANSLATED_NOTICE)
        assert any("10M vehicles/day" in s for s in st_translated.requirements.scaleEstimates)
        assert "Vehicle identification (RFID/ANPR)" in st_translated.requirements.functional
        assert st_translated.sessionTokensUsed >= 35
        cand_msg = next(m for m in st_translated.messages if m.sender == "candidate")
        assert "10M vehicles/day" in cand_msg.content
        assert cand_msg.original_content == raw_vi

        # English with single loanword makes 0 translation LLM calls
        _, reply_en, _ = process_turn(
            InterviewState(problem="vietnam-toll-network", stage="CLARIFYING", turnCount=1),
            "What is the expected daily traffic across all bridges during Tết?",
        )
        assert stub_tr.calls == 1
        assert NON_ENGLISH_TRANSLATED_NOTICE not in reply_en
        assert NON_ENGLISH_NOTICE not in reply_en

        # 2. Offline / mock fallback keeps original text and prepends NON_ENGLISH_NOTICE
        mock_stub = _TranslatorStub("unused")
        mock_stub.provider = "mock"
        translator_worker.llm = mock_stub
        _, reply_offline, _ = process_turn(
            InterviewState(problem="vietnam-toll-network", stage="CLARIFYING", turnCount=1),
            "Hệ thống thu phí cầu đường xử lý bao nhiêu xe mỗi ngày?",
        )
        assert mock_stub.calls == 0
        assert reply_offline.startswith(NON_ENGLISH_NOTICE)
    finally:
        translator_worker._llm_override = prev_override


def test_ec018_eval_governance_validates_case_version_and_preconditions(tmp_path: Path) -> None:
    """EC-018: validate_eval_suite validates optional case_version & preconditions schema."""
    problems = {"url-shortener": ProblemLoader.load_problem("url-shortener")}
    fixtures = {"state_fresh_start": {"fixture_id": "state_fresh_start"}}

    good_yaml = tmp_path / "good_evals.yaml"
    good_yaml.write_text(
        yaml.safe_dump(
            [
                {
                    "id": "GOV-001",
                    "agent": "analyst",
                    "problem": "url-shortener",
                    "fixture": "state_fresh_start",
                    "stage": "CLARIFYING",
                    "case_version": "v2",
                    "preconditions": ["both colliding REQs banked"],
                    "should": ["responds cleanly"],
                }
            ]
        ),
        encoding="utf-8",
    )
    _, good_errs = validate_eval_suite(good_yaml, "Good Suite", problems, fixtures)
    assert good_errs == []

    bad_yaml = tmp_path / "bad_evals.yaml"
    bad_yaml.write_text(
        yaml.safe_dump(
            [
                {
                    "id": "GOV-002",
                    "agent": "analyst",
                    "problem": "url-shortener",
                    "fixture": "state_fresh_start",
                    "stage": "CLARIFYING",
                    "case_version": "invalid",
                    "preconditions": [],
                    "should": ["responds cleanly"],
                }
            ]
        ),
        encoding="utf-8",
    )
    _, bad_errs = validate_eval_suite(bad_yaml, "Bad Suite", problems, fixtures)
    assert any("case_version" in e for e in bad_errs)
    assert any("preconditions" in e for e in bad_errs)


def test_ec019_session_turn_and_token_ceilings_degrade_gracefully() -> None:
    """EC-019: Exceeding token ceiling skips live LLMs; exceeding turn ceiling forces WRAP_UP."""
    prob = ProblemLoader.load_problem("url-shortener")

    # 1. Token ceiling -> budgetDegraded skips live LLM calls in PanelRenderer & Analyst
    degraded_state = InterviewState(
        problem="url-shortener",
        stage="CLARIFYING",
        turnCount=4,
        sessionTokensUsed=config_mod.settings.max_session_tokens + 1,
        budgetDegraded=True,
    )
    stub = _CountingLiveLLM()
    renderer = PanelRenderer()
    renderer.llm = stub
    txt, meta = renderer.render_speaker(
        speaker="architect",
        state=degraded_state,
        user_message="Let's check storage.",
        problem_data=prob,
        intent_draft="What is your primary key?",
    )
    assert stub.calls == 0
    assert txt == "What is your primary key?"
    assert meta["provider"] == "rule"

    analyst = RequirementsAnalystNode()
    analyst.llm = stub
    a_txt, _, a_meta = analyst.process(
        state=degraded_state,
        user_message="Could you clarify who uses this platform?",
        problem_data=prob,
        return_meta=True,
    )
    assert stub.calls == 0
    assert a_txt.strip()
    assert a_meta["provider"] == "budget-fallback"

    # 2. Turn ceiling -> Moderator forces clean WRAP_UP transition
    over_turns = InterviewState(
        problem="url-shortener",
        stage="DEEP_DIVE",
        turnCount=config_mod.settings.max_session_turns,
    )
    spk, _, st_wrapped = process_turn(over_turns, "Let's inspect one more index detail.")
    assert spk == "hiring_manager"
    assert st_wrapped.stage == "WRAP_UP"
    assert st_wrapped.budgetDegraded is True


def test_ec020_delete_interview_session_purges_checkpoints_and_traces() -> None:
    """EC-020: DELETE /interview/{session_id} removes checkpoints and traces cleanly."""
    client = TestClient(app)
    started = client.post("/interview/start", json={"problem": "url-shortener"})
    assert started.status_code == 200
    sid = started.json()["session_id"]

    turn = client.post(
        "/interview/turn",
        json={"session_id": sid, "user_message": "What is the expected write volume?"},
    )
    assert turn.status_code == 200
    assert len(trace_store.list_traces(session_id=sid)) >= 1

    deleted = client.delete(f"/interview/{sid}")
    assert deleted.status_code == 200
    body = deleted.json()
    assert body["status"] == "deleted"
    assert body["deleted_checkpoints"] >= 2
    assert body["deleted_traces"] >= 1

    # Subsequent reads and deletes report 404 and zero traces remain
    assert client.get(f"/interview/{sid}").status_code == 404
    assert trace_store.list_traces(session_id=sid) == []
    assert client.delete(f"/interview/{sid}").status_code == 404


def test_ec021_scorecard_stamps_app_version_and_stable_problem_hash() -> None:
    """EC-021: Final ScorecardResult includes app_version and deterministic problem_hash."""
    prob = ProblemLoader.load_problem("url-shortener")
    st = InterviewState(
        problem="url-shortener",
        stage="WRAP_UP",
        turnCount=12,
        messages=[
            ChatMessage(role="user", sender="candidate", content="100M URLs/month and 10:1 reads."),
            ChatMessage(
                role="user",
                sender="candidate",
                content="We trade ACID transactions for lower redirect latency with DynamoDB.",
            ),
        ],
        scorecardDraft=ScorecardDraft(
            evidence=[
                EvidenceItem(
                    rubric="requirements_gathering",
                    quote="100M URLs/month and 10:1 reads.",
                    turn=2,
                ),
                EvidenceItem(
                    rubric="trade_off_articulation",
                    quote="We trade ACID transactions for lower redirect latency with DynamoDB.",
                    turn=6,
                ),
            ]
        ),
    )
    spk, _, st_done = process_turn(st, "Please summarize my final scorecard.")
    assert spk == "hiring_manager"
    assert st_done.finalScorecard is not None
    assert st_done.finalScorecard.app_version == APP_VERSION
    assert st_done.finalScorecard.problem_hash == compute_problem_hash(prob)
    assert len(st_done.finalScorecard.problem_hash) == 12
