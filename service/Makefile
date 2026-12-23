# The tests start their own PostgreSQL 18 with pytest-postgresql, so PostgreSQL 18's
# binaries (pg_ctl) must be on the PATH. They also need the Compose `redis`.

.DEFAULT_GOAL := help

UV := uv run --locked

.PHONY: help install lock-check format format-check lint typecheck test check

help: ## List the targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  %-13s %s\n", $$1, $$2}'

install: ## Install the locked dependencies, dev tools included
	uv sync --locked

lock-check: ## Fail if uv.lock is out of date with pyproject.toml
	uv lock --check

format: ## Format the code and apply safe lint fixes
	$(UV) ruff format .
	$(UV) ruff check --fix .

format-check: ## Fail if any file is not formatted
	$(UV) ruff format --check .

lint: ## Lint with ruff
	$(UV) ruff check .

typecheck: ## Type-check with mypy (strict)
	$(UV) mypy .

test: ## Run the tests, failing below 85% coverage
	$(UV) pytest -n 4 --cov

check: lock-check format-check lint typecheck test ## Run every check, as CI does
