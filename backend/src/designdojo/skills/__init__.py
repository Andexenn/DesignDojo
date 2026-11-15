"""DesignDojo Layer-1 Agent Skills Catalog.

Provides deterministic, code-triggered micro-dialogue acts across the 5 agents:
- Moderator
- Requirements Analyst (Product Owner)
- Data Architect
- Scalability Skeptic
- Hiring Manager
"""

from __future__ import annotations

from designdojo.skills.registry import Skill, SkillRegistry, skill_registry

__all__ = ["Skill", "SkillRegistry", "skill_registry"]
