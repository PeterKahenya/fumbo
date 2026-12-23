# The tests start their own PostgreSQL 18 with pytest-postgresql, so PostgreSQL 18's
# binaries (pg_ctl) must be on the PATH. They also need the Compose `redis`.

.DEFAULT_GOAL := help

UV := uv run --locked

# What keeps people out of what isn't theirs.
SAFETY_MODULES := dependencies.py,security.py,utils/attempts.py,utils/files.py,crud/users.py,crud/access.py,crud/dashboards.py,sql_guard.py,utils/query_builder.py,utils/sql_queries.py,utils/reader.py

.PHONY: help install lock-check format format-check lint typecheck test evals check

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

test: ## Run the tests, failing below 85% coverage, or 95% for the safety modules
	$(UV) pytest -n auto --cov
	$(UV) coverage report --include=$(SAFETY_MODULES) --fail-under=95

evals: ## Ask a real model the sample questions; needs the seed world and an API key
	$(UV) python -m evals.run

check: lock-check format-check lint typecheck test ## Run every check, as CI does
