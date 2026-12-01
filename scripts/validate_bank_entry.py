#!/usr/bin/env python3
"""Permanent Problem Bank Registry Gate for DesignDojo (§11 Data Reliability).

Validates every problem kata under `data/problems/*.json` against the 4 invariants
and 6 defect-prevention rules:
  1. Valid JSON syntax & rubric weights strictly summing to 100.
  2. One source of truth per fact: resolved session bank at init has zero conflicts.
  3. Derived over stored: no stored `scale_facts` prose; tuple `scale_input` math checks out.
  4. Enumerated over counted: `len(consistency_collisions) == num_consistency_collisions`;
     breaking tuples list non-empty `breaking_reasons`.
  5. Countable C9 signals: `rubric_anchors` free of subjective LLM-as-judge verbs;
     qualitative prose lives in `coach_report_anchors`; `post_session_signals` separated
     from live `question_bank.hiring_manager`.
  6. Schema hygiene & provenance separation: `belt_range` only (no redundant `belt`/`difficulty`),
     tuple-list `parameter_tuples` (no belt-keyed presets), `expected_decisions` separated from
     `expected_components`, curation-only `reference_sources`, and dual-copy sync.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKEND_SRC = REPO_ROOT / "backend" / "src"
if str(BACKEND_SRC) not in sys.path:
    sys.path.insert(0, str(BACKEND_SRC))

from designdojo.constants.guardrails import (  # noqa: E402
    BANNED_PRAISE_PATTERNS,
    MID_INTERVIEW_SCORE_PATTERNS,
)
from designdojo.constants.interview import BELT_ORDER, BELT_RANK, RUBRIC_WEIGHTS  # noqa: E402
from designdojo.loaders.bank_math import (  # noqa: E402
    compute_difficulty_score,
    derive_scale_metrics,
    resolve_frozen_bank,
)


def _check_bank_answer_renderability(answer: str, label: str) -> list[str]:
    """Pre-validates clarification bank strings against OutputGuard rules (EC-016 / C5)."""
    errs: list[str] = []
    clean = str(answer or "").strip()
    if not clean:
        errs.append(f"{label}: empty bank answer")
        return errs
    word_count = len(clean.split())
    if word_count > 100:
        errs.append(
            f"{label}: bank answer exceeds 100 words ({word_count}) — risks OutputGuard cap"
        )
    if clean.count("?") > 1:
        errs.append(f"{label}: bank answer violates C2 (>1 '?')")
    for pat in BANNED_PRAISE_PATTERNS:
        if pat.search(clean):
            errs.append(f"{label}: bank answer contains C9 banned praise")
            break
    for pat in MID_INTERVIEW_SCORE_PATTERNS:
        if pat.search(clean):
            errs.append(f"{label}: bank answer contains C9 premature score/belt term")
            break
    return errs

VALID_BELTS = set(BELT_RANK.keys())
FORBIDDEN_TOP_KEYS = ("belt", "difficulty", "scale_facts")
SUBJECTIVE_JUDGE_RE = re.compile(
    r"\b(?:articulates?|defends?|coherently|structured|clearly|"
    r"effectively|elegantly|soundly|judiciously|panicked)\b",
    re.IGNORECASE,
)
RETROSPECTIVE_HM_RE = re.compile(
    r"^\s*(?:did (?:the candidate|they)|under the outage|were they)",
    re.IGNORECASE,
)
COMPONENT_DECISION_RE = re.compile(r"\b(?:decision|trade[- ]?off)\b|\bvs\b", re.IGNORECASE)
PRIMARY_VOLUME_RE = re.compile(
    r"\b(\d+(?:\.\d+)?)\s*([kmb])\b(?:\s+new|\s+daily|\s+posts|\s+vehicles|\s+urls|\s+notifications)?",
    re.IGNORECASE,
)


def _extract_scale_markers(text: str) -> set[str]:
    """Extracts uppercase volume tokens like {'100K'} or {'100M'} for conflict checks."""
    return {f"{m.group(1)}{m.group(2).upper()}" for m in PRIMARY_VOLUME_RE.finditer(text)}


def validate_bank_entry(
    data: dict[str, Any],
    *,
    entry_name: str = "<entry>",
    source_path: Path | None = None,
    packaged_path: Path | None = None,
) -> list[str]:
    """Validates a single parsed problem bank JSON entry and returns error strings."""
    errors: list[str] = []

    # 1. Required fields & forbidden legacy/redundant keys
    req_fields = (
        "id",
        "title",
        "belt_range",
        "prompt",
        "structural_metadata",
        "seed_requirements",
        "expected_components",
        "expected_decisions",
        "common_pitfalls",
        "question_bank",
        "clarification_bank",
        "post_session_signals",
        "rubric",
        "rubric_anchors",
        "coach_report_anchors",
        "c9_signals",
        "reference_sources",
    )
    for rf in req_fields:
        if rf not in data:
            errors.append(f"{entry_name}: missing required field '{rf}'")

    for bad_key in FORBIDDEN_TOP_KEYS:
        if bad_key in data:
            errors.append(
                f"{entry_name}: forbidden legacy/redundant top-level key '{bad_key}' "
                "(use belt_range + derived scale_input)"
            )

    # 2. Belt range hygiene
    belt_range = data.get("belt_range")
    floor_b = "white"
    ceil_b = "black"
    if not isinstance(belt_range, dict):
        errors.append(f"{entry_name}: 'belt_range' must be an object")
    else:
        floor_b = str(belt_range.get("floor", "")).lower()
        ceil_b = str(belt_range.get("ceiling", "")).lower()
        if floor_b not in VALID_BELTS:
            errors.append(f"{entry_name}: invalid belt_range.floor '{floor_b}'")
        if ceil_b not in VALID_BELTS:
            errors.append(f"{entry_name}: invalid belt_range.ceiling '{ceil_b}'")
        if floor_b in VALID_BELTS and ceil_b in VALID_BELTS:
            if BELT_RANK[floor_b] > BELT_RANK[ceil_b]:
                errors.append(f"{entry_name}: belt_range.floor '{floor_b}' > ceiling '{ceil_b}'")

    # 3. Rubric weights sum to 100
    rubric = data.get("rubric")
    if not isinstance(rubric, dict):
        errors.append(f"{entry_name}: 'rubric' must be an object")
    else:
        missing_dims = set(RUBRIC_WEIGHTS.keys()) - set(rubric.keys())
        if missing_dims:
            errors.append(f"{entry_name}: rubric missing dimensions {sorted(missing_dims)}")
        total_w = sum(int(v) for v in rubric.values() if isinstance(v, (int, float)))
        if total_w != 100:
            errors.append(f"{entry_name}: rubric weights sum to {total_w}, expected 100")

    # 4. Expected components vs decisions separation
    exp_comp = data.get("expected_components") or []
    exp_dec = data.get("expected_decisions") or []
    if not isinstance(exp_comp, list) or not exp_comp:
        errors.append(f"{entry_name}: expected_components must be a non-empty list")
    else:
        for comp in exp_comp:
            if COMPONENT_DECISION_RE.search(str(comp)):
                errors.append(
                    f"{entry_name}: expected_components contains decision phrase '{comp}' "
                    "(move to expected_decisions)"
                )
    if not isinstance(exp_dec, list) or not exp_dec:
        errors.append(f"{entry_name}: expected_decisions must be a non-empty list")

    # 5. Live question_bank vs retrospective post_session_signals & C2 single-question check
    q_bank = data.get("question_bank")
    if not isinstance(q_bank, dict):
        errors.append(f"{entry_name}: question_bank must be an object")
    else:
        for role in ("data_architect", "scalability_skeptic"):
            qs = q_bank.get(role)
            if not isinstance(qs, list) or not qs:
                errors.append(f"{entry_name}: question_bank.{role} must be a non-empty list")
                continue
            for idx, q in enumerate(qs):
                if str(q).count("?") > 1:
                    errors.append(
                        f"{entry_name}: question_bank.{role}[{idx}] violates C2 (>1 '?')"
                    )
        hm_qs = q_bank.get("hiring_manager") or []
        for idx, q in enumerate(hm_qs):
            q_str = str(q)
            if RETROSPECTIVE_HM_RE.search(q_str) or "the candidate" in q_str.lower():
                errors.append(
                    f"{entry_name}: question_bank.hiring_manager[{idx}] is a retrospective "
                    "eval checklist item; move to post_session_signals"
                )
            if q_str.count("?") > 1:
                errors.append(
                    f"{entry_name}: question_bank.hiring_manager[{idx}] violates C2 (>1 '?')"
                )

    post_signals = data.get("post_session_signals")
    if not isinstance(post_signals, list) or len(post_signals) < 3:
        errors.append(f"{entry_name}: post_session_signals must have at least 3 items")

    # 6. Countable C9 anchors vs Slot-2 prose coach_report_anchors
    anchors = data.get("rubric_anchors") or {}
    coach_anchors = data.get("coach_report_anchors") or {}
    c9_signals = data.get("c9_signals") or {}
    for dim in RUBRIC_WEIGHTS:
        dim_a = anchors.get(dim)
        if not isinstance(dim_a, dict):
            errors.append(f"{entry_name}: rubric_anchors.{dim} missing")
        else:
            for tier in ("1", "3", "5"):
                val = str(dim_a.get(tier, "")).strip()
                if not val:
                    errors.append(f"{entry_name}: rubric_anchors.{dim}.{tier} missing")
                elif SUBJECTIVE_JUDGE_RE.search(val):
                    m = SUBJECTIVE_JUDGE_RE.search(val)
                    errors.append(
                        f"{entry_name}: rubric_anchors.{dim}.{tier} contains subjective prose "
                        f"'{m.group(0)}' (use countable code signals; prose in coach_report)"
                    )
        if not isinstance(coach_anchors.get(dim), dict):
            errors.append(f"{entry_name}: coach_report_anchors.{dim} missing")
        if not isinstance(c9_signals.get(dim), dict):
            errors.append(f"{entry_name}: c9_signals.{dim} missing")

    # 6b. Pre-validate clarification_bank renderability against OutputGuard (EC-016 / C5)
    for idx, b_item in enumerate(data.get("clarification_bank") or []):
        errors.extend(
            _check_bank_answer_renderability(
                str((b_item or {}).get("answer", "")),
                f"{entry_name}:clarification_bank[{idx}]",
            )
        )

    # 6c. Distinct rubric_anchors tiers & non-empty c9_signals (EC-016 / D6)
    for dim in RUBRIC_WEIGHTS:
        dim_a = anchors.get(dim)
        if isinstance(dim_a, dict):
            tiers = [str(dim_a.get(t, "")).strip().lower() for t in ("1", "3", "5")]
            if all(tiers) and len(set(tiers)) < 3:
                errors.append(
                    f"{entry_name}: rubric_anchors.{dim} tiers 1/3/5 must be distinct"
                )
        dim_sig = c9_signals.get(dim)
        if isinstance(dim_sig, dict) and not dim_sig:
            errors.append(f"{entry_name}: c9_signals.{dim} must be non-empty")

    # 7. Structural metadata: template_id, tuple-keyed parameters, collisions, derived math, C1
    struct_meta = data.get("structural_metadata") or {}
    template_id = str(struct_meta.get("template_id") or "").strip()
    if not template_id or not re.fullmatch(r"[a-z][a-z0-9_]*", template_id):
        errors.append(
            f"{entry_name}: structural_metadata.template_id must be a non-empty snake_case "
            "identifier (e.g. 'kv_redirect', 'async_notification', 'fanout_timeline', "
            "'edge_sync_sla')"
        )
    if "parameter_presets" in struct_meta:
        errors.append(
            f"{entry_name}: structural_metadata.parameter_presets must be replaced with "
            "tuple list 'parameter_tuples'"
        )
    tuples = struct_meta.get("parameter_tuples")
    if not isinstance(tuples, list) or not tuples:
        errors.append(
            f"{entry_name}: structural_metadata.parameter_tuples must be a non-empty list"
        )
    else:
        seen_ids: set[str] = set()
        reachable_belts: set[str] = set()
        for idx, tcfg in enumerate(tuples):
            tid = str(tcfg.get("tuple_id") or "")
            if not tid:
                errors.append(f"{entry_name}: parameter_tuples[{idx}] missing tuple_id")
                continue
            if tid in seen_ids:
                errors.append(f"{entry_name}: duplicate tuple_id '{tid}'")
            seen_ids.add(tid)

            # Enumerated over counted
            n_col = tcfg.get("num_consistency_collisions")
            cols = tcfg.get("consistency_collisions")
            if not isinstance(n_col, int) or not isinstance(cols, list):
                errors.append(
                    f"{entry_name}:{tid}: must define int num_consistency_collisions and "
                    "list consistency_collisions"
                )
            elif len(cols) != n_col:
                errors.append(
                    f"{entry_name}:{tid}: num_consistency_collisions={n_col} != "
                    f"len(consistency_collisions)={len(cols)}"
                )
            else:
                for c_idx, c_item in enumerate(cols):
                    for ck in ("id", "req_a", "req_b", "tension"):
                        if not str((c_item or {}).get(ck, "")).strip():
                            errors.append(
                                f"{entry_name}:{tid}: consistency_collisions[{c_idx}] "
                                f"missing '{ck}'"
                            )

            survives = bool(tcfg.get("canonical_architecture_survives", True))
            b_reasons = tcfg.get("breaking_reasons") or []
            if not survives and len(b_reasons) == 0:
                errors.append(
                    f"{entry_name}:{tid}: canonical_architecture_survives=false requires "
                    "non-empty breaking_reasons"
                )
            if survives and len(b_reasons) > 0:
                errors.append(
                    f"{entry_name}:{tid}: canonical_architecture_survives=true must have empty "
                    "breaking_reasons"
                )

            # Derived over stored math + belt calibration check
            s_in = tcfg.get("scale_input")
            if not isinstance(s_in, dict) or not s_in:
                errors.append(f"{entry_name}:{tid}: missing scale_input dictionary")
            else:
                try:
                    metrics = derive_scale_metrics(s_in)
                    if (
                        metrics.get("writes_per_sec_avg", 0) <= 0
                        or metrics.get("annual_storage_gb", 0) <= 0
                    ):
                        errors.append(f"{entry_name}:{tid}: derived throughput/storage must be > 0")
                except Exception as exc:
                    errors.append(f"{entry_name}:{tid}: scale_input derivation failed: {exc}")

            if floor_b in VALID_BELTS and ceil_b in VALID_BELTS:
                cal = tcfg.get("calibrated_belt")
                report = compute_difficulty_score(tcfg, floor_b, ceil_b)
                reachable_belts.add(report.belt)
                if cal and report.belt != cal:
                    errors.append(
                        f"{entry_name}:{tid}: calibrated_belt='{cal}' != "
                        f"computed='{report.belt}' (score={report.score})"
                    )

            # Pre-validate tuple override strings against OutputGuard rules (EC-016 / C5)
            for ov_k, ov_v in (tcfg.get("clarification_overrides") or {}).items():
                errors.extend(
                    _check_bank_answer_renderability(
                        str(ov_v), f"{entry_name}:{tid}:clarification_overrides.{ov_k}"
                    )
                )

            # One source of truth check via resolve_frozen_bank()
            resolved_bank, resolved_seed = resolve_frozen_bank(data, tcfg)
            overrides = tcfg.get("clarification_overrides") or {}
            if "scale" in overrides:
                ov_markers = _extract_scale_markers(str(overrides["scale"]))
                seed_markers = _extract_scale_markers(str(resolved_seed.get("scale", "")))
                if ov_markers and seed_markers and not (ov_markers <= seed_markers):
                    errors.append(
                        f"{entry_name}:{tid}: resolved seed_requirements.scale conflicts with "
                        f"override ({seed_markers} vs {ov_markers})"
                    )
                for b_item in resolved_bank:
                    if "scale" in (b_item.get("unlocks") or []):
                        item_markers = _extract_scale_markers(str(b_item.get("answer", "")))
                        if ov_markers and item_markers and not (ov_markers <= item_markers):
                            errors.append(
                                f"{entry_name}:{tid}: resolved clarification_bank scale conflicts "
                                f"with override ({item_markers} vs {ov_markers})"
                            )

        # Full [floor, ceiling] belt reachability across parameter tuples (EC-016 / E5)
        if (
            floor_b in VALID_BELTS
            and ceil_b in VALID_BELTS
            and BELT_RANK[floor_b] <= BELT_RANK[ceil_b]
        ):
            expected_belts = {
                BELT_ORDER[r] for r in range(BELT_RANK[floor_b], BELT_RANK[ceil_b] + 1)
            }
            missing_belts = expected_belts - reachable_belts
            if missing_belts:
                errors.append(
                    f"{entry_name}: belt_range [{floor_b}..{ceil_b}] has unreachable belt(s) "
                    f"{sorted(missing_belts)} across parameter_tuples"
                )

    # 8. Provenance separation
    refs = data.get("reference_sources")
    if not isinstance(refs, list) or not refs:
        errors.append(f"{entry_name}: reference_sources must be a non-empty list")
    else:
        allowed_prov = {
            "external_reference",
            "entry_authored_with_reference",
            "domain_grounding",
        }
        for idx, ref in enumerate(refs):
            if not isinstance(ref, dict) or not ref.get("name") or not ref.get("url"):
                errors.append(f"{entry_name}: reference_sources[{idx}] missing name/url")
                continue
            if ref.get("usage") != "curation_time_only":
                errors.append(
                    f"{entry_name}: reference_sources[{idx}] must set usage='curation_time_only'"
                )
            if ref.get("provenance_type") not in allowed_prov:
                errors.append(
                    f"{entry_name}: reference_sources[{idx}] invalid provenance_type "
                    f"'{ref.get('provenance_type')}'"
                )
            if "first case study" in str(ref.get("name", "")).lower():
                errors.append(f"{entry_name}: Alex Xu TinyURL is Ch. 8, not 'first case study'")

    # 9. Dual-copy sync
    if source_path and packaged_path:
        if not packaged_path.exists():
            errors.append(f"Missing packaged copy of {source_path.name} in {packaged_path.parent}")
        elif packaged_path.read_bytes() != source_path.read_bytes():
            errors.append(f"Packaged copy {packaged_path} is out of sync with {source_path}")

    return errors


def main(argv: list[str] | None = None) -> int:
    """Runs registry validation across all problems or explicitly passed JSON paths."""
    args = argv if argv is not None else sys.argv[1:]
    problems_dir = REPO_ROOT / "data" / "problems"
    packaged_dir = REPO_ROOT / "backend" / "src" / "designdojo" / "data" / "problems"
    paths = [Path(p) for p in args] if args else sorted(problems_dir.glob("*.json"))

    all_errors: list[str] = []
    for p_path in paths:
        try:
            with open(p_path, encoding="utf-8") as f:
                data = json.load(f)
        except Exception as exc:
            all_errors.append(f"{p_path.name}: invalid JSON ({exc})")
            continue
        pkg = (
            packaged_dir / p_path.name
            if p_path.parent.resolve() == problems_dir.resolve()
            else None
        )
        all_errors.extend(
            validate_bank_entry(data, entry_name=p_path.name, source_path=p_path, packaged_path=pkg)
        )

    if all_errors:
        print(f"FAILED bank entry validation ({len(all_errors)} issue(s)):")
        for idx, err in enumerate(all_errors, 1):
            print(f"  {idx}. {err}")
        return 1
    print(f"SUCCESS: {len(paths)} problem bank entry file(s) passed all §11 quality gates.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
