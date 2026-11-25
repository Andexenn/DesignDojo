"""Unit tests for the centralized Markdown prompt hub (`designdojo.prompts`)."""

from __future__ import annotations

from pathlib import Path

import pytest
from designdojo import config as config_mod
from designdojo.graph.analyst import analyst_node
from designdojo.loaders.problem_loader import ProblemLoader
from designdojo.models.state import InterviewState
from designdojo.prompts import PromptRegistry, prompt_registry


def test_prompt_registry_loads_all_centralized_templates() -> None:
    """All core panel prompts and the shared contract load cleanly with valid metadata."""
    prompt_ids = {spec.id for spec in prompt_registry.list_prompts()}
    assert {"analyst", "architect", "skeptic", "moderator", "scorecard_narrative"} <= prompt_ids

    shared = prompt_registry.get_shared_contract()
    assert "C1" in shared
    assert "C2" in shared
    assert "C9" in shared

    analyst_spec = prompt_registry.get_prompt("analyst")
    assert analyst_spec.slot == "slot_1_live_renderer"
    assert analyst_spec.max_words == 80

    narrative_spec = prompt_registry.get_prompt("scorecard_narrative")
    assert narrative_spec.slot == "slot_2_post_session_report"


def test_prompt_registry_renders_analyst_and_scorecard_cleanly() -> None:
    """Rendering resolves `{{shared_contract}}` and all placeholders with zero leftovers."""
    prob = ProblemLoader.load_problem("url-shortener")
    state = InterviewState(problem="url-shortener", stage="CLARIFYING", turnCount=1)

    analyst_prompt = analyst_node._build_system_prompt(prob, state)
    assert "SHARED DOJO CONTRACT" in analyst_prompt
    assert "Requirements Analyst" in analyst_prompt
    assert "{{" not in analyst_prompt
    assert "}}" not in analyst_prompt

    # Prefix-cache ordering check: static brief appears before volatile current turn state
    assert analyst_prompt.index("### SESSION BRIEF (STATIC)") < analyst_prompt.index(
        "### CURRENT TURN STATE"
    )

    # Strict JIT check: raw bank figures are NOT eagerly dumped before the candidate asks
    assert "scale" in analyst_prompt.lower()
    assert "retention" in analyst_prompt.lower()
    assert "100M" not in analyst_prompt
    assert "### JUST-IN-TIME BANK DISCLOSURE" not in analyst_prompt

    # When matched in code, ONLY the requested bank fact is injected JIT with provenance
    jit_prompt = analyst_node._build_system_prompt(
        prob,
        state,
        bank_data={
            "field": "scale & read/write ratio",
            "answer": "~100M new URLs per month with a 10:1 read-to-write ratio.",
            "provenance": "bank_verbatim:clarification_bank:scale",
        },
    )
    assert "### JUST-IN-TIME BANK DISCLOSURE" in jit_prompt
    assert "100M" in jit_prompt
    assert "bank_verbatim:clarification_bank:scale" in jit_prompt

    scorecard_prompt = prompt_registry.render("scorecard_narrative")
    assert "ALREADY-COMPUTED code scores" in scorecard_prompt
    assert "{{" not in scorecard_prompt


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
