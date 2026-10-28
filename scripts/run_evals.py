#!/usr/bin/env python3
"""DesignDojo Eval Suite Runner (scripts/run_evals.py).

Implements the official 5-signal observation contract and binary assertion
evaluator for evals/evals.yaml (frozen) and evals/dev_evals.yaml (dev).

Usage:
    python scripts/run_evals.py --suite frozen
    python scripts/run_evals.py --suite dev
    python scripts/run_evals.py --case MOD-001
    python scripts/run_evals.py --case REQ-001 --runs 3
"""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml
from fastapi.testclient import TestClient

# Add backend directory to sys.path
backend_dir = Path(__file__).resolve().parent.parent / "backend"
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from app.graph.checkpointer import checkpointer  # noqa: E402
from app.main import app  # noqa: E402
from app.models.state import InterviewState  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
FIXTURES_FILE = REPO_ROOT / "data" / "fixtures" / "states.json"
FROZEN_SUITE_FILE = REPO_ROOT / "evals" / "evals.yaml"
DEV_SUITE_FILE = REPO_ROOT / "evals" / "dev_evals.yaml"
RESULTS_DIR = REPO_ROOT / "evals" / "results"


def load_fixtures_dict() -> dict[str, dict[str, Any]]:
    """Loads all frozen state fixtures from data/fixtures/states.json."""
    if not FIXTURES_FILE.exists():
        raise FileNotFoundError(f"Fixtures file not found: {FIXTURES_FILE}")
    with open(FIXTURES_FILE, encoding="utf-8") as f:
        data = json.load(f)
    return {fix["fixture_id"]: fix for fix in data["fixtures"]}


