#!/usr/bin/env python3
"""Exports core architecture docs, agent prompts, and state schemas into a single

bundle for AI review (e.g. Claude 3.5 Sonnet / Opus).
"""

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

CORE_FILES = [
    ("Architecture & Product Specification", "docs/architecture/DesignDojo-Description.md"),
    ("6-Week Build Plan & Descope Ladder", "docs/archive/DesignDojo-Build-Plan.md"),
    ("Frozen 17-Case Behavioral Eval Suite", "evals/evals.yaml"),
    ("Interview State Machine Schema", "backend/app/models/state.py"),
    ("Moderator Supervisor & Router Node", "backend/app/graph/moderator.py"),
    ("Requirements Analyst Specialist Node", "backend/app/graph/analyst.py"),
    ("Turn Pipeline & State Coordination", "backend/app/graph/builder.py"),
    ("Multi-Provider LLM Client", "backend/app/llm/client.py"),
    ("Local Observability & Tracing Engine", "backend/app/observability/tracer.py"),
]


def generate_bundle() -> Path:
    out_file = REPO_ROOT / "docs" / "FOR_CLAUDE_REVIEW.md"
    lines = [
        "# DesignDojo 🥋 — Architecture, Code & Prompt Review Bundle\n",
        (
            "> This document is a consolidated bundle of DesignDojo's core architecture, "
            "agent graph logic, system prompts, and behavioral evaluation suites for "
            "comprehensive code and design review by an advanced AI model "
            "(e.g. Claude 3.5 Sonnet).\n"
        ),
        "---\n",
    ]

    for title, rel_path in CORE_FILES:
        full_path = REPO_ROOT / rel_path
        if not full_path.exists():
            continue
        lines.append(f"## 📄 {title} (`{rel_path}`)\n")
        ext = full_path.suffix.lstrip(".")
        lang = "python" if ext == "py" else ("yaml" if ext in ("yaml", "yml") else "markdown")
        content = full_path.read_text(encoding="utf-8")
        lines.append(f"```{lang}\n{content}\n```\n\n---\n")

    out_file.write_text("\n".join(lines), encoding="utf-8")
    print(f"✅ Generated review bundle at: {out_file} ({out_file.stat().st_size // 1024} KB)")
    return out_file


if __name__ == "__main__":
    generate_bundle()
