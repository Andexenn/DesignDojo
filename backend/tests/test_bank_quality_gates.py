"""Tests for §11 Problem Bank Data Quality Gates, derived math, and VETC Toll kata."""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

from designdojo.graph.analyst import analyst_node
from designdojo.graph.workers import extractor_worker
from designdojo.loaders.problem_loader import ProblemLoader
from designdojo.loaders.session_sampler import (
    derive_scale_metrics,
    resolve_frozen_bank,
    session_sampler,
)
from designdojo.models.state import InterviewState
from designdojo.tools.analyst_tools import get_scale_facts

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from validate_bank_entry import validate_bank_entry  # noqa: E402


def test_registry_validator_passes_all_problems_and_catches_all_6_defects() -> None:
    """Permanent registry gate passes clean entries and rejects all 6 defect classes."""
    for pid in ProblemLoader.list_problems():
        raw_path = REPO_ROOT / "data" / "problems" / f"{pid}.json"
        pkg_path = (
            REPO_ROOT / "backend" / "src" / "designdojo" / "data" / "problems" / f"{pid}.json"
        )
        data = json.loads(raw_path.read_text(encoding="utf-8"))
        errs = validate_bank_entry(
            data, entry_name=f"{pid}.json", source_path=raw_path, packaged_path=pkg_path
        )
        assert errs == [], f"Unexpected errors for {pid}: {errs}"

    base = copy.deepcopy(ProblemLoader.load_problem("url-shortener"))

    # Defect 1 & 6: redundant top keys + conflicting static scale_facts
    d_legacy = copy.deepcopy(base)
    d_legacy["belt"] = "white"
    d_legacy["scale_facts"] = ["100M URLs/month"]
    errs_legacy = validate_bank_entry(d_legacy, entry_name="legacy.json")
    assert any("belt" in e for e in errs_legacy)
    assert any("scale_facts" in e for e in errs_legacy)

    # Defect 3: count-only collisions mismatch
    d_col = copy.deepcopy(base)
    d_col["structural_metadata"]["parameter_tuples"][2]["consistency_collisions"] = []
    errs_col = validate_bank_entry(d_col, entry_name="col.json")
    assert any("num_consistency_collisions=2" in e for e in errs_col)

    # Defect 4: LLM-as-judge qualitative prose inside rubric_anchors
    d_prose = copy.deepcopy(base)
    d_prose["rubric_anchors"]["trade_off_articulation"]["5"] = (
        "Candidate coherently articulates every trade-off."
    )
    errs_prose = validate_bank_entry(d_prose, entry_name="prose.json")
    assert any("subjective prose" in e for e in errs_prose)

    # Defect 5: retrospective eval checklist item inside live question_bank.hiring_manager
    d_hm = copy.deepcopy(base)
    d_hm["question_bank"]["hiring_manager"] = [
        "Did the candidate ask about scale before choosing storage?"
    ]
    errs_hm = validate_bank_entry(d_hm, entry_name="hm.json")
    assert any("retrospective eval checklist" in e for e in errs_hm)


def test_single_source_of_truth_resolution_and_derived_math() -> None:
    """White-belt session resolves strictly to 100K (zero 100M leakage) and computes math."""
    white = session_sampler.sample_session(problem_id="url-shortener", target_belt="white")
    resolved_bank = white.params["resolved_clarification_bank"]
    resolved_seed = white.params["resolved_seed_requirements"]

    scale_answers = [
        item["answer"] for item in resolved_bank if "scale" in (item.get("unlocks") or [])
    ]
    assert len(scale_answers) == 1
    assert "100K" in scale_answers[0]
    assert "100M" not in scale_answers[0]
    assert "100M" not in resolved_seed["scale"]

    # Derived green metrics: 100M/mo -> 38.58 w/s, 50GB/mo, 600GB/yr, 62^7 -> ~2934.7 yr
    green = session_sampler.sample_session(problem_id="url-shortener", target_belt="green")
    m = green.params["derived_scale_metrics"]
    assert 38.5 <= m["writes_per_sec_avg"] <= 38.7
    assert m["monthly_storage_gb"] == 50.0
    assert m["annual_storage_gb"] == 600.0
    assert m["key_space_total"] == 62**7
    assert 2930.0 <= m["key_space_runway_years"] <= 2940.0

    # Tool dynamically derives facts matching active tuple (white vs green differ!)
    white_facts = get_scale_facts("url-shortener", session_params=white.params)
    green_facts = get_scale_facts("url-shortener", session_params=green.params)
    assert any("0.04 writes/sec" in f for f in white_facts)
    assert any("38.58 writes/sec" in f for f in green_facts)