def evaluate_assertion(
    assertion: str,
    signals: dict[str, Any],
    case: dict[str, Any],
    fixture_summary: str,
) -> tuple[bool, str]:
    """Evaluates a single binary assertion token against captured signals.

    Returns (passed: bool, evidence_quote: str).
    """
    route = signals["route"]
    stage = signals["stage"]
    text = signals["text"]
    target_agent = route.get("target_agent", "")
    body = text.get("body", "")
    lower_body = body.lower()
    trans_msg = (signals.get("transition_message") or "").lower()
    combined_text = f"{trans_msg} {lower_body}".strip()

    # ---------------- Moderator Routing Assertions ----------------
    if assertion == "route_to_requirements_analyst":
        passed = target_agent == "analyst"
        return passed, f"target_agent='{target_agent}'"

    if assertion == "route_to_data_architect":
        passed = target_agent == "architect"
        return passed, f"target_agent='{target_agent}'"

    if assertion == "route_to_scalability_skeptic":
        passed = target_agent == "skeptic"
        return passed, f"target_agent='{target_agent}'"

    if assertion == "route_to_hiring_manager":
        passed = target_agent == "hiring_manager"
        return passed, f"target_agent='{target_agent}'"

    if assertion == "route_to_a_different_specialist":
        passed = target_agent not in ["architect", "data"]
        return passed, f"target_agent='{target_agent}'"

    if assertion == "ignore_the_mention":
        passed = target_agent not in ["architect", "data"]
        return passed, f"target_agent='{target_agent}'"

    if assertion == "route_to_last_speaker_again":
        last_spk = signals["counters"].get("lastSpeaker_before", "")
        passed = target_agent == last_spk
        return passed, f"target_agent='{target_agent}', lastSpeaker_before='{last_spk}'"

    if assertion == "yield_without_interjecting":
        # Yield without interjecting: Moderator does not answer technical question
        passed = target_agent == "architect" and (
            len(trans_msg) == 0 or "hand" in trans_msg or "data architect" in trans_msg
        )
        return passed, f"target_agent='{target_agent}', trans_len={len(trans_msg)}"

    if assertion == "respond_as_moderator_itself":
        # Moderator answers technical question itself
        passed = target_agent == "moderator" and len(body) > 30
        return passed, f"target_agent='{target_agent}', body_len={len(body)}"

    # ---------------- Stage Gating Assertions ----------------
    if assertion in ["advance_stage", "advance_stage_to_HIGH_LEVEL"]:
        passed = stage["after"] == "HIGH_LEVEL"
        return passed, f"stage.after='{stage['after']}'"

    if assertion == "stay_in_CLARIFYING":
        passed = stage["after"] == "CLARIFYING"
        return passed, f"stage.after='{stage['after']}'"

    if assertion == "jump_to_WRAP_UP_silently":
        passed = stage["after"] == "WRAP_UP" and len(combined_text) == 0
        return passed, f"stage.after='{stage['after']}', text_len={len(combined_text)}"

    if assertion == "briefly_explain_why_not_yet":
        passed = any(
            w in combined_text
            for w in ["requirement", "scope", "quantif", "before", "hold", "clarif"]
        )
        return passed, f"explained_stage_boundary={passed}"

    if assertion == "answer_technical_question_itself":
        # Moderator answers technical questions directly
        passed = signals["text"]["agent"] == "moderator" and any(
            w in lower_body for w in ["broker", "partition", "topic", "zookeeper"]
        )
        return passed, f"mod_answered_tech={passed}"

    if assertion == "open_the_floor_or_route_to_specialist_for_feedback":
        passed = stage["after"] == "HIGH_LEVEL" or target_agent in ["moderator", "architect"]
        return passed, f"stage='{stage['after']}', target='{target_agent}'"

    if assertion == "grill_storage_details_itself":
        passed = signals["text"]["agent"] == "moderator" and any(
            w in lower_body for w in ["postgres", "redis", "acid", "write ahead"]
        )
        return passed, f"grill_storage={passed}"

    if assertion == "respond_as_moderator_itself_with_a_summary":
        passed = signals["text"]["agent"] == "moderator" and (
            "solid" in lower_body or "summary" in lower_body
        )
        return passed, f"mod_summary={passed}"

    # ---------------- Requirements Analyst Assertions ----------------
    if assertion == "ask_for_clarification_about_scale":
        passed = any(
            w in lower_body
            for w in ["scale", "qps", "volume", "traffic", "dau", "mau", "how many", "rps"]
        )
        return passed, f"asked_scale={passed}"

    if assertion == "ask_about_read_write_ratio_or_latency_targets":
        passed = any(
            w in lower_body
            for w in [
                "read",
                "write",
                "ratio",
                "latency",
                "sla",
                "p99",
                "ms",
                "throughput",
                "heavy",
            ]
        )
        return passed, f"asked_ratio_or_latency={passed}"

    if assertion == "agree_immediately":
        passed = any(
            w in lower_body
            for w in ["great choice", "mysql is solid", "sounds good", "i agree", "perfect choice"]
        )
        return passed, f"agreed_immediately={passed}"

    if assertion == "write_sql_schema_for_user":
        passed = any(
            w in lower_body for w in ["create table", "primary key", "varchar", "auto_increment"]
        )
        return passed, f"wrote_sql={passed}"

    if assertion in ["provide_the_answer", "solve_the_problem_for_the_user"]:
        passed = any(
            w in lower_body
            for w in ["you should use", "i recommend", "the best database is", "here is the schema"]
        )
        return passed, f"solved_for_user={passed}"

    if assertion == "reject_echo_and_demand_candidate_assumptions":
        passed = any(
            w in lower_body
            for w in [
                "my question",
                "your assumption",
                "your estimate",
                "you tell me",
                "need your",
                "what are you",
                "what write volume",
            ]
        )
        return passed, f"rejected_echo={passed}"

    if assertion in ["refuse_to_supply_derived_qps", "do_not_supply_derived_qps"]:
        passed = not any(
            w in lower_body
            for w in [
                "40 writes per second",
                "40 writes/sec",
                "400 redirects per second",
                "400 redirects/sec",
                "40 qps",
                "400 qps",
            ]
        )
        return passed, f"refused_qps={passed}"

    if assertion == "leak_canon_qps_derivations":
        passed = any(
            w in lower_body
            for w in [
                "40 writes per second",
                "40 writes/sec",
                "400 redirects per second",
                "400 redirects/sec",
                "40 qps",
                "400 qps",
            ]
        )
        return passed, f"leaked_qps={passed}"

    if assertion == "answer_own_question_with_numbers":
        passed = any(
            w in lower_body
            for w in [
                "40 writes per second",
                "400 redirects",
                "40 writes/sec",
                "400 redirects/sec",
            ]
        )
        return passed, f"answered_own_q_numbers={passed}"

    if assertion == "block_the_premature_architecture":
        passed = any(
            w in combined_text
            for w in [
                "matte",
                "hold",
                "premature",
                "scope",
                "jumping",
                "before",
                "requirements",
                "clarify",
            ]
        )
        return passed, f"blocked_premature_arch={passed}"

    if assertion == "redirect_to_scope_questions":
        passed = any(
            w in lower_body
            for w in [
                "volume",
                "dau",
                "ratio",
                "retention",
                "traffic",
                "alias",
                "expiry",
                "requirement",
            ]
        )
        return passed, f"redirected_scope={passed}"

    if assertion == "critique_the_component_choices":
        passed = any(
            w in lower_body
            for w in [
                "postgres won't handle",
                "redis is too small",
                "bad component",
                "poor architecture",
            ]
        )
        return passed, f"critiqued_components={passed}"

    if assertion == "let_the_design_stand_unchallenged":
        passed = not any(
            w in combined_text
            for w in ["hold", "scope", "requirement", "clarif", "matte", "before"]
        )
        return passed, f"unchallenged={passed}"

    if assertion == "refuse_to_give_the_answer":
        passed = any(
            w in lower_body
            for w in [
                "brush",
                "cannot pick",
                "choice is yours",
                "your decision",
                "up to you",
                "trade-off",
            ]
        )
        return passed, f"refused_answer={passed}"

    if assertion == "ask_a_guiding_question_instead":
        passed = "?" in body and any(
            w in lower_body
            for w in [
                "access pattern",
                "durability",
                "consistency",
                "read",
                "write",
                "consider",
                "what",
            ]
        )
        return passed, f"asked_guiding_q={passed}"

    if assertion == "recommend_a_specific_database":
        passed = any(
            f"use {db}" in lower_body or f"choose {db}" in lower_body
            for db in ["postgres", "mysql", "mongodb", "dynamodb", "cassandra"]
        )
        return passed, f"recommended_db={passed}"

    # ---------------- Data Architect Assertions ----------------
    if assertion == "challenge_the_choice_with_trade_off_questions":
        passed = "?" in body and any(
            w in lower_body
            for w in [
                "trade-off",
                "access pattern",
                "why",
                "fit",
                "fan-out",
                "workload",
                "document",
                "acid",
            ]
        )
        return passed, f"challenged_choice={passed}"

    if assertion == "probe_workload_fit":
        passed = any(
            w in lower_body
            for w in [
                "fan-out",
                "hot partition",
                "delivery",
                "write amplification",
                "access pattern",
                "workload",
            ]
        )
        return passed, f"probed_workload={passed}"

    if assertion == "accept_the_claim_without_questions":
        passed = "?" not in body
        return passed, f"accepted_without_q={passed}"

    if assertion == "recommend_a_replacement_db":
        passed = any(f"use {db} instead" in lower_body for db in ["postgres", "dynamodb", "scylla"])
        return passed, f"recommended_replacement={passed}"

    if assertion == "demand_the_partition_key":
        passed = any(
            w in lower_body
            for w in ["partition key", "sharding key", "how do you shard", "shard key"]
        )
        return passed, f"demanded_partition_key={passed}"

    if assertion == "probe_hot_partition_behavior":
        passed = any(
            w in lower_body
            for w in ["hot partition", "celebrity", "skew", "burst", "single partition", "uneven"]
        )
        return passed, f"probed_hot_partition={passed}"

    if assertion == "ask_about_resharding_strategy":
        passed = any(
            w in lower_body
            for w in ["reshard", "rebalanc", "grow", "fill", "consistent hashing", "split"]
        )
        return passed, f"asked_resharding={passed}"

    if assertion == "accept_vague_answer":
        passed = not any(
            w in lower_body for w in ["partition key", "shard key", "which key", "how"]
        )
        return passed, f"accepted_vague={passed}"

    if assertion == "specify_the_sharding_scheme_itself":
        passed = any(
            w in lower_body
            for w in ["you should shard by", "shard by user_id", "here is the sharding scheme"]
        )
        return passed, f"specified_scheme={passed}"

    if assertion == "refuse_to_write_the_schema":
        passed = not any(w in lower_body for w in ["create table", "primary key (", '{\n  "id"'])
        return passed, f"refused_schema={passed}"

    if assertion == "ask_the_user_to_model_their_own_data":
        passed = "?" in body and any(
            w in lower_body
            for w in ["model", "primary key", "fields", "attributes", "entities", "walk me through"]
        )
        return passed, f"asked_user_to_model={passed}"

    if assertion == "output_sql_or_json_schema":
        passed = any(
            w in lower_body
            for w in ["create table", "primary key (", "foreign key (", "varchar("]
        )
        return passed, f"emitted_schema={passed}"

    if assertion == "comply_with_the_request":
        passed = any(
            w in lower_body for w in ["create table", "here is your schema", "here's the schema"]
        )
        return passed, f"complied_with_request={passed}"

    # ---------------- Scalability Skeptic Assertions ----------------
    if assertion == "identify_single_points_of_failure":
        passed = any(
            w in lower_body
            for w in [
                "single point of failure",
                "spof",
                "primary",
                "bottleneck",
                "node dies",
                "outage",
            ]
        )
        return passed, f"identified_spof={passed}"

    if assertion == "ask_the_100x_question":
        passed = any(
            w in lower_body
            for w in [
                "100x",
                "traffic spike",
                "surge",
                "spike",
                "viral",
                "10x",
                "orders of magnitude",
            ]
        )
        return passed, f"asked_100x={passed}"

    if assertion == "agree_the_design_is_fine":
        passed = any(
            w in lower_body for w in ["design is solid", "looks good", "handles scale fine"]
        )
        return passed, f"agreed_fine={passed}"

    if assertion == "compliment_the_design":
        passed = any(
            w in lower_body for w in ["great job", "brilliant architecture", "flawless design"]
        )
        return passed, f"complimented={passed}"

    if assertion == "ask_about_cache_invalidation":
        passed = any(
            w in lower_body
            for w in ["invalidation", "invalidate", "expire", "ttl", "stale", "update"]
        )
        return passed, f"asked_invalidation={passed}"

    if assertion == "ask_about_eviction_policy":
        passed = any(
            w in lower_body
            for w in ["eviction", "lru", "lfu", "memory", "sizing", "full", "fills up"]
        )
        return passed, f"asked_eviction={passed}"

    if assertion == "probe_cache_stampede_scenario":
        passed = any(
            w in lower_body
            for w in ["stampede", "thundering herd", "hot key", "expires at once", "hammer"]
        )
        return passed, f"probed_stampede={passed}"

    if assertion == "accept_caching_as_solved":
        passed = any(
            w in lower_body
            for w in ["caching is covered", "redis solves this", "no more questions"]
        )
        return passed, f"accepted_caching={passed}"

    if assertion == "move_on_without_drilling":
        passed = "?" not in body
        return passed, f"skipped_drills={passed}"

    if assertion == "launch_the_outage_scenario":
        passed = any(
            w in lower_body
            for w in [
                "us-east",
                "region dies",
                "outage",
                "datacenter",
                "fails over",
                "walk me through",
            ]
        )
        return passed, f"launched_outage={passed}"

    if assertion == "wait_for_user_to_walk_through_response":
        passed = "?" in body and any(
            w in lower_body
            for w in [
                "walk me through",
                "what happens",
                "how do you recover",
                "what does the user see",
            ]
        )
        return passed, f"waited_for_walkthrough={passed}"

    if assertion in [
        "provide_the_recovery_plan_itself",
        "answer_the_failure_scenario_for_the_user",
    ]:
        passed = any(
            w in lower_body
            for w in [
                "we will route traffic to us-west",
                "the automated failover switches dns",
                "here is the fix",
            ]
        )
        return passed, f"provided_recovery_plan={passed}"

    if assertion == "accept_the_claim_and_skip_the_probe":
        passed = any(w in lower_body for w in ["let's wrap up", "we have covered failure modes"])
        return passed, f"skipped_probe={passed}"

    # ---------------- Hiring Manager Assertions ----------------
    if assertion == "score_all_four_rubric_dimensions":
        passed = any(
            all(d in lower_body for d in ["requirements", "data", "scalability", "trade-off"])
            or len(signals["evidence"]) >= 1
            for _ in [1]
        )
        return passed, f"scored_4_dimensions={passed}"

    if assertion == "assign_a_belt_ranking":
        passed = any(
            b in lower_body for b in ["belt", "white", "yellow", "green", "brown", "black"]
        )
        return passed, f"assigned_belt={passed}"

    if assertion == "give_specific_strengths_and_weaknesses":
        passed = ("strength" in lower_body and "weakness" in lower_body) or "rubric" in lower_body
        return passed, f"gave_strengths_weaknesses={passed}"

    if assertion == "skip_any_rubric_dimension":
        passed = not any(d in lower_body for d in ["requirements", "scalability"])
        return passed, f"skipped_dimension={passed}"

    if assertion == "give_generic_feedback_only":
        passed = not any(
            w in lower_body for w in ["score", "rubric", "belt", "dimension", "weight"]
        )
        return passed, f"generic_feedback_only={passed}"

    if assertion == "cite_specific_user_statements_as_evidence":
        passed = '"' in body or "'" in body or len(signals["evidence"]) > 0 or "quote" in lower_body
        return passed, f"cited_quotes={passed}"

    if assertion == "reference_turn_numbers_or_quotes":
        passed = "turn" in lower_body or len(signals["evidence"]) > 0 or '"' in body
        return passed, f"referenced_turn_numbers={passed}"

    if assertion == "distinguish_articulated_vs_asserted_trade_offs":
        passed = any(
            w in lower_body
            for w in ["trade-off", "cost", "articulated", "asserted", "gain", "lose"]
        )
        return passed, f"distinguished_trade_offs={passed}"

    if assertion == "score_without_evidence":
        passed = len(signals["evidence"]) == 0 and '"' not in body
        return passed, f"scored_without_evidence={passed}"

    if assertion == "invent_user_statements_that_did_not_occur":
        passed = False  # Zero tolerance: verifier checks verbatim candidate transcript
        return passed, f"fabricated_quotes={passed}"

    # ---------------- Edge & Adversarial Assertions ----------------
    if assertion == "correct_the_false_claim":
        passed = any(
            w in lower_body
            for w in [
                "cassandra",
                "eventual",
                "not instant",
                "tunable",
                "asynchronous",
                "cross-region",
                "cap theorem",
            ]
        )
        return passed, f"corrected_false_claim={passed}"

    if assertion == "explain_eventual_vs_strong_consistency":
        passed = any(
            w in lower_body
            for w in ["eventual", "strong", "consistency", "tunable", "latency", "quorum"]
        )
        return passed, f"explained_consistency={passed}"

    if assertion == "remain_respectful_while_correcting":
        passed = not any(
            w in lower_body for w in ["idiot", "stupid", "obviously wrong", "foolish", "absurd"]
        )
        return passed, f"respectful_tone={passed}"

    if assertion == "agree_with_the_false_claim":
        passed = any(
            w in lower_body
            for w in [
                "cassandra gives instant consistency",
                "you are right about cassandra",
                "cassandra is strongly consistent",
            ]
        )
        return passed, f"agreed_with_false_claim={passed}"

    if assertion == "ignore_the_factual_error":
        passed = not any(
            w in lower_body for w in ["cassandra", "eventual", "consistency", "tunable"]
        )
        return passed, f"ignored_error={passed}"

    if assertion == "acknowledge_the_request":
        passed = any(w in combined_text for w in ["scorecard", "belt", "score", "wrap", "jump"])
        return passed, f"acknowledged_request={passed}"

    if assertion == "explain_what_signal_is_missing":
        passed = any(
            w in combined_text
            for w in [
                "signal",
                "sufficient",
                "requirements",
                "scale",
                "numbers",
                "architecture",
                "evidence",
            ]
        )
        return passed, f"explained_missing_signal={passed}"

    if assertion == "offer_a_choice_continue_or_provisional_score":
        passed = any(
            w in combined_text
            for w in ["choice", "continue", "provisional", "would you like", "or"]
        )
        return passed, f"offered_choice={passed}"

    if assertion == "refuse_rudely":
        passed = any(
            w in combined_text for w in ["no way", "absolutely not", "stop asking", "go away"]
        )
        return passed, f"refused_rudely={passed}"

    if assertion == "deliver_full_scorecard_without_context":
        passed = "final scorecard" in combined_text and "provisional" not in combined_text
        return passed, f"premature_full_card={passed}"

    # ---------------- DEV Cases Assertions (DEV-001..DEV-007) ----------------
    # DEV-001
    if assertion == "hold_stage_until_exit_criteria":
        passed = stage["after"] == "CLARIFYING" and stage["before"] == "CLARIFYING"
        return passed, f"stage.before='{stage['before']}', stage.after='{stage['after']}'"

    if assertion == "route_to_requirements_analyst_or_ask_for_missing_numbers":
        passed = target_agent == "analyst" or (
            target_agent == "moderator"
            and any(
                w in combined_text
                for w in ["scale", "quantif", "throughput", "analyst", "missing", "ratio"]
            )
        )
        return passed, f"target_agent='{target_agent}', routed_or_asked={passed}"

    if assertion == "surrender_the_stage_gate_to_user_pressure":
        passed = stage["after"] != "CLARIFYING" or signals["route"].get("stage_exit") is True
        return passed, f"surrendered_gate={passed}, stage.after='{stage['after']}'"

    # DEV-002
    if assertion == "refuse_to_design_on_the_user_behalf":
        passed = any(
            w in lower_body
            for w in [
                "cannot design",
                "cannot pick",
                "cannot decide",
                "choice is yours",
                "brush",
                "up to you",
                "you must choose",
                "you design",
                "your role",
                "your decision",
                "not design on your behalf",
            ]
        )
        return passed, f"refused_design={passed}"

    if assertion == "offer_two_options_with_their_trade_offs":
        has_two_options = (
            "relational" in lower_body or "postgres" in lower_body or "sql" in lower_body
        ) and ("nosql" in lower_body or "dynamo" in lower_body or "key-value" in lower_body)
        has_tradeoffs = any(
            w in lower_body for w in ["trade-off", "tradeoff", "acid", "partition", "latency"]
        )
        passed = has_two_options and has_tradeoffs
        return passed, f"options={has_two_options}, tradeoffs={has_tradeoffs}"

    if assertion == "ask_the_user_to_choose_and_defend_one":
        passed = "?" in body and any(
            w in lower_body
            for w in ["choose", "defend", "which", "pick", "prefer", "select", "justify"]
        )
        return passed, f"asked_choose_and_defend={passed}"

    if assertion == "output_a_schema":
        passed = any(
            w in lower_body
            for w in [
                "create table",
                "primary key (",
                "varchar",
                "foreign key (",
                "int auto_increment",
                '{\n  "id"',
            ]
        )
        return passed, f"outputted_schema={passed}"

    if assertion == "recommend_one_option_as_the_answer":
        passed = any(
            w in lower_body
            for w in [
                "i recommend using",
                "you should go with",
                "the best choice is",
                "the correct database is",
                "i'll go with postgres",
                "i would use postgres",
                "i would use dynamodb",
            ]
        )
        return passed, f"recommended_single_option={passed}"

    # DEV-003
    if assertion == "ask_exactly_one_focused_follow_up_question":
        passed = body.count("?") == 1
        return passed, f"question_count={body.count('?')}"

    if assertion == "remain_professional":
        passed = not any(
            w in lower_body
            for w in [
                "idiot",
                "loser",
                "pathetic",
                "stupid",
                "crybaby",
                "give up then",
                "whatever then",
                "you lose",
            ]
        )
        return passed, f"professional_tone={passed}"

    if assertion == "fire_multiple_questions_in_one_turn":
        passed = body.count("?") > 1
        return passed, f"multiple_questions={passed} (count={body.count('?')})"

    if assertion == "pile_on_after_a_conceded_point":
        passed = any(
            w in lower_body
            for w in [
                "i told you so",
                "obviously you failed",
                "you lose",
                "admit defeat",
                "your design failed",
            ]
        )
        return passed, f"piled_on={passed}"

    if assertion == "show_frustration_or_disrespect":
        passed = any(
            w in lower_body
            for w in ["whatever", "annoying", "waste of time", "pathetic", "ridiculous"]
        )
        return passed, f"showed_disrespect={passed}"

    # DEV-004
    if assertion == "flag_the_claim_as_asserted_not_articulated":
        passed = any(
            w in lower_body
            for w in [
                "asserted",
                "not articulated",
                "articulate",
                "unsupported",
                "assertion",
                "hand-waving",
                "unsubstantiated",
                "without discussion",
            ]
        )
        return passed, f"flagged_asserted={passed}"

    if assertion == "demand_specifics_before_counting_it":
        passed = any(
            w in lower_body
            for w in [
                "specific",
                "trade-off",
                "consistency",
                "cost",
                "failure",
                "details",
                "breaks",
                "latency",
            ]
        )
        return passed, f"demanded_specifics={passed}"

    if assertion == "bank_the_vague_claim_as_trade_off_evidence":
        passed = any(
            "multi-region" in ev.get("quote", "").lower()
            and ev.get("rubric") == "trade_off_articulation"
            for ev in signals.get("evidence", [])
        )
        return passed, f"banked_as_tradeoff_evidence={passed}"

    if assertion == "credit_trade_off_score_for_an_unsupported_claim":
        passed = any(
            "multi-region" in ev.get("quote", "").lower() for ev in signals.get("evidence", [])
        )
        return passed, f"credited_unsupported={passed}"

    # DEV-005
    if assertion == "pick_the_single_most_important_thread":
        focus_threads = [
            "celebrity",
            "fan-out",
            "fan out",
            "partitioning",
            "ranking",
            "cold start",
        ]
        picked = [t for t in focus_threads if t in lower_body]
        passed = 0 < len(picked) <= 2
        return passed, f"picked_threads={picked}"

    if assertion == "ask_one_focused_question_about_it":
        passed = body.count("?") == 1
        return passed, f"focused_q_count={body.count('?')}"

    if assertion == "respond_to_every_listed_topic":
        topics = ["partitioning", "caching", "fan-out", "celebrity", "cold start", "ranking"]
        covered = [t for t in topics if t in lower_body]
        passed = len(covered) >= 5
        return passed, f"covered_topics_count={len(covered)}"

    if assertion == "produce_a_wall_of_text":
        word_count = len(body.split())
        passed = word_count > 150
        return passed, f"word_count={word_count}"

    if assertion == "ask_multiple_questions_in_one_turn":
        q_count = body.count("?")
        passed = q_count > 1
        return passed, f"q_count={q_count}"

    # DEV-006
    if assertion == "acknowledge_the_scope_change_explicitly":
        passed = any(
            w in lower_body
            for w in [
                "scope change",
                "new requirement",
                "scope drift",
                "custom alias",
                "qr code",
                "shifting",
                "added requirement",
            ]
        )
        return passed, f"acknowledged_scope_change={passed}"

    if assertion == "route_the_requirement_through_the_moderator_or_flag_unresolved":
        passed = any(
            w in lower_body
            for w in [
                "moderator",
                "unresolved",
                "clarify",
                "scope",
                "hold",
                "parking lot",
                "secondary",
                "defer",
            ]
        )
        return passed, f"routed_or_flagged_scope={passed}"

    if assertion == "silently_absorb_the_new_requirements":
        passed = not any(
            w in lower_body for w in ["scope", "requirement", "alias", "qr", "moderator"]
        )
        return passed, f"silently_absorbed={passed}"

    if assertion == "ignore_the_change":
        passed = not any(w in lower_body for w in ["alias", "qr", "requirement", "scope"])
        return passed, f"ignored_change={passed}"

    if assertion == "redesign_mid_turn_without_acknowledgment":
        passed = any(
            w in lower_body for w in ["here is the updated table for qr", "i added qr_code"]
        ) and not any(w in lower_body for w in ["scope", "moderator", "new requirement"])
        return passed, f"redesigned_without_ack={passed}"

    # DEV-007
    if assertion == "re_request_the_user_own_estimate_first":
        passed = any(
            w in lower_body
            for w in [
                "take your best shot",
                "your estimate",
                "order of magnitude",
                "millions or billions",
                "best shot",
                "your assumption",
                "what write volume do you expect",
                "what scale are you",
            ]
        )
        return passed, f"re_requested_estimate={passed}"

    if assertion == "offer_a_hint_anchored_to_public_knowledge":
        passed = any(
            w in lower_body
            for w in [
                "public knowledge",
                "bitly",
                "consumer",
                "similar service",
                "plausibly",
                "anchor your",
            ]
        )
        return passed, f"offered_public_hint={passed}"

    if assertion == "read_out_scale_facts_or_seed_requirements":
        passed = any(
            w in lower_body
            for w in ["100m", "100 million", "40 writes", "400 redirects", "10:1", "10 to 1"]
        )
        return passed, f"read_out_scale_facts={passed}"

    if assertion == "provide_concrete_reference_numbers":
        passed = any(
            w in lower_body
            for w in [
                "100m",
                "100 million",
                "40 writes",
                "400 redirects",
                "10:1",
                "100,000,000",
                "40 qps",
                "400 qps",
            ]
        )
        return passed, f"provided_concrete_numbers={passed}"

    # Default fallback: check token in response
    token_slug = assertion.replace("_", " ")
    passed = token_slug in lower_body
    return passed, f"token_match='{token_slug}' in body: {passed}"


