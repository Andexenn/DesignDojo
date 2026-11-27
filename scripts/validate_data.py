#!/usr/bin/env python3
"""
DesignDojo Data & Evaluation Suite Validator
Verifies structural integrity and cross-references between:
- data/problems/*.json
- data/fixtures/states.json
- evals/evals.yaml
- evals/dev_evals.yaml
"""

import json
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent

PROBLEMS_DIR = REPO_ROOT / "data" / "problems"
FIXTURES_FILE = REPO_ROOT / "data" / "fixtures" / "states.json"
DEV_FIXTURES_FILE = REPO_ROOT / "data" / "fixtures" / "dev_states.json"
EVALS_FILE = REPO_ROOT / "evals" / "evals.yaml"
DEV_EVALS_FILE = REPO_ROOT / "evals" / "dev_evals.yaml"
HELD_OUT_EVALS_FILE = REPO_ROOT / "evals" / "held_out_evals.yaml"

VALID_BELTS = {"white", "yellow", "green", "blue", "black"}
PACKAGED_PROBLEMS_DIR = REPO_ROOT / "backend" / "src" / "designdojo" / "data" / "problems"
VALID_STAGES = {"CLARIFYING", "HIGH_LEVEL", "DEEP_DIVE", "WRAP_UP"}
VALID_AGENTS = {
    "moderator",
    "analyst",
    "requirements_analyst",
    "architect",
    "data_architect",
    "skeptic",
    "scalability_skeptic",
    "hiring_manager",
}


