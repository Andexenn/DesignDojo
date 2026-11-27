"""Tests for the centralized `designdojo.constants` package."""

from __future__ import annotations

import designdojo.constants as constants
from designdojo.config import PROVIDER_DEFAULTS
from designdojo.graph.moderator import TECHNICAL_COMPONENTS
from designdojo.graph.output_guard import BANNED_PRAISE_PATTERNS
from designdojo.graph.workers.extractor import RequirementsExtractorWorker
from designdojo.graph.workers.memory_compactor import NON_REFETCHABLE_TOOLS, REFETCHABLE_TOOLS
from designdojo.loaders.session_sampler import BELT_SCORE_THRESHOLDS, DEFAULT_DIFFICULTY_WEIGHTS
from designdojo.tools.hiring_tools import BELT_ORDER, BELT_RANK, RUBRIC_WEIGHTS


def test_constants_package_exports_and_reexports_stay_aligned() -> None:
    """Centralized constants match all module-level backwards-compatible re-exports."""
    assert len(constants.__all__) > 0
    assert constants.PROVIDER_DEFAULTS is PROVIDER_DEFAULTS
    assert constants.BELT_ORDER is BELT_ORDER
    assert constants.BELT_RANK is BELT_RANK
    assert constants.RUBRIC_WEIGHTS is RUBRIC_WEIGHTS
    assert constants.BELT_SCORE_THRESHOLDS is BELT_SCORE_THRESHOLDS
    assert constants.DEFAULT_DIFFICULTY_WEIGHTS is DEFAULT_DIFFICULTY_WEIGHTS
    assert constants.TECHNICAL_COMPONENTS is TECHNICAL_COMPONENTS
    assert constants.REFETCHABLE_TOOLS is REFETCHABLE_TOOLS
    assert constants.NON_REFETCHABLE_TOOLS is NON_REFETCHABLE_TOOLS
    assert constants.BANNED_PRAISE_PATTERNS is BANNED_PRAISE_PATTERNS
    assert RequirementsExtractorWorker.SCALE_PATTERNS is constants.SCALE_PATTERNS
    assert RequirementsExtractorWorker.FUNC_PATTERNS is constants.FUNC_PATTERNS


def test_make_speaking_turns_initializes_all_agents() -> None:
    """Speaking turn factory covers every canonical agent ID cleanly."""
    turns = constants.make_speaking_turns("analyst")
    assert set(turns.keys()) == set(constants.AGENT_IDS)
    assert turns["analyst"] == 1
    assert sum(turns.values()) == 1

    zero_turns = constants.make_speaking_turns(None)
    assert all(v == 0 for v in zero_turns.values())
