"""Centralized prompt registry for DesignDojo."""

from __future__ import annotations

from designdojo.prompts.registry import (
    PROMPTS_DIR,
    PromptRegistry,
    PromptSpec,
    get_prompts_dir,
    prompt_registry,
)

__all__ = [
    "PROMPTS_DIR",
    "PromptRegistry",
    "PromptSpec",
    "get_prompts_dir",
    "prompt_registry",
]
