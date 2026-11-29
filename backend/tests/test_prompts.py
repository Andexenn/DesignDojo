"""Unit tests for the centralized Markdown prompt hub (`designdojo.prompts`)."""

from __future__ import annotations

from pathlib import Path

import pytest
from designdojo import config as config_mod
from designdojo.graph.analyst import analyst_node
from designdojo.graph.panel_renderer import panel_renderer
from designdojo.loaders.problem_loader import ProblemLoader
from designdojo.models.state import InterviewState, RequirementsState
from designdojo.prompts import PromptRegistry, prompt_registry


def test_prompt_registry_loads_all_centralized_templates() -> None:
    """All core panel prompts and the shared contract load cleanly with valid metadata."""
    prompt_ids = {spec.id for spec in prompt_registry.list_prompts()}
    assert {
        "analyst",
        "architect",
        "skeptic",
        "moderator",
        "scorecard_narrative",
        "extractor_extract",
        "extractor_bank_router",
        "turn_analyzer",
        "input_translator",
    } <= prompt_ids

    shared = prompt_registry.get_shared_contract()
    assert "C1" in shared
    assert "C2" in shared
    assert "C9" in shared

    analyst_spec = prompt_registry.get_prompt("analyst")
    assert analyst_spec.slot == "slot_1_live_renderer"
    assert analyst_spec.max_words == 80

    narrative_spec = prompt_registry.get_prompt("scorecard_narrative")
    assert narrative_spec.slot == "slot_2_post_session_report"


def test_prompt_registry_static_prefix_and_jit_turn_tail_across_all_agents() -> None:
    """All 4 live panel agents keep `system_prompt` byte-identical across turns for KV caching."""
    prob = ProblemLoader.load_problem("url-shortener")
    state_turn1 = InterviewState(problem="url-shortener", stage="CLARIFYING", turnCount=1)
    state_turn5 = InterviewState(
        problem="url-shortener",
        stage="DEEP_DIVE",
        turnCount=5,
        whiteboard="Client -> LB -> Redis -> DynamoDB",
        componentsMentioned=["Load Balancer", "Redis", "DynamoDB"],
        activeScenario="regional_outage",
        requirements=RequirementsState(
            functional=["URL shortening"],
            scaleEstimates=["100M URLs/month"],
        ),
    )

    # 1. Analyst static system_prompt stays byte-identical as turn state / skills / bank change
    analyst_sys_1 = analyst_node._build_system_prompt(prob, state_turn1)
    analyst_sys_5 = analyst_node._build_system_prompt(
        prob,
        state_turn5,
        active_skill_directive="[ACTIVE SKILL DIRECTIVE: answer_from_bank]",
        bank_data={"answer": "100M URLs/mo", "provenance": "bank_verbatim:scale"},
    )
    assert analyst_sys_1 == analyst_sys_5
    assert "SHARED DOJO CONTRACT" in analyst_sys_1
    assert "Requirements Analyst" in analyst_sys_1
    assert "{{" not in analyst_sys_1 and "}}" not in analyst_sys_1
    assert "### CURRENT TURN STATE" not in analyst_sys_1
    assert "### JUST-IN-TIME BANK DISCLOSURE" not in analyst_sys_1
    assert "100M" not in analyst_sys_1  # strict JIT: raw bank figures never dumped upfront

    # Volatile context + JIT bank disclosure live in the turn user message tail
    turn_msg = analyst_node._build_turn_user_message(
        user_message="What is our expected write volume?",
        state=state_turn5,
        active_skill_directive="[ACTIVE SKILL DIRECTIVE: answer_from_bank]",
        bank_data={
            "field": "scale & read/write ratio",
            "answer": "~100M new URLs per month with a 10:1 read-to-write ratio.",
            "provenance": "bank_verbatim:clarification_bank:scale",
        },
    )
    assert "### CURRENT TURN STATE" in turn_msg
    assert "### JUST-IN-TIME BANK DISCLOSURE" in turn_msg
    assert "100M" in turn_msg
    assert "bank_verbatim:clarification_bank:scale" in turn_msg
    assert "### CANDIDATE MESSAGE\nWhat is our expected write volume?" in turn_msg

    # 2. Architect, Skeptic, and Moderator keep byte-identical static system prompts across turns
    for spk in ("architect", "skeptic", "moderator"):
        sys_1 = panel_renderer.build_prompt(
            speaker=spk,
            state=state_turn1,
            problem_data=prob,
            intent_draft="First draft intent.",
        )
        sys_5 = panel_renderer.build_prompt(
            speaker=spk,
            state=state_turn5,
            problem_data=prob,
            intent_draft="Completely different turn 5 intent.",
            active_skill="probe_consistency",
        )
        assert sys_1 == sys_5
        assert "{{" not in sys_1 and "}}" not in sys_1
        assert "### CURRENT TURN STATE" not in sys_1
        assert "### CODE-DECIDED INTENT ANCHOR" not in sys_1

        tail = panel_renderer.build_turn_message(
            speaker=spk,
            state=state_turn5,
            user_message="Let's shard on short_code.",
            intent_draft="How does your shard key handle viral skew?",
            active_skill="probe_consistency" if spk == "architect" else None,
            extra_vars={"next_speaker": "architect", "routing_reason": "DB question"},
        )
        assert "### CODE-DECIDED INTENT ANCHOR" in tail
        assert "How does your shard key handle viral skew?" in tail
        assert "### CANDIDATE MESSAGE\nLet's shard on short_code." in tail

    # 3. Cross-agent prefix sharing: all 4 live agents open with the exact same contract + brief
    arch_sys = panel_renderer.build_prompt(
        speaker="architect", state=state_turn1, problem_data=prob
    )
    skep_sys = panel_renderer.build_prompt(
        speaker="skeptic", state=state_turn1, problem_data=prob
    )
    mod_sys = panel_renderer.build_prompt(
        speaker="moderator", state=state_turn1, problem_data=prob
    )
    shared_head = prompt_registry.get_shared_contract()
    for p in (analyst_sys_1, arch_sys, skep_sys, mod_sys):
        assert p.startswith(shared_head)

    # 4. Slot 2 & Slot 3 prompts stay static and render cleanly
    scorecard_prompt = prompt_registry.render("scorecard_narrative")
    assert "ALREADY-COMPUTED code scores" in scorecard_prompt
    assert "{{" not in scorecard_prompt

    ext_prompt = prompt_registry.render("extractor_extract")
    assert "scale_estimates" in ext_prompt
    assert "{{" not in ext_prompt

    router_prompt = prompt_registry.render(
        "extractor_bank_router", valid_topics_json='["scale", "identification"]'
    )
    assert '["scale", "identification"]' in router_prompt
    assert "{{" not in router_prompt

    analyzer_prompt = prompt_registry.render(
        "turn_analyzer",
        stage="CLARIFYING",
        awaiting_provisional_confirm="false",
        valid_topics_json='["scale", "retention"]',
        collisions_json="[]",
    )
    assert '"intent"' in analyzer_prompt
    assert '["scale", "retention"]' in analyzer_prompt
    assert "{{" not in analyzer_prompt


