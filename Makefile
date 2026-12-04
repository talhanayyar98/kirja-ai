# Developer commands for Kirje. Run `make help` to list them.
# Needs uv, npm and docker on PATH.

BACKEND := backend
FRONTEND := frontend

.PHONY: help install dev down test lint format gen-types ingest eval

help: ## List the available commands
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*## "}; {printf "  %-10s %s\n", $$1, $$2}'

install: ## Install backend and frontend dependencies from their lockfiles
	cd $(BACKEND) && uv sync --locked
	cd $(FRONTEND) && npm ci

dev: ## Build and start db, backend and frontend with Docker Compose
	docker compose up --build

down: ## Stop the Docker Compose stack (the database volume is kept)
	docker compose down

test: ## Run the backend and frontend tests
	cd $(BACKEND) && uv run pytest
	cd $(FRONTEND) && npm test

lint: ## Lint, format-check and type-check both apps
	cd $(BACKEND) && uv run ruff check . && uv run ruff format --check . && uv run mypy app tests eval
	cd $(FRONTEND) && npm run lint && npm run format:check && npm run typecheck

format: ## Auto-format both apps
	cd $(BACKEND) && uv run ruff format . && uv run ruff check --fix .
	cd $(FRONTEND) && npm run format

gen-types: ## Regenerate frontend/src/lib/api-types.ts from the backend's OpenAPI schema (needs backend/.env)
	cd $(BACKEND) && uv run python -m app.openapi_export openapi.json
	cd $(FRONTEND) && npm run gen-types

ingest: ## Fetch the pages in sources.yaml and fill the knowledge base (needs the db running)
	cd $(BACKEND) && HF_HUB_DISABLE_TELEMETRY=1 uv run python -m app.knowledge.ingest

eval: ## Evaluate the app and write a report (about 100 paid LLM calls; ARGS=--skip-llm for none)
	cd $(BACKEND) && HF_HUB_DISABLE_TELEMETRY=1 uv run python -m eval.run_eval $(ARGS)
