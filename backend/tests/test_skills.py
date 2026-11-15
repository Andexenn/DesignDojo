"""Unit tests for DesignDojo Layer-1 Agent Skills Catalog and Registry."""

from __future__ import annotations

import pytest

from designdojo.skills.registry import SkillRegistry, skill_registry


def test_registry_discovers_all_sixteen_skills():
    """Verifies that all 16 skills across all 5 specialist agents are loaded."""
    skills = skill_registry.list_skills()
    assert len(skills) == 16

    expected_counts = {
        "moderator": 5,
        "analyst": 4,
        "architect": 3,
        "skeptic": 2,
        "hiring_manager": 2,
    }

    for agent, count in expected_counts.items():
        agent_skills = skill_registry.list_skills(agent=agent)
        assert len(agent_skills) == count, f"Expected {count} skills for {agent}, found {len(agent_skills)}"


def test_each_skill_has_complete_five_field_schema():
    """Verifies every skill file implements Trigger, Moves, Sample Line, Guardrail, and Coverage."""
    for skill in skill_registry.list_skills():
        assert skill.name, "Skill name must not be empty"
        assert skill.agent, "Agent must not be empty"
        assert skill.trigger, f"Skill {skill.name} has empty trigger"
        assert len(skill.moves) >= 1, f"Skill {skill.name} has no moves defined"
        assert skill.sample_line, f"Skill {skill.name} has empty sample line"
        assert skill.guardrail, f"Skill {skill.name} has empty guardrail"
        assert skill.coverage, f"Skill {skill.name} has empty coverage"


def test_skill_directive_formatting():
    """Verifies that to_directive formats an actionable prompt injection card."""
    skill = skill_registry.get_skill("analyst", "answer_from_bank")
    assert skill is not None

    directive = skill.to_directive()
    assert "[ACTIVE SKILL DIRECTIVE: answer_from_bank]" in directive
    assert "- Trigger:" in directive
    assert "- Mandatory Moves:" in directive
    assert "- Guardrail:" in directive
    assert "- Exemplar Anchor:" in directive


def test_shared_conventions_loaded():
    """Verifies that _conventions.md contains C2 Floor-Return and Provenance rules."""
    conventions = skill_registry.get_conventions()
    assert "Convention 1: Floor-Return" in conventions
    assert "Convention 2: Provenance Tagging" in conventions
    assert "Universal Runtime Invariants" in conventions
