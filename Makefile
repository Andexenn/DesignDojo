# ==============================================================================
# DesignDojo 🥋 — Automation & Testing Makefile
# ==============================================================================

.DEFAULT_GOAL := help
.PHONY: help all test units unit evals eval checkpoint validate lint format interview serve web clean

# ------------------------------------------------------------------------------
# Configuration Variables
# ------------------------------------------------------------------------------
IMAGE       ?= ghcr.io/andexenn/designdojo/backend:latest
CONTAINER   ?= podman
REPO_ROOT   := $(shell pwd)
PORT        ?= 8000
SUITE       ?= eval
CASE        ?=
PROBLEM     ?= url-shortener

RUN_CONTAINER = $(CONTAINER) run --user root --rm \
	-v $(REPO_ROOT)/backend/src/designdojo:/app/designdojo:Z \
	-v $(REPO_ROOT)/backend:/app/backend:Z \
	-v $(REPO_ROOT)/data:/app/data:Z \
	-v $(REPO_ROOT)/evals:/app/evals:Z \
	-v $(REPO_ROOT)/scripts:/app/scripts:Z \
	-v $(REPO_ROOT)/docs:/app/docs:Z \
	-e PYTHONIOENCODING="utf-8" \
	-e LANG="C.UTF-8" \
	-e LC_ALL="C.UTF-8" \
	-e PYTHONPATH="/app/backend/src:/install/lib/python3.11/site-packages" \
	$(IMAGE)

RUN_INTERACTIVE = $(CONTAINER) run -it --user root --rm \
	-v $(REPO_ROOT)/backend/src/designdojo:/app/designdojo:Z \
	-v $(REPO_ROOT)/backend:/app/backend:Z \
	-v $(REPO_ROOT)/data:/app/data:Z \
	-v $(REPO_ROOT)/evals:/app/evals:Z \
	-v $(REPO_ROOT)/scripts:/app/scripts:Z \
	-v $(REPO_ROOT)/docs:/app/docs:Z \
	-e PYTHONIOENCODING="utf-8" \
	-e LANG="C.UTF-8" \
	-e LC_ALL="C.UTF-8" \
	-e PYTHONPATH="/app/backend/src:/install/lib/python3.11/site-packages" \
	$(IMAGE)

# ------------------------------------------------------------------------------
# Targets
# ------------------------------------------------------------------------------

help: ## Show this help message
	@echo "🥋 \033[1mDesignDojo — Command Palette\033[0m"
	@echo ""
	@echo "\033[36mTest & Verification Targets:\033[0m"
	@awk 'BEGIN {FS = ":.*?## "} /^[a-zA-Z_-]+:.*?## / {printf "  \033[1;33m%-14s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)
	@echo ""
	@echo "\033[36mExamples:\033[0m"
	@echo "  make test                      # Run complete test & verification suite"
	@echo "  make units                     # Run 54 unit tests"
	@echo "  make evals                     # Run frozen behavioral eval suite"
	@echo "  make evals CASE=MOD-001        # Run single eval case with verbose traces"
	@echo "  make checkpoint                # Run 6-beat Checkpoint #1 mock interview"
	@echo "  make interview                 # Start live interactive sparring kata in terminal"
	@echo "  make interview PROBLEM=news-feed # Spar on a different challenge problem"

test: validate lint units evals checkpoint ## Run entire test & verification battery (validate, lint, units, evals, checkpoint)
	@echo ""
	@echo "══════════════════════════════════════════════════════════════"
	@echo "✅ ALL DESIGN DOJO VERIFICATIONS PASSED!"
	@echo "══════════════════════════════════════════════════════════════"

all: test ## Alias for 'test'

units: ## Run unit tests with pytest
	@echo "🥋 Running Unit Test Suite (pytest)..."
	@$(RUN_CONTAINER) pytest /app/backend/tests

unit: units ## Alias for 'units'

evals: ## Run behavioral evaluation harness (use CASE=<id> for single case)
ifdef CASE
	@echo "🥋 Running Behavioral Eval Case $(CASE)..."
	@$(RUN_CONTAINER) python3 /app/scripts/run_evals.py --suite $(SUITE) --case $(CASE) --verbose
else
	@echo "🥋 Running Behavioral Eval Suite ($(SUITE))..."
	@$(RUN_CONTAINER) python3 /app/scripts/run_evals.py --suite $(SUITE)
endif

eval: evals ## Alias for 'evals'

checkpoint: ## Run Checkpoint #1 6-beat end-to-end verification
	@echo "🥋 Running Checkpoint #1 Live Kata Verification..."
	@$(RUN_CONTAINER) python3 /app/scripts/run_checkpoint_1.py

validate: ## Validate problem definitions, fixtures, and eval suite integrity
	@echo "🥋 Validating Dataset & Fixtures Integrity..."
	@$(RUN_CONTAINER) python3 /app/scripts/validate_data.py

lint: ## Run Ruff linter on backend and scripts
	@echo "🥋 Running Ruff Linter..."
	@$(RUN_CONTAINER) ruff check --config /app/backend/pyproject.toml /app/backend /app/scripts

format: ## Format code using Ruff
	@echo "🥋 Formatting Code with Ruff..."
	@$(RUN_CONTAINER) ruff format --config /app/backend/pyproject.toml /app/backend /app/scripts

interview: ## Start interactive CLI sparring session (PROBLEM=url-shortener)
	@echo "🥋 Entering Dojo Interactive Sparring Kata ($(PROBLEM))..."
	@$(RUN_INTERACTIVE) python3 /app/scripts/cli_interview.py $(PROBLEM)

serve: ## Launch DesignDojo Web UI & API server on http://localhost:8000
	@echo "🥋 Launching DesignDojo Web App on \033[1;32mhttp://localhost:$(PORT)\033[0m ..."
	@$(CONTAINER) run -it --user root --rm \
		-p $(PORT):$(PORT) \
		-v $(REPO_ROOT)/backend/src/designdojo:/app/designdojo:Z \
		-v $(REPO_ROOT)/backend:/app/backend:Z \
		-v $(REPO_ROOT)/data:/app/data:Z \
		-v $(REPO_ROOT)/evals:/app/evals:Z \
		-v $(REPO_ROOT)/scripts:/app/scripts:Z \
		-e PYTHONIOENCODING="utf-8" \
		-e LANG="C.UTF-8" \
		-e LC_ALL="C.UTF-8" \
		-e PYTHONPATH="/app/backend/src:/install/lib/python3.11/site-packages" \
		$(IMAGE) uvicorn designdojo.main:app --host 0.0.0.0 --port $(PORT)

web: serve ## Alias for 'serve'

clean: ## Clean up caches and temporary database files
	@echo "🧹 Cleaning temporary files and caches..."
	@find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	@find . -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null || true
	@find . -type d -name ".ruff_cache" -exec rm -rf {} + 2>/dev/null || true
	@rm -f data/checkpoints/*.db data/observability/*.db 2>/dev/null || true
	@echo "✨ Clean complete."
