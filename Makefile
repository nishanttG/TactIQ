# TactIQ — common commands. Run `make` or `make help` to list them.
# Every target is a thin wrapper around `uv run ...`, so the same commands work without make.

.DEFAULT_GOAL := help
.PHONY: help setup env lint format typecheck test test-live check status ask text \
        build data features index eval api ui up down clean clean-data

UV := uv run

help: ## List the available commands
	@awk 'BEGIN {FS = ":.*## "} /^[a-zA-Z_-]+:.*## / {printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

# --- Setup -------------------------------------------------------------------

setup: ## Install Python 3.12, all dependencies and the git hooks
	uv sync
	$(UV) pre-commit install

env: ## Create .env from .env.example (fill in the keys afterwards)
	@test -f .env && echo ".env already exists; not overwriting" || cp .env.example .env

# --- Quality -----------------------------------------------------------------

lint: ## Lint with ruff
	$(UV) ruff check

format: ## Format code with ruff
	$(UV) ruff format
	$(UV) ruff check --fix

typecheck: ## Type-check src/ with mypy
	$(UV) mypy

test: ## Run unit tests (network tests skipped)
	$(UV) pytest

test-live: ## Run network tests only
	$(UV) pytest -m live

check: lint typecheck test ## Lint, type-check and test (same as CI)
	$(UV) ruff format --check

# --- Knowledge build (offline) ----------------------------------------------
# `make build` runs the whole offline pipeline: sources -> parquet -> features -> blog index.

build: data features index ## Build everything: data, features and the blog index

data: ## Fetch sources, clean, match players, quality-check
	$(UV) tactiq-ingest run

features: ## Compute per-90s, percentiles and similar players
	$(UV) tactiq-features build

index: ## Chunk, tag and embed fetched articles into the search index
	$(UV) tactiq-ingest index

text: ## Fetch public articles (resumable; long). Example: make text ARGS="--limit 100"
	$(UV) tactiq-ingest text $(ARGS)

ask: ## Ask a question:  make ask Q="Haaland vs Mbappe 2024-25"
	$(UV) tactiq ask "$(Q)"

status: ## Show configured leagues, seasons and sources
	$(UV) tactiq-ingest status

# --- Evaluate and serve -----------------------------------------------------

eval: ## Run the 40-question evaluation (scores to eval/results and Langfuse). ARGS="--ids s01,c01"
	$(UV) tactiq-eval run $(ARGS)

api: ## Start the API on http://localhost:8000 (docs at /docs)
	$(UV) uvicorn tactiq.api.app:app --port 8000 --reload --reload-dir src

ui: ## Start the UI on http://localhost:8501 (needs `make api` running)
	$(UV) streamlit run src/tactiq/ui/streamlit_app.py --server.port 8501

up: ## Build and start API + UI with Docker Compose (needs data built: `make build`)
	docker compose up --build

down: ## Stop the Docker Compose services
	docker compose down

# --- Cleanup ----------------------------------------------------------------

clean: ## Remove tool caches
	rm -rf .pytest_cache .mypy_cache .ruff_cache
	find . -type d -name __pycache__ -not -path './.venv/*' -exec rm -rf {} +

clean-data: ## Delete processed data, features and the index (keeps the raw download cache)
	rm -rf data/processed data/features data/reports db/chroma
