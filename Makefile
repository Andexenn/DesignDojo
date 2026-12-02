# ==============================================================================
# DesignDojo 🥋 — Automation & Testing Makefile
# ==============================================================================

.DEFAULT_GOAL := help
.PHONY: help all test units unit evals eval checkpoint validate lint format interview serve web clean ingress-up ingress-redeploy ingress-reload ingress-down ingress-ps ingress-logs ingress-tunnel-up ingress-tunnel-redeploy ingress-tunnel-down ingress-tunnel-logs prod-up prod-redeploy prod-migrate prod-down prod-ps prod-logs prod-backup migration-new

# ------------------------------------------------------------------------------
# Configuration Variables
# ------------------------------------------------------------------------------
IMAGE       ?= ghcr.io/andexenn/designdojo/backend:latest
PROD_IMAGE  ?= localhost/designdojo:latest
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
	@echo "  make prod-up                   # Start production Podman stack (Caddy + App + Vault)"
	@echo "  make prod-redeploy             # Backup SQLite, refresh Vault secrets & recreate containers"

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

# ------------------------------------------------------------------------------
# Shared VM Ingress Targets (Generic Caddy for all apps on VM)
# ------------------------------------------------------------------------------

ingress-up: ## Start shared VM Caddy reverse proxy (`vm-caddy`)
	@$(CONTAINER) network exists vm-ingress >/dev/null 2>&1 || $(CONTAINER) network create vm-ingress >/dev/null
	@test -f infrastructure/ingress/.env || cp infrastructure/ingress/.env.example infrastructure/ingress/.env
	@$(CONTAINER) compose -f infrastructure/ingress/docker-compose.yml --env-file infrastructure/ingress/.env up -d

ingress-redeploy: ## Recreate shared VM Caddy (picks up edited infrastructure/ingress/.env)
	@$(CONTAINER) network exists vm-ingress >/dev/null 2>&1 || $(CONTAINER) network create vm-ingress >/dev/null
	@test -f infrastructure/ingress/.env || cp infrastructure/ingress/.env.example infrastructure/ingress/.env
	@$(CONTAINER) compose -f infrastructure/ingress/docker-compose.yml --env-file infrastructure/ingress/.env up -d --force-recreate

ingress-reload: ## Validate and hot-reload shared VM Caddyfile without downtime
	@$(CONTAINER) exec vm-caddy caddy validate --config /etc/caddy/Caddyfile
	@$(CONTAINER) exec vm-caddy caddy reload --config /etc/caddy/Caddyfile

ingress-down: ## Stop shared VM Caddy reverse proxy
	@$(CONTAINER) compose -f infrastructure/ingress/docker-compose.yml --env-file infrastructure/ingress/.env down

ingress-ps: ## Show status of shared VM Caddy container
	@$(CONTAINER) compose -f infrastructure/ingress/docker-compose.yml --env-file infrastructure/ingress/.env ps

ingress-logs: ## Tail logs from shared VM Caddy (`vm-caddy`)
	@$(CONTAINER) compose -f infrastructure/ingress/docker-compose.yml --env-file infrastructure/ingress/.env logs -f --tail=100

ingress-tunnel-up: ## Start shared VM Caddy + Cloudflare Tunnel (`vm-caddy` + `vm-cloudflared`)
	@$(CONTAINER) network exists vm-ingress >/dev/null 2>&1 || $(CONTAINER) network create vm-ingress >/dev/null
	@test -f infrastructure/ingress/.env || cp infrastructure/ingress/.env.example infrastructure/ingress/.env
	@grep -Eq '^[[:space:]]*CLOUDFLARE_TUNNEL_TOKEN=.+' infrastructure/ingress/.env || { echo "Error: Set CLOUDFLARE_TUNNEL_TOKEN in infrastructure/ingress/.env first."; exit 1; }
	@$(CONTAINER) compose -f infrastructure/ingress/docker-compose.yml --env-file infrastructure/ingress/.env --profile tunnel up -d

ingress-tunnel-redeploy: ## Recreate shared VM Caddy + Cloudflare Tunnel (picks up updated .env/token)
	@$(CONTAINER) network exists vm-ingress >/dev/null 2>&1 || $(CONTAINER) network create vm-ingress >/dev/null
	@test -f infrastructure/ingress/.env || cp infrastructure/ingress/.env.example infrastructure/ingress/.env
	@grep -Eq '^[[:space:]]*CLOUDFLARE_TUNNEL_TOKEN=.+' infrastructure/ingress/.env || { echo "Error: Set CLOUDFLARE_TUNNEL_TOKEN in infrastructure/ingress/.env first."; exit 1; }
	@$(CONTAINER) compose -f infrastructure/ingress/docker-compose.yml --env-file infrastructure/ingress/.env --profile tunnel up -d --force-recreate

ingress-tunnel-down: ## Stop shared VM Caddy + Cloudflare Tunnel
	@$(CONTAINER) compose -f infrastructure/ingress/docker-compose.yml --env-file infrastructure/ingress/.env --profile tunnel down

ingress-tunnel-logs: ## Tail logs from Cloudflare Tunnel (`vm-cloudflared`)
	@$(CONTAINER) compose -f infrastructure/ingress/docker-compose.yml --env-file infrastructure/ingress/.env --profile tunnel logs -f --tail=100 cloudflared

# ------------------------------------------------------------------------------
# DesignDojo App Targets (Podman Compose + OCI Vault)
# ------------------------------------------------------------------------------

prod-up: ## Start DesignDojo app container (`designdojo-app` + Vault)
	@bash infrastructure/deploy/scripts/compose_stack.sh up

prod-redeploy: ## Backup SQLite, pull PROD_IMAGE if remote, refresh Vault & recreate
	@if podman ps --format '{{.Names}}' | grep -qx 'designdojo-app'; then \
		bash infrastructure/deploy/scripts/backup_sqlite.sh; \
	fi
	@case "$(PROD_IMAGE)" in \
		localhost/*) ;; \
		*) podman pull "$(PROD_IMAGE)" && podman tag "$(PROD_IMAGE)" localhost/designdojo:latest ;; \
	esac
	@DESIGNDOJO_IMAGE="$(PROD_IMAGE)" bash infrastructure/deploy/scripts/compose_stack.sh migrate
	@DESIGNDOJO_IMAGE="$(PROD_IMAGE)" bash infrastructure/deploy/scripts/compose_stack.sh redeploy

prod-migrate: ## Apply pending timestamped MySQL HeatWave migrations
	@DESIGNDOJO_IMAGE="$(PROD_IMAGE)" bash infrastructure/deploy/scripts/compose_stack.sh migrate

migration-new: ## Scaffold a new timestamped MySQL migration (use NAME=add_feature)
	@.venv/bin/python -m designdojo.core.migrations new "$(NAME)" 2>/dev/null || python3 -m designdojo.core.migrations new "$(NAME)"

prod-down: ## Stop production Podman Compose stack
	@bash infrastructure/deploy/scripts/compose_stack.sh down

prod-ps: ## Show status of production containers
	@bash infrastructure/deploy/scripts/compose_stack.sh ps

prod-logs: ## Tail logs from production containers
	@bash infrastructure/deploy/scripts/compose_stack.sh logs

prod-backup: ## Run online SQLite hot backup inside designdojo-app
	@bash infrastructure/deploy/scripts/backup_sqlite.sh
