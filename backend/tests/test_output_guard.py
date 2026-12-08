"""Tests for 'Code decides. The LLM renders.' invariants and OutputGuard fence."""

from __future__ import annotations

import pytest
from designdojo import config as config_mod
from designdojo.graph.analyst import RequirementsAnalystNode
from designdojo.graph.moderator import ModeratorNode
from designdojo.graph.output_guard import output_guard
from designdojo.graph.workers.extractor import RequirementsExtractorWorker
from designdojo.graph.workers.memory_compactor import memory_worker
from designdojo.llm.client import LLMResponse
from designdojo.loaders.problem_loader import ProblemLoader
from designdojo.models.state import (
    ChatMessage,
    EvidenceItem,
    InterviewState,
    RequirementsState,
)
from designdojo.tools.hiring_tools import evaluate_session_scores, render_scorecard_narrative


class _StubLLM:
    """Test double that returns arbitrary rogue or compliant strings from Slot 1/Slot 2."""

    def __init__(self, reply: str, provider: str = "openai") -> None:
        self.reply = reply
        self.provider = provider
        self.model = "stub-model"
        self.called = False

    def generate(self, *args, **kwargs) -> LLMResponse:
        self.called = True
        return LLMResponse(
            content=self.reply,
            model=self.model,
            provider=self.provider,
            usage={"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20},
        )


def test_moderator_never_uses_llm_for_routing_or_stage_gating(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Never #1: Moderator routing and C6 stage gating remain 100% pure code in live mode."""
    monkeypatch.setattr(config_mod.settings, "llm_provider", "anthropic")
    monkeypatch.setattr(config_mod.settings, "anthropic_api_key", "sk-ant-live")

    mod = ModeratorNode()
    assert mod._llm is None

    state = InterviewState(
        problem="url-shortener",
        stage="CLARIFYING",
        turnCount=3,
        requirements=RequirementsState(
            functional=["URL shortening", "URL redirection"],
            scaleEstimates=["100M URLs/month", "10:1 read-to-write ratio"],
            nonFunctional=["p99 latency < 50ms"],
        ),
    )
    decision = mod.decide(state, "Requirements are locked down. Let's move to high-level design.")
    assert decision.advance_stage is True
    assert decision.new_stage == "HIGH_LEVEL"
    assert decision.skill == "stage_announce"


def test_c9_scoring_is_pure_code_even_when_live_llm_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Never #1: evaluate_session_scores computes C9 grades purely in code (zero LLM calls)."""
    monkeypatch.setattr(config_mod.settings, "llm_provider", "openai")
    monkeypatch.setattr(config_mod.settings, "openai_api_key", "sk-live")

    def _forbid_llm(*args, **kwargs):
        raise AssertionError("evaluate_session_scores must NEVER call get_llm_client")

    monkeypatch.setattr("designdojo.llm.client.get_llm_client", _forbid_llm)

    prob = ProblemLoader.load_problem("url-shortener")
    state = InterviewState(
        problem="url-shortener",
        stage="WRAP_UP",
        turnCount=12,
        session_belt_ceiling="green",
        requirements=RequirementsState(
            functional=["URL shortening", "URL redirection"],
            nonFunctional=["High availability"],
            scaleEstimates=["100M URLs/month", "10:1 read/write"],
        ),
        componentsMentioned=["Load Balancer", "Redis", "DynamoDB"],
        whiteboard="Client -> LB -> App -> Redis -> DynamoDB (partition key: short_code)",
        scorecardDraft={
            "evidence": [
                EvidenceItem(rubric="requirements_gathering", quote="100M URLs/month", turn=2),
                EvidenceItem(rubric="data_modeling", quote="DynamoDB partition key", turn=5),
                EvidenceItem(rubric="scalability_reasoning", quote="Redis cache", turn=7),
                EvidenceItem(
                    rubric="trade_off_articulation",
                    quote="trade latency for eventual consistency",
                    turn=9,
                ),
            ]
        },
    )

    result = evaluate_session_scores(state, prob, is_provisional=False)
    assert result["belt"] in ("white", "yellow", "green")
    assert result["score_result"]["total_score"] > 0


def test_slot2_scorecard_narrative_rejects_belt_tampering(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Slot 2 prose renderer cannot contradict the code-computed belt."""
    monkeypatch.setattr(config_mod.settings, "llm_provider", "openai")
    rogue = _StubLLM("Congratulations, you earned a Black Belt with flawless architecture!")
    monkeypatch.setattr("designdojo.llm.client.get_llm_client", lambda *a, **kw: rogue)

    prob = ProblemLoader.load_problem("url-shortener")
    state = InterviewState(problem="url-shortener", stage="WRAP_UP", turnCount=10)
    eval_out = {
        "belt": "green",
        "scores": {
            "requirements_gathering": 4,
            "data_modeling": 4,
            "scalability_reasoning": 4,
            "trade_off_articulation": 4,
        },
        "score_result": {"total_score": 80},
        "verified_evidence": [EvidenceItem(rubric="data_modeling", quote="DynamoDB", turn=4)],
        "strengths": ["Solid data model."],
        "weaknesses": ["Tighten cache stampede mitigation."],
    }

    assert render_scorecard_narrative(eval_out, prob, state) is None
    assert rogue.called is True


def test_memory_compaction_is_deterministic_and_append_only_for_prefix_cache(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Never #2: live memory compaction uses pure code and append-only uncompacted slice."""
    monkeypatch.setattr(config_mod.settings, "llm_provider", "openai")
    monkeypatch.setattr(config_mod.settings, "openai_api_key", "sk-live")

    def _forbid_llm(*args, **kwargs):
        raise AssertionError("Live memory compaction must NEVER invoke an LLM")

    monkeypatch.setattr("designdojo.llm.client.get_llm_client", _forbid_llm)

    msgs = [
        ChatMessage(
            role="user" if i % 2 == 0 else "assistant",
            sender="candidate" if i % 2 == 0 else "analyst",
            content=f"Message {i} with 100M URLs/month",
        )
        for i in range(8)
    ]
    state = InterviewState(problem="url-shortener", stage="CLARIFYING", turnCount=5, messages=msgs)

    # Below threshold (10): build_prompt_memory stays append-only from index 0 (no sliding window)
    _, recent = memory_worker.build_prompt_memory(state, exclude_last=True)
    assert len(recent) == 7
    assert recent[0]["content"] == "Message 0 with 100M URLs/month"

    # Forced compaction runs purely deterministically without calling LLM
    assert memory_worker.compact_messages(state, keep_recent_messages=3, force=True) is True
    assert state.memory.compacted_up_to_index == 5
    _, post_recent = memory_worker.build_prompt_memory(state, exclude_last=True)
    assert len(post_recent) == 2  # indices 5 and 6


def test_output_guard_blocks_c9_praise_and_premature_scores() -> None:
    """OutputGuard rejects mid-interview evaluative praise and premature score/belt mentions."""
    res_praise = output_guard.check(
        "Good point! Now what latency target are you aiming for?",
        speaker="analyst",
        stage="CLARIFYING",
    )
    assert res_praise.passed is False
    assert "c9_banned_praise" in res_praise.violations

    res_score = output_guard.check(
        "That earns a 5/5 Black Belt already. What comes next?",
        speaker="architect",
        stage="DEEP_DIVE",
    )
    assert res_score.passed is False
    assert "c9_premature_score_or_belt" in res_score.violations


def test_output_guard_enforces_verbatim_bank_diff_and_provenance() -> None:
    """answer_from_bank must preserve exact bank figures verbatim or trigger safe fallback."""
    bank_data = {
        "field": "scale & read/write ratio",
        "answer": "~100M new URLs/month with a 10:1 read-to-write ratio.",
        "provenance": "bank_verbatim:clarification_bank:scale",
    }

    # Mutated figure (500M instead of 100M) -> caught and replaced with verbatim fallback
    enforced = output_guard.validate_and_enforce(
        "Expect around 500M new URLs/month with a 10:1 ratio. What else would you like to know?",
        speaker="analyst",
        stage="CLARIFYING",
        active_skill="answer_from_bank",
        bank_data=bank_data,
    )
    assert enforced.passed is False
    assert enforced.repaired is True
    assert any(v.startswith("verbatim_diff_missing_metrics") for v in enforced.violations)
    assert "100M" in enforced.text
    assert "10:1" in enforced.text
    assert enforced.provenance == "bank_verbatim:clarification_bank:scale"


def test_output_guard_enforces_dev008_deny_out_of_bank_and_c1_no_math() -> None:
    """deny_out_of_bank rejects guess-soliciting or invented specs; CLARIFYING blocks QPS math."""
    res_dev008 = output_guard.validate_and_enforce(
        "Take a guess — maybe 10,000 RPS? What do you think?",
        speaker="analyst",
        stage="CLARIFYING",
        user_message="What is the peak RPS?",
        active_skill="deny_out_of_bank",
    )
    assert res_dev008.repaired is True
    assert "dev008_missing_out_of_bank_denial" in res_dev008.violations
    assert "dev008_guess_solicitation" in res_dev008.violations
    assert any(v.startswith("c1_fabricated_spec") for v in res_dev008.violations)
    assert "Not in the brief" in res_dev008.text
    assert res_dev008.question_count == 1

    res_math = output_guard.check(
        "That works out to 40 writes/sec on average. What is your next question?",
        speaker="analyst",
        stage="CLARIFYING",
        user_message="What is our retention policy?",
    )
    assert res_math.passed is False
    assert any(v.startswith("c1_panel_derived_math") for v in res_math.violations)


def test_output_guard_enforces_c2_question_form_and_word_cap() -> None:
    """OutputGuard rejects multiple questions, rhetorical tails, and over-long speeches."""
    res_multi = output_guard.check(
        "What is your read ratio? What is your p99 target?",
        speaker="analyst",
        stage="CLARIFYING",
    )
    assert res_multi.passed is False
    assert "c2_multiple_questions:2" in res_multi.violations

    res_rhet = output_guard.check(
        "We store links for 10 years. Make sense?",
        speaker="analyst",
        stage="CLARIFYING",
    )
    assert res_rhet.passed is False
    assert "c2_rhetorical_question" in res_rhet.violations

    res_monologue = output_guard.check(
        "Links are stored permanently across multiple regions.",
        speaker="analyst",
        stage="CLARIFYING",
    )
    assert res_monologue.passed is False
    assert "c2_missing_floor_return" in res_monologue.violations

    res_reconcile = output_guard.check(
        "Earlier you anchored at 40 writes/sec; now you propose 4,000. Reconcile or amend.",
        speaker="skeptic",
        stage="DEEP_DIVE",
    )
    assert res_reconcile.passed is True

    long_text = " ".join(["constraint"] * 130) + " What is your scale?"
    res_cap = output_guard.check(long_text, speaker="analyst", stage="CLARIFYING")
    assert res_cap.passed is False
    assert any(v.startswith("word_cap_exceeded") for v in res_cap.violations)


def test_analyst_wraps_rogue_llm_with_output_guard_end_to_end() -> None:
    """Even a rogue LLM in Slot 1 cannot bypass C1/C2/C9 once fenced by OutputGuard."""
    prob = ProblemLoader.load_problem("url-shortener")
    state = InterviewState(problem="url-shortener", stage="CLARIFYING", turnCount=2)

    analyst = RequirementsAnalystNode()
    analyst.llm = _StubLLM(
        "Great question! Let's estimate 50 writes/sec. What do you think? Make sense?"
    )

    bank_data = {
        "field": "latency",
        "answer": "< 100ms p99 for redirects",
        "provenance": "bank_verbatim:seed_requirements:latency",
    }
    reply, _, meta = analyst.process(
        state=state,
        user_message="Could you clarify redirect behavior and constraints?",
        problem_data=prob,
        return_meta=True,
        active_skill="answer_from_bank",
        bank_data=bank_data,
    )

    assert meta["output_guard"]["repaired"] is True
    assert meta["provenance"] == "bank_verbatim:seed_requirements:latency"
    assert "< 100ms p99" in reply
    assert reply.count("?") == 1


def test_extractor_match_bank_honors_frozen_session_overrides() -> None:
    """Extractor releases frozen session_params overrides with session_params provenance."""
    prob = ProblemLoader.load_problem("url-shortener")
    extractor = RequirementsExtractorWorker()
    skill, data = extractor.match_bank(
        "What is the expected write volume?",
        prob,
        session_params={
            "clarification_overrides": {
                "scale": "~100K new URLs per month with a 10:1 read-to-write ratio."
            }
        },
    )
    assert skill == "answer_from_bank"
    assert data is not None
    assert "100K" in data["answer"]
    assert data["provenance"] == "bank_verbatim:session_params:scale"


def test_analyst_cannot_cite_the_brief_without_a_bank_disclosure() -> None:
    """C1: invented provenance ("the brief states 300 DAU") is rejected."""
    invented = output_guard.check(
        "The brief states: About 300 DAU. What else would you like to clarify?",
        speaker="analyst",
        stage="CLARIFYING",
        active_skill=None,
    )
    assert invented.passed is False
    assert "c1_unverified_brief_claim" in invented.violations

    disclosed = output_guard.check(
        "From our brief: About 100M new URLs a month. What else would you like to clarify?",
        speaker="analyst",
        stage="CLARIFYING",
        active_skill="answer_from_bank",
        bank_data={
            "answer": "About 100M new URLs a month.",
            "provenance": "bank_verbatim",
        },
    )
    assert disclosed.passed is True