def test_vietnam_toll_network_kata_sampling_math_and_collisions() -> None:
    """Toll-bridge kata matches prompt scope: bridges, RFID default, fee API SLA & ledger."""
    toll_blue = session_sampler.sample_session(
        problem_id="vietnam-toll-network", target_belt="blue"
    )
    assert toll_blue.floor_belt == "yellow"
    assert toll_blue.ceiling_belt == "black"
    assert toll_blue.target_belt == "blue"

    m = toll_blue.params["derived_scale_metrics"]
    assert m["bridges"] == 30
    assert 115.7 <= m["writes_per_sec_avg"] <= 115.8
    assert m["daily_storage_gb"] == 2.0
    assert m["annual_storage_gb"] == 730.0
    assert len(toll_blue.params["consistency_collisions"]) == 2

    # In-session bank answers confirm RFID eTag default, frozen fee API SLA, and history retention
    prob = ProblemLoader.load_problem("vietnam-toll-network")
    assert "several toll bridges in vietnam" in prob["prompt"].lower()
    assert "transaction history" in prob["prompt"].lower()

    resolved_bank, resolved_seed = resolve_frozen_bank(prob, toll_blue.params)
    st = InterviewState(
        problem="vietnam-toll-network",
        stage="CLARIFYING",
        turnCount=2,
        session_params={
            **toll_blue.params,
            "resolved_clarification_bank": resolved_bank,
            "resolved_seed_requirements": resolved_seed,
        },
    )
    skill_id, data_id = extractor_worker.match_bank(
        "How are vehicles identified at a toll gate — RFID tags or OCR cameras?",
        prob,
        session_params=st.session_params,
    )
    assert skill_id == "answer_from_bank"
    assert "rfid" in data_id["answer"].lower()

    skill_hist, data_hist = extractor_worker.match_bank(
        "How long must transaction history be retained?",
        prob,
        session_params=st.session_params,
    )
    assert skill_hist == "answer_from_bank"
    assert "7-10 years" in data_hist["answer"]

    reply_sla, _ = analyst_node.process(
        state=st,
        user_message="What is the external third-party fee API SLA?",
        problem_data=prob,
        active_skill="answer_from_bank",
        bank_data={
            "field": "third_party_sla",
            "answer": resolved_seed["third_party_sla"],
            "provenance": "session:sla",
        },
    )
    assert "2,000ms" in reply_sla

    # Enumerated collision C-1 (gate never block vs sync fee API) & C-2 (retry vs double-charge)
    st_dd = st.model_copy(update={"stage": "DEEP_DIVE"})
    c1_skill, c1_data = extractor_worker.check_consistency_collision(
        "Each bridge gate runs a synchronous external third-party fee API call before passing.",
        st_dd,
        prob,
    )
    assert c1_skill == "probe_consistency"
    assert c1_data is not None and "toll gate" in c1_data["req_a"].lower()

    c2_skill, c2_data = extractor_worker.check_consistency_collision(
        "We automatically retry the external fee API on timeout to prevent missed billing.",
        st_dd,
        prob,
    )
    assert c2_skill == "probe_consistency"
    assert c2_data is not None and "double charge" in c2_data["req_b"].lower()


def test_derive_scale_metrics_direct() -> None:
    """Quick unit check on toll-bridge throughput math helper."""
    m = derive_scale_metrics(
        {"vehicles_per_day": 10_000_000, "bridges": 30, "record_bytes": 200, "peak_factor": 5.0}
    )
    assert m["writes_per_sec_avg"] == 115.74
    assert m["daily_storage_gb"] == 2.0
    assert m["annual_storage_gb"] == 730.0
    assert m["per_bridge_writes_per_sec_avg"] == 3.86
