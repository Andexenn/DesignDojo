#!/usr/bin/env python3
"""Guard judge-facing documentation against link rot and stale claims.

Checks:
1. Every relative Markdown link in README.md, backend/README.md, docs/README.md
   and docs/architecture/AGENT_CONTRACTS.md resolves to a real path.
2. The eval case counts documented in both READMEs match the YAML suites, and
   the CI step names use the same numbers.
3. Every document under docs/ is linked from docs/README.md.
4. Level-2 section numbers in AGENT_CONTRACTS.md are contiguous.

The checker only uses the standard library plus PyYAML (already a project
dependency) so it can run in the lightweight validate-data CI job.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent

LINK_CHECKED_DOCS = [
    REPO_ROOT / "README.md",
    REPO_ROOT / "backend" / "README.md",
    REPO_ROOT / "docs" / "README.md",
    REPO_ROOT / "docs" / "architecture" / "AGENT_CONTRACTS.md",
]

EVAL_SUITES = {
    "frozen": REPO_ROOT / "evals" / "evals.yaml",
    "dev": REPO_ROOT / "evals" / "dev_evals.yaml",
    "held_out": REPO_ROOT / "evals" / "held_out_evals.yaml",
    "mq": REPO_ROOT / "evals" / "mq_evals.yaml",
}

CI_STEP_LABELS = {
    "frozen": "Run Frozen Eval Suite",
    "dev": "Run Dev Eval Suite",
    "held_out": "Run Held-Out Blind Suite",
}

CI_WORKFLOW = REPO_ROOT / ".github" / "workflows" / "ci.yml"
DOCS_INDEX = REPO_ROOT / "docs" / "README.md"
CONTRACTS_DOC = REPO_ROOT / "docs" / "architecture" / "AGENT_CONTRACTS.md"

MARKDOWN_LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
EXTERNAL_PREFIXES = ("http://", "https://", "mailto:", "data:", "#")
SECTION_RE = re.compile(r"^## (\d+)\.\s")

# One statement, used verbatim in README.md and backend/README.md. Building it
# from the parsed YAML counts means the prose cannot drift from the suites.
JUDGE_CLAIM_TEMPLATE = (
    "`{frozen}` frozen, `{dev}` dev, `{held_out}` regression held-out, "
    "`{mq}` model-qualification cases — **100% Python checkers, zero LLM-as-a-judge**"
)


def relative_links(doc: Path) -> list[tuple[int, str]]:
    """Return (line number, target) for every Markdown link in *doc*."""
    text = doc.read_text(encoding="utf-8")
    links: list[tuple[int, str]] = []
    for line_number, line in enumerate(text.splitlines(), 1):
        for match in MARKDOWN_LINK_RE.finditer(line):
            target = match.group(1).strip().split()[0].strip("<>")
            links.append((line_number, target))
    return links


def resolve_link(doc: Path, target: str) -> Path | None:
    """Resolve a local link target, or return None for external/anchor links."""
    if not target or target.startswith(EXTERNAL_PREFIXES):
        return None
    path_part = target.split("#", 1)[0]
    if not path_part:
        return None
    return (doc.parent / path_part).resolve()


def check_links() -> list[str]:
    errors: list[str] = []
    for doc in LINK_CHECKED_DOCS:
        rel_doc = doc.relative_to(REPO_ROOT)
        for line_number, target in relative_links(doc):
            resolved = resolve_link(doc, target)
            if resolved is not None and not resolved.exists():
                errors.append(
                    f"{rel_doc}:{line_number}: broken link '{target}' "
                    f"(resolved to {resolved})"
                )
    return errors


def load_suite_counts() -> tuple[dict[str, int], list[str]]:
    counts: dict[str, int] = {}
    errors: list[str] = []
    for name, path in EVAL_SUITES.items():
        try:
            cases = yaml.safe_load(path.read_text(encoding="utf-8"))
        except (OSError, yaml.YAMLError) as exc:
            errors.append(f"Could not read {path.relative_to(REPO_ROOT)}: {exc}")
            continue
        if not isinstance(cases, list):
            errors.append(f"{path.relative_to(REPO_ROOT)} must contain a YAML list of cases")
            continue
        counts[name] = len(cases)
    return counts, errors


def check_judge_claims(counts: dict[str, int]) -> list[str]:
    errors: list[str] = []
    if len(counts) != len(EVAL_SUITES):
        return errors  # suite loading already failed loudly

    claim = JUDGE_CLAIM_TEMPLATE.format(**counts)
    for doc in (REPO_ROOT / "README.md", REPO_ROOT / "backend" / "README.md"):
        text = doc.read_text(encoding="utf-8")
        if claim not in text:
            errors.append(
                f"{doc.relative_to(REPO_ROOT)} must contain the canonical eval claim: {claim}"
            )
    return errors


def check_ci_step_names(counts: dict[str, int]) -> list[str]:
    errors: list[str] = []
    text = CI_WORKFLOW.read_text(encoding="utf-8")
    for suite, label in CI_STEP_LABELS.items():
        if suite not in counts:
            continue
        expected = counts[suite]
        pattern = re.compile(rf"{re.escape(label)} \((\d+) cases\)")
        match = pattern.search(text)
        if match is None:
            errors.append(f"{CI_WORKFLOW.relative_to(REPO_ROOT)} is missing a '{label}' step name")
        elif int(match.group(1)) != expected:
            errors.append(
                f"{CI_WORKFLOW.relative_to(REPO_ROOT)}: '{label}' says "
                f"{match.group(1)} cases but {EVAL_SUITES[suite].name} has {expected}"
            )
    return errors


def check_docs_index() -> list[str]:
    linked: set[Path] = set()
    for _line_number, target in relative_links(DOCS_INDEX):
        resolved = resolve_link(DOCS_INDEX, target)
        if resolved is not None:
            linked.add(resolved)

    errors: list[str] = []
    for path in sorted((REPO_ROOT / "docs").rglob("*")):
        if not path.is_file() or path == DOCS_INDEX:
            continue
        if path.resolve() not in linked:
            errors.append(
                f"{path.relative_to(REPO_ROOT)} is not linked from docs/README.md"
            )
    return errors


def check_section_numbering() -> list[str]:
    numbers = []
    for line in CONTRACTS_DOC.read_text(encoding="utf-8").splitlines():
        match = SECTION_RE.match(line)
        if match:
            numbers.append(int(match.group(1)))
    expected = list(range(1, len(numbers) + 1))
    if numbers != expected:
        return [
            f"{CONTRACTS_DOC.relative_to(REPO_ROOT)} has non-contiguous section "
            f"numbers {numbers}; expected {expected}"
        ]
    return []


def main() -> int:
    print("DesignDojo documentation & claim check")
    print("-" * 45)

    counts, errors = load_suite_counts()
    errors.extend(check_links())
    errors.extend(check_judge_claims(counts))
    errors.extend(check_ci_step_names(counts))
    errors.extend(check_docs_index())
    errors.extend(check_section_numbering())

    if errors:
        print(f"FAILED: found {len(errors)} issue(s):")
        for index, error in enumerate(errors, 1):
            print(f"  {index}. {error}")
        return 1

    print(f"Eval suites: {counts}")
    print(f"Checked relative links in {len(LINK_CHECKED_DOCS)} documents")
    print("README claim and CI step names match the YAML case counts")
    print("docs/README.md links every document under docs/")
    print("AGENT_CONTRACTS.md section numbers are contiguous")
    print("SUCCESS: documentation links and claims are consistent")
    return 0


if __name__ == "__main__":
    sys.exit(main())