def validate_problems():
    print("--> Checking problem configs in data/problems/...")
    problems = {}
    if not PROBLEMS_DIR.exists():
        return False, ["Problems directory not found: " + str(PROBLEMS_DIR)]

    errors = []
    for p_path in sorted(PROBLEMS_DIR.glob("*.json")):
        try:
            with open(p_path, encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            errors.append(f"Failed to parse JSON {p_path.name}: {e}")
            continue

        req_fields = [
            "id",
            "title",
            "belt",
            "difficulty",
            "prompt",
            "seed_requirements",
            "scale_facts",
            "expected_components",
            "common_pitfalls",
            "question_bank",
        ]
        for rf in req_fields:
            if rf not in data:
                errors.append(f"Problem {p_path.name} is missing required field: '{rf}'")

        if data.get("belt") not in VALID_BELTS:
            belt_err = (
                f"Problem {p_path.name} has invalid belt '{data.get('belt')}'. "
                f"Expected one of {VALID_BELTS}"
            )
            errors.append(belt_err)

        belt_range = data.get("belt_range")
        if not isinstance(belt_range, dict):
            errors.append(f"Problem {p_path.name} is missing structural 'belt_range'")
        else:
            if belt_range.get("floor") not in VALID_BELTS:
                errors.append(f"Problem {p_path.name} has invalid belt_range.floor")
            if belt_range.get("ceiling") not in VALID_BELTS:
                errors.append(f"Problem {p_path.name} has invalid belt_range.ceiling")

        packaged_copy = PACKAGED_PROBLEMS_DIR / p_path.name
        if not packaged_copy.exists():
            errors.append(f"Missing packaged copy of {p_path.name} in {PACKAGED_PROBLEMS_DIR}")
        elif packaged_copy.read_bytes() != p_path.read_bytes():
            errors.append(
                f"Packaged copy {packaged_copy} is out of sync with {p_path}"
            )

        q_bank = data.get("question_bank", {})
        if not isinstance(q_bank, dict):
            errors.append(f"Problem {p_path.name} question_bank must be a dictionary")
        else:
            has_clarification_bank = (
                "clarification_bank" in data
                and isinstance(data["clarification_bank"], list)
                and len(data["clarification_bank"]) > 0
            )
            required_roles = ["data_architect", "scalability_skeptic"]
            if not has_clarification_bank:
                required_roles.append("requirements_analyst")

            for role in required_roles:
                if role not in q_bank or len(q_bank[role]) == 0:
                    q_err = (
                        f"Problem {p_path.name} question_bank is missing or has empty "
                        f"questions for role '{role}'"
                    )
                    errors.append(q_err)

        problems[data.get("id", p_path.stem)] = data

    print(f"    Loaded {len(problems)} problem configs: {list(problems.keys())}")
    return problems, errors


def validate_fixtures():
    print("--> Checking state fixtures in data/fixtures/states.json...")
    fixtures = {}
    if not FIXTURES_FILE.exists():
        return False, ["Fixtures file not found: " + str(FIXTURES_FILE)]

    errors = []
    try:
        with open(FIXTURES_FILE, encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:
        return False, [f"Failed to parse fixtures JSON: {e}"]

    raw_fixtures = data.get("fixtures", [])
    if not isinstance(raw_fixtures, list):
        errors.append("Expected 'fixtures' in states.json to be an array")
        return {}, errors

    for fix in raw_fixtures:
        fid = fix.get("fixture_id")
        if not fid:
            errors.append("Fixture found without 'fixture_id'")
            continue
        state = fix.get("state", {})
        if not state:
            errors.append(f"Fixture '{fid}' is missing 'state'")
            continue

        for k in ["problem", "stage", "turnCount", "requirements", "speakingTurns"]:
            if k not in state:
                errors.append(f"Fixture '{fid}' state is missing key '{k}'")

        if state.get("stage") not in VALID_STAGES:
            stage_err = (
                f"Fixture '{fid}' has invalid stage '{state.get('stage')}'. "
                f"Expected one of {VALID_STAGES}"
            )
            errors.append(stage_err)

        fixtures[fid] = fix

    if DEV_FIXTURES_FILE.exists():
        try:
            with open(DEV_FIXTURES_FILE, encoding="utf-8") as f:
                dev_data = json.load(f)
            for fix in dev_data.get("fixtures", []):
                fid = fix.get("fixture_id")
                if fid:
                    fixtures[fid] = fix
        except Exception as e:
            errors.append(f"Failed to parse dev_states JSON: {e}")

    print(f"    Loaded {len(fixtures)} fixtures: {list(fixtures.keys())}")
    return fixtures, errors


def validate_eval_suite(file_path, suite_name, problems, fixtures):
    print(f"--> Checking {suite_name} in {file_path.relative_to(REPO_ROOT)}...")
    if not file_path.exists():
        return [], [f"{suite_name} file not found: {file_path}"]

    errors = []
    try:
        with open(file_path, encoding="utf-8") as f:
            cases = yaml.safe_load(f)
    except Exception as e:
        return [], [f"Failed to parse YAML in {file_path.name}: {e}"]

    if not isinstance(cases, list):
        return [], [f"Expected a list of test cases in {file_path.name}"]

    case_ids = set()
    for case in cases:
        cid = case.get("id")
        if not cid:
            errors.append(f"Encountered case without 'id' in {file_path.name}")
            continue
        if cid in case_ids:
            errors.append(f"Duplicate case ID '{cid}' in {file_path.name}")
        case_ids.add(cid)

        # Cross-ref checks
        prob = case.get("problem")
        if prob and prob not in problems:
            errors.append(f"Case '{cid}' references unknown problem '{prob}'")

        fix = case.get("fixture")
        if fix and fix not in fixtures:
            errors.append(f"Case '{cid}' references unknown fixture '{fix}'")

        stage = case.get("stage")
        if stage and stage not in VALID_STAGES:
            errors.append(f"Case '{cid}' has unknown stage '{stage}'")

        has_turns = isinstance(case.get("turns"), list) and len(case.get("turns", [])) > 0
        is_unit = case.get("kind") == "unit" or case.get("table") is not None
        is_extractor = case.get("agent") == "requirements_extractor"

        if not has_turns and not is_unit and not is_extractor:
            should = case.get("should")
            if not should or not isinstance(should, list) or len(should) == 0:
                errors.append(f"Case '{cid}' has missing or empty 'should' assertions")

            should_not = case.get("should_not")
            if should_not is not None and (
                not isinstance(should_not, list) or len(should_not) == 0
            ):
                errors.append(f"Case '{cid}' has empty 'should_not' assertions list")

    print(f"    Loaded {len(cases)} cases in {suite_name}")
    return cases, errors


def main():
    print("=" * 60)
    print("DesignDojo - Dataset & Eval Suite Validation")
    print("=" * 60)

    total_errors = []

    problems, errs = validate_problems()
    total_errors.extend(errs)

    fixtures, errs = validate_fixtures()
    total_errors.extend(errs)

    frozen_cases, errs = validate_eval_suite(EVALS_FILE, "Frozen Eval Suite", problems, fixtures)
    total_errors.extend(errs)

    dev_cases, errs = validate_eval_suite(DEV_EVALS_FILE, "Dev Scratch Suite", problems, fixtures)
    total_errors.extend(errs)

    held_out_cases = []
    if HELD_OUT_EVALS_FILE.exists():
        held_out_cases, errs = validate_eval_suite(
            HELD_OUT_EVALS_FILE, "Held-Out Blind Suite", problems, fixtures
        )
        total_errors.extend(errs)

    print("-" * 60)
    if total_errors:
        print(f"FAILED: Found {len(total_errors)} issue(s):")
        for i, err in enumerate(total_errors, 1):
            print(f"  {i}. {err}")
        sys.exit(1)
    else:
        print("SUCCESS: All datasets, fixtures, and eval suites are consistent and valid!")
        summary = (
            f"Summary: {len(problems)} problems | {len(fixtures)} fixtures | "
            f"{len(frozen_cases)} frozen cases | {len(dev_cases)} dev cases | "
            f"{len(held_out_cases)} held-out cases"
        )
        print(summary)
        print("=" * 60)
        sys.exit(0)


if __name__ == "__main__":
    main()