def test_prompt_registry_fails_fast_on_missing_vars_or_unknown_id() -> None:
    """Missing template variables or unknown prompt IDs raise immediately."""
    with pytest.raises(ValueError, match="missing required variable"):
        prompt_registry.render("analyst", problem_title="URL Shortener")

    with pytest.raises(KeyError, match="not found"):
        prompt_registry.get_prompt("nonexistent_prompt")


def test_prompt_registry_honors_custom_prompts_dir_setting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Setting `prompts_dir` lets teams swap prompt packs without editing Python code."""
    custom_dir = tmp_path / "custom_prompts"
    custom_dir.mkdir()
    (custom_dir / "shared_contract.md").write_text(
        "---\nid: shared_contract\n---\nCUSTOM CONTRACT LINE\n",
        encoding="utf-8",
    )
    (custom_dir / "custom_agent.md").write_text(
        "---\nid: custom_agent\nrequired_vars:\n  - topic\n---\n"
        "{{shared_contract}}\nFocus: {{topic}}\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(config_mod.settings, "prompts_dir", str(custom_dir))
    reg = PromptRegistry()
    rendered = reg.render("custom_agent", topic="sharding")
    assert "CUSTOM CONTRACT LINE" in rendered
    assert "Focus: sharding" in rendered

    monkeypatch.setattr(config_mod.settings, "prompts_dir", str(tmp_path / "missing_prompts"))
    with pytest.raises(FileNotFoundError, match="Configured prompts_dir not found"):
        PromptRegistry()