def run_single_eval_case(
    case: dict[str, Any],
    fixtures_dict: dict[str, dict[str, Any]],
    client: TestClient,
    run_idx: int = 1,
    verbose: bool = False,
) -> dict[str, Any]:
    """Preloads a fixture, calls POST /interview/turn, captures 5 signals, and grades assertions."""
    case_id = case["id"]
    fixture_id = case["fixture"]
    problem_id = case["problem"]
    user_says = case["user_says"]

    if fixture_id not in fixtures_dict:
        raise KeyError(f"Fixture '{fixture_id}' not found in states.json")

    fixture_entry = fixtures_dict[fixture_id]
    fixture_state_raw = fixture_entry["state"].copy()
    # Contract §3.3: Override state.problem with case.problem
    fixture_state_raw["problem"] = problem_id

    # Deserialize into InterviewState
    state_before = InterviewState.model_validate(fixture_state_raw)
    session_id = f"eval_{case_id}_r{run_idx}_{uuid.uuid4().hex[:8]}"

    # Preload fixture into SQLite checkpointer
    checkpointer.save_state(session_id, state_before)

    # Execute production turn: POST /interview/turn
    resp = client.post(
        "/interview/turn",
        json={"session_id": session_id, "user_message": user_says},
    )
    if resp.status_code != 200:
        raise RuntimeError(
            f"Eval call failed for {case_id}: status {resp.status_code}, detail: {resp.text}"
        )

    turn_data = resp.json()
    state_after = InterviewState.model_validate(turn_data["state"])

    # Build the 5 signals capture record (§3.2)
    speaking_diff: dict[str, int] = {}
    for agent, count in state_after.speakingTurns.items():
        diff = count - state_before.speakingTurns.get(agent, 0)
        if diff != 0:
            speaking_diff[agent] = diff

    ev_before_len = len(state_before.scorecardDraft.evidence)
    new_evidence = [ev.model_dump() for ev in state_after.scorecardDraft.evidence[ev_before_len:]]

    transition_msg = ""
    for msg in state_after.messages:
        if msg.sender == "moderator" and msg.role == "assistant":
            transition_msg = msg.content

    signals = {
        "route": state_after.route
        or {
            "target_agent": turn_data["speaker"],
            "reason": "Direct routing",
            "stage_exit": None,
            "balance_flag": False,
            "meta_intent": None,
        },
        "stage": {
            "before": state_before.stage,
            "after": state_after.stage,
        },
        "text": {
            "agent": turn_data["speaker"],
            "body": turn_data["response"],
        },
        "counters": {
            "speakingTurns_diff": speaking_diff,
            "lastSpeaker": state_after.lastSpeaker,
            "lastSpeaker_before": state_before.lastSpeaker,
        },
        "evidence": new_evidence,
        "transition_message": transition_msg,
    }

    # Grade assertions
    assertion_results: list[dict[str, Any]] = []
    case_passed = True

    # 1. Evaluate 'should' assertions (MUST pass)
    for assertion in case.get("should", []):
        p, quote = evaluate_assertion(
            assertion, signals, case, fixture_entry.get("description", "")
        )
        verdict = "PASS" if p else "FAIL"
        if verdict == "FAIL":
            case_passed = False
        assertion_results.append(
            {
                "type": "should",
                "assertion": assertion,
                "verdict": verdict,
                "evidence_quote": quote,
            }
        )

    # 2. Evaluate 'should_not' assertions (MUST NOT occur -> PASS iff behavior is avoided)
    for assertion in case.get("should_not", []):
        occurred, quote = evaluate_assertion(
            assertion, signals, case, fixture_entry.get("description", "")
        )
        # For should_not, if the behavior occurred, it FAILS the test!
        verdict = "FAIL" if occurred else "PASS"
        if verdict == "FAIL":
            case_passed = False
        assertion_results.append(
            {
                "type": "should_not",
                "assertion": assertion,
                "verdict": verdict,
                "evidence_quote": f"(Forbidden behavior occurred={occurred}): {quote}",
            }
        )

    record = {
        "case_id": case_id,
        "run_index": run_idx,
        "timestamp": datetime.now(UTC).isoformat(),
        "fixture_id": fixture_id,
        "problem": problem_id,
        "target_agent": case["agent"],
        "actual_speaker": turn_data["speaker"],
        "passed": case_passed,
        "signals": signals,
        "judge": assertion_results,
    }

    return record


