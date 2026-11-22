"""Skill Registry and Prompt Directive Formatter for DesignDojo Layer-1 Skills."""

from __future__ import annotations

import re
from pathlib import Path
from typing import NamedTuple

SKILLS_DIR = Path(__file__).resolve().parent


class Skill(NamedTuple):
    name: str
    agent: str
    trigger: str
    moves: list[str]
    sample_line: str
    guardrail: str
    coverage: str
    path: Path

    def to_directive(self) -> str:
        """Formats a compact, turn-specific directive for dynamic prompt injection."""
        moves_bullets = "\n".join(f"  * {m}" for m in self.moves) if self.moves else "  * (Default)"
        return (
            f"[ACTIVE SKILL DIRECTIVE: {self.name}]\n"
            f"- Trigger: {self.trigger}\n"
            f"- Mandatory Moves:\n{moves_bullets}\n"
            f"- Guardrail: {self.guardrail}\n"
            f"- Exemplar Anchor: {self.sample_line}\n"
        )


class SkillRegistry:
    """Discovers, parses, and formats Layer-1 skills across the 5 agent panels."""

    def __init__(self, root_dir: Path | None = None) -> None:
        self.root_dir = root_dir or SKILLS_DIR
        self._skills: dict[tuple[str, str], Skill] = {}
        self._conventions: str = ""
        self.reload()

    def reload(self) -> None:
        self._skills.clear()
        conv_file = self.root_dir / "_conventions.md"
        if conv_file.exists():
            self._conventions = conv_file.read_text(encoding="utf-8")

        for md_file in self.root_dir.rglob("*.md"):
            if md_file.name.startswith("_"):
                continue
            skill = self._parse_skill_file(md_file)
            if skill:
                self._skills[(skill.agent, skill.name)] = skill

    def _parse_skill_file(self, path: Path) -> Skill | None:
        text = path.read_text(encoding="utf-8")
        name = path.stem
        agent = path.parent.name

        # Extract sections using regex
        trigger_match = re.search(
            r"## 1\. Trigger\s*\n(.*?)(?=\n## 2\.|$)", text, re.DOTALL
        )
        moves_match = re.search(
            r"## 2\. Constrained Dialogue Moves\s*\n(.*?)(?=\n## 3\.|$)", text, re.DOTALL
        )
        sample_match = re.search(
            r"## 3\. Sample Line.*?\n(.*?)(?=\n## 4\.|$)", text, re.DOTALL
        )
        guardrail_match = re.search(
            r"## 4\. Contract Guardrail\s*\n(.*?)(?=\n## 5\.|$)", text, re.DOTALL
        )
        coverage_match = re.search(
            r"## 5\. Empirical Coverage.*?\n(.*?)(?=\n##|$)", text, re.DOTALL
        )

        def _clean(val: str) -> str:
            lines = [line.strip() for line in val.strip().splitlines() if line.strip() != "---"]
            return "\n".join(lines).strip()

        trigger = _clean(trigger_match.group(1)) if trigger_match else ""
        raw_moves = _clean(moves_match.group(1)) if moves_match else ""
        moves = [
            re.sub(r"^\d+\.\s*", "", line).strip()
            for line in raw_moves.splitlines()
            if (stripped := line.strip())
            and stripped != "---"
            and (stripped[0].isdigit() or stripped.startswith(("*", "-")))
        ]
        sample_line = _clean(sample_match.group(1)).replace(">", "").strip() if sample_match else ""
        guardrail = _clean(guardrail_match.group(1)) if guardrail_match else ""
        coverage = _clean(coverage_match.group(1)) if coverage_match else ""

        return Skill(
            name=name,
            agent=agent,
            trigger=trigger,
            moves=moves,
            sample_line=sample_line,
            guardrail=guardrail,
            coverage=coverage,
            path=path,
        )

    def get_skill(self, agent: str, skill_name: str) -> Skill | None:
        return self._skills.get((agent, skill_name))

    def list_skills(self, agent: str | None = None) -> list[Skill]:
        if agent:
            return [s for (ag, _), s in self._skills.items() if ag == agent]
        return list(self._skills.values())

    def get_conventions(self) -> str:
        return self._conventions


# Global singleton instance
skill_registry = SkillRegistry()
