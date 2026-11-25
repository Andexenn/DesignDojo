"""Centralized Markdown prompt loader, validator, and renderer.

All LLM prompts live as plain `.md` files with lightweight YAML frontmatter in
`backend/src/designdojo/prompts/` (overridable via `Settings.prompts_dir`).

Design principles:
- Human-readable Markdown: edit prompts without touching Python code.
- DRY shared contract: `{{shared_contract}}` injects `shared_contract.md` once.
- Fail-fast rendering: missing placeholders raise `ValueError` immediately.
- Prefix-cache-friendly ordering: static contract & problem brief always come
  before volatile per-turn state.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field

from designdojo.config import settings

PROMPTS_DIR = Path(__file__).resolve().parent

FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n(.*)$", re.DOTALL)
PLACEHOLDER_RE = re.compile(r"\{\{\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\}\}")


def get_prompts_dir() -> Path:
    """Returns the active prompts directory (`settings.prompts_dir` if set, else bundled)."""
    if settings.prompts_dir:
        configured = Path(settings.prompts_dir)
        if configured.exists() and configured.is_dir():
            return configured
        raise FileNotFoundError(f"Configured prompts_dir not found: {configured}")
    return PROMPTS_DIR


class PromptSpec(BaseModel):
    """Parsed prompt template and metadata loaded from a Markdown file."""

    id: str
    slot: str = "slot_1_live_renderer"
    role: str = ""
    description: str = ""
    max_words: int = 120
    required_vars: list[str] = Field(default_factory=list)
    body: str
    path: Path


class PromptRegistry:
    """Discovers, validates, and renders centralized `.md` prompt templates."""

    def __init__(self, root_dir: Path | None = None) -> None:
        self._explicit_root = root_dir
        self._prompts: dict[str, PromptSpec] = {}
        self._shared_contract: str = ""
        self._loaded_from: Path | None = None
        self.reload()

    def _active_dir(self) -> Path:
        return self._explicit_root if self._explicit_root is not None else get_prompts_dir()

    def _ensure_current(self) -> None:
        target = self._active_dir()
        if self._loaded_from != target:
            self.reload()

    def reload(self) -> None:
        """Loads or reloads all prompt `.md` templates from the active directory."""
        root = self._active_dir()
        self._prompts.clear()
        self._shared_contract = ""
        self._loaded_from = root

        shared_path = root / "shared_contract.md"
        if shared_path.exists():
            _, body = self._split_frontmatter(shared_path.read_text(encoding="utf-8"))
            self._shared_contract = body.strip()

        for md_file in sorted(root.glob("*.md")):
            if md_file.name.lower() in ("readme.md", "shared_contract.md"):
                continue
            spec = self._parse_file(md_file)
            self._prompts[spec.id] = spec

    @staticmethod
    def _split_frontmatter(raw: str) -> tuple[dict[str, Any], str]:
        normalized = raw.replace("\r\n", "\n")
        match = FRONTMATTER_RE.match(normalized)
        if not match:
            return {}, normalized.strip()
        meta_raw, body = match.group(1), match.group(2)
        meta = yaml.safe_load(meta_raw) or {}
        if not isinstance(meta, dict):
            meta = {}
        return meta, body.strip()

    def _parse_file(self, path: Path) -> PromptSpec:
        meta, body = self._split_frontmatter(path.read_text(encoding="utf-8"))
        prompt_id = str(meta.get("id") or path.stem)
        detected_vars = [
            v for v in dict.fromkeys(PLACEHOLDER_RE.findall(body)) if v != "shared_contract"
        ]
        req_vars = [str(v) for v in meta.get("required_vars", detected_vars)]
        return PromptSpec(
            id=prompt_id,
            slot=str(meta.get("slot", "slot_1_live_renderer")),
            role=str(meta.get("role", prompt_id)),
            description=str(meta.get("description", "")),
            max_words=int(meta.get("max_words", 120)),
            required_vars=req_vars,
            body=body,
            path=path,
        )

    def get_prompt(self, prompt_id: str) -> PromptSpec:
        """Returns a loaded `PromptSpec` by ID or raises `KeyError`."""
        self._ensure_current()
        if prompt_id not in self._prompts:
            available = sorted(self._prompts.keys())
            raise KeyError(f"Prompt '{prompt_id}' not found. Available: {available}")
        return self._prompts[prompt_id]

    def list_prompts(self) -> list[PromptSpec]:
        """Returns all registered prompt specs sorted by ID."""
        self._ensure_current()
        return [self._prompts[k] for k in sorted(self._prompts.keys())]

    def get_shared_contract(self) -> str:
        """Returns the shared Budo/C1/C2/C9 contract block."""
        self._ensure_current()
        return self._shared_contract

    def render(self, prompt_id: str, **variables: Any) -> str:
        """Renders a prompt template with `{{var}}` substitution and fail-fast validation."""
        spec = self.get_prompt(prompt_id)

        missing = [v for v in spec.required_vars if v not in variables]
        if missing:
            raise ValueError(f"Prompt '{prompt_id}' missing required variable(s): {missing}")

        context: dict[str, str] = {
            "shared_contract": self._shared_contract,
            **{k: str(v) for k, v in variables.items()},
        }

        def _replace(match: re.Match[str]) -> str:
            key = match.group(1)
            if key not in context:
                raise ValueError(f"Prompt '{prompt_id}' has unresolved placeholder '{{{{{key}}}}}'")
            return context[key]

        return PLACEHOLDER_RE.sub(_replace, spec.body).strip()


# Global singleton instance
prompt_registry = PromptRegistry()