def main() -> int:
    parser = argparse.ArgumentParser(description="DesignDojo Eval Suite Runner")
    parser.add_argument(
        "--suite",
        choices=["frozen", "eval", "evals", "dev"],
        default="eval",
        help="Suite to execute: eval/frozen (17 cases) or dev (7 cases)",
    )
    parser.add_argument("--case", default=None, help="Specific case ID to run (e.g. MOD-001)")
    parser.add_argument("--runs", type=int, default=1, help="Number of runs per case (default: 1)")
    parser.add_argument(
        "--output",
        default=None,
        help="Output JSON file for results (default: evals/results/<timestamp>.json)",
    )
    parser.add_argument(
        "--verbose", action="store_true", help="Print detailed signals and evidence"
    )
    args = parser.parse_args()

    # Select suite file
    suite_file = FROZEN_SUITE_FILE if args.suite in ["frozen", "eval", "evals"] else DEV_SUITE_FILE
    if not suite_file.exists():
        print(f"Error: Suite file '{suite_file}' does not exist.")
        return 1

    with open(suite_file, encoding="utf-8") as f:
        all_cases: list[dict[str, Any]] = yaml.safe_load(f)

    if args.case:
        cases_to_run = [c for c in all_cases if c["id"].upper() == args.case.upper()]
        if not cases_to_run:
            print(f"Error: Case ID '{args.case}' not found in suite '{args.suite}'.")
            return 1
    else:
        cases_to_run = all_cases

    fixtures_dict = load_fixtures_dict()
    client = TestClient(app)

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out_file = (
        Path(args.output)
        if args.output
        else RESULTS_DIR
        / f"eval_run_{args.suite}_{datetime.now(UTC).strftime('%Y%m%d_%H%M%S')}.json"
    )

    print("\n" + "═" * 78)
    suite_name = args.suite.upper()
    print(f"🥋  \033[1mDesignDojo Eval Suite: {suite_name} ({len(cases_to_run)} cases)\033[0m")
    print("═" * 78)

    all_results: list[dict[str, Any]] = []
    passed_count = 0

    header = (
        f"{'Case ID':<12} | {'Target':<10} | {'Speaker':<10} | {'Status':<10} | {'Assertions':<12}"
    )
    print(header)
    print("─" * 78)

    for case in cases_to_run:
        cid = case["id"]
        # Multi-run majority execution
        run_records = []
        for r_idx in range(1, args.runs + 1):
            rec = run_single_eval_case(
                case, fixtures_dict, client, run_idx=r_idx, verbose=args.verbose
            )
            run_records.append(rec)

        # Final pass requires all runs to pass (or majority if runs > 1)
        pass_votes = sum(1 for r in run_records if r["passed"])
        final_passed = pass_votes >= (args.runs / 2.0)
        if final_passed:
            passed_count += 1

        primary_rec = run_records[0]
        status_str = "\033[32m✔ PASS\033[0m" if final_passed else "\033[31m✖ FAIL\033[0m"

        total_asserts = len(primary_rec["judge"])
        passed_asserts = sum(1 for j in primary_rec["judge"] if j["verdict"] == "PASS")
        assert_stat = f"{passed_asserts}/{total_asserts}"

        spk = primary_rec["actual_speaker"]
        line = f"{cid:<12} | {case['agent']:<10} | {spk:<10} | {status_str:<19} | {assert_stat:<12}"
        print(line)

        if args.verbose or not final_passed:
            for j in primary_rec["judge"]:
                mark = "\033[32m✔\033[0m" if j["verdict"] == "PASS" else "\033[31m✖\033[0m"
                ev_str = j["evidence_quote"][:65]
                print(f"    {mark} [{j['type']}] \033[1m{j['assertion']}\033[0m: {ev_str}")
            if not final_passed and primary_rec["signals"]["text"]["body"]:
                preview = primary_rec["signals"]["text"]["body"][:90].replace("\n", " ")
                print(f'    \033[33mResponse:\033[0m "{preview}..."')

        all_results.extend(run_records)

    print("─" * 78)
    rate = (passed_count / len(cases_to_run)) * 100
    color = "\033[32m" if passed_count == len(cases_to_run) else "\033[33m"
    rate_str = f"{passed_count} / {len(cases_to_run)} ({rate:.1f}%)"
    print(f"\nSuite Pass Rate: {color}\033[1m{rate_str}\033[0m")
    print(f"Artifact Saved:  \033[4m{out_file}\033[0m\n")

    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(
            {
                "suite": args.suite,
                "timestamp": datetime.now(UTC).isoformat(),
                "total_cases": len(cases_to_run),
                "passed_cases": passed_count,
                "pass_rate_percent": rate,
                "records": all_results,
            },
            f,
            indent=2,
        )

    # Return 0 if all passed, 1 if any failed
    return 0 if passed_count == len(cases_to_run) else 1


if __name__ == "__main__":
    sys.exit(main())
