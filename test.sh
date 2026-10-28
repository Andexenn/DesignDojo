#!/usr/bin/env bash
# DesignDojo Test & Sparring Runner
set -e

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$REPO_ROOT"

IMAGE="ghcr.io/andexenn/designdojo/backend:latest"

run_in_container() {
    podman run -i --user root --rm \
        -v "$REPO_ROOT/backend/app:/app/app:Z" \
        -v "$REPO_ROOT/backend:/app/backend:Z" \
        -v "$REPO_ROOT/data:/app/data:Z" \
        -v "$REPO_ROOT/evals:/app/evals:Z" \
        -v "$REPO_ROOT/scripts:/app/scripts:Z" \
        -v "$REPO_ROOT/docs:/app/docs:Z" \
        -e PYTHONPATH="/app/backend:/install/lib/python3.11/site-packages" \
        "$IMAGE" "$@"
}

CMD="${1:-all}"
shift || true

case "$CMD" in
    unit|units|pytest)
        echo "🥋 Running Unit Test Suite (pytest)..."
        run_in_container pytest /app/backend/tests "$@"
        ;;
    eval|evals)
        echo "🥋 Running Behavioral Eval Harness (run_evals.py)..."
        run_in_container python3 /app/scripts/run_evals.py "$@"
        ;;
    checkpoint|cp1)
        echo "🥋 Running Checkpoint #1 Verification..."
        run_in_container python3 /app/scripts/run_checkpoint_1.py "$@"
        ;;
    validate|data)
        echo "🥋 Validating Dataset & Fixtures Integrity..."
        run_in_container python3 /app/scripts/validate_data.py "$@"
        ;;
    lint|ruff)
        echo "🥋 Running Ruff Linter & Formatter Check..."
        run_in_container ruff check --config /app/backend/pyproject.toml /app/backend /app/scripts "$@"
        ;;
    interview|sparring)
        echo "🥋 Entering Dojo Interactive Sparring Kata..."
        podman run -it --user root --rm \
            -v "$REPO_ROOT/backend/app:/app/app:Z" \
            -v "$REPO_ROOT/backend:/app/backend:Z" \
            -v "$REPO_ROOT/data:/app/data:Z" \
            -v "$REPO_ROOT/evals:/app/evals:Z" \
            -v "$REPO_ROOT/scripts:/app/scripts:Z" \
            -v "$REPO_ROOT/docs:/app/docs:Z" \
            -e PYTHONPATH="/app/backend:/install/lib/python3.11/site-packages" \
            "$IMAGE" python3 /app/scripts/cli_interview.py "$@"
        ;;
    all)
        echo "══════════════════════════════════════════════════════════════"
        echo "🥋 DesignDojo Full Test Verification Suite"
        echo "══════════════════════════════════════════════════════════════"
        echo ""
        echo "1. Data & Fixtures Validation:"
        run_in_container python3 /app/scripts/validate_data.py
        echo ""
        echo "2. Ruff Code Hygiene:"
        run_in_container ruff check --config /app/backend/pyproject.toml /app/backend /app/scripts
        echo ""
        echo "3. Unit Test Suite (pytest):"
        run_in_container pytest /app/backend/tests
        echo ""
        echo "4. Behavioral Eval Suite (Frozen):"
        run_in_container python3 /app/scripts/run_evals.py --suite frozen
        echo ""
        echo "5. Checkpoint #1 Live Kata:"
        run_in_container python3 /app/scripts/run_checkpoint_1.py
        echo ""
        echo "══════════════════════════════════════════════════════════════"
        echo "✅ ALL DESIGN DOJO VERIFICATIONS PASSED!"
        echo "══════════════════════════════════════════════════════════════"
        ;;
    *)
        echo "Usage: ./test.sh [all|units|evals|checkpoint|validate|lint|interview]"
        echo "Examples:"
        echo "  ./test.sh units                  # Run 54 pytest unit tests"
        echo "  ./test.sh evals --case MOD-001   # Run specific eval case"
        echo "  ./test.sh checkpoint             # Run 6-beat Checkpoint #1"
        echo "  ./test.sh interview              # Start interactive terminal sparring"
        echo "  ./test.sh all                    # Run all validations"
        exit 1
        ;;
esac
