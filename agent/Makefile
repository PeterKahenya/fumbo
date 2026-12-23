# The tests start their own PostgreSQL 18 with pytest-postgresql, so PostgreSQL 18's
# binaries (pg_ctl) must be on the PATH.

.DEFAULT_GOAL := help

UV := uv run --locked

.PHONY: help install lock-check format format-check lint typecheck test test-slow check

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

# The modules that keep the data store and the network safe need a higher floor.
SAFETY_MODULES := crud/approvals.py,crud/ddl.py,crud/operations.py,crud/previews.py,crud/rollback.py,crud/rollback_plan.py,crud/rows.py,crud/structure.py,schema/operations.py,sources/*.py,sql_guard.py,utils.py

test: ## Run the tests, failing below 85% coverage overall or 95% on the safety modules
	$(UV) pytest -n 4 -m "not slow" --cov
	$(UV) coverage report --include=$(SAFETY_MODULES) --fail-under=95

test-slow: ## Convert real PDFs with docling; downloads docling's models the first time
	$(UV) pytest -m slow

check: lock-check format-check lint typecheck test ## Run every check, as CI does
