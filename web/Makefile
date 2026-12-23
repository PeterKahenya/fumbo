.DEFAULT_GOAL := help

.PHONY: help install lint typecheck test build e2e check

help: ## List the targets
	@grep -E '^[a-z0-9-]+:.*## ' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  %-13s %s\n", $$1, $$2}'

install: ## Install the locked dependencies
	npm ci

lint: ## Lint with ESLint
	npm run lint

typecheck: ## Type-check with TypeScript (strict)
	npm run typecheck

test: ## Run the unit and component tests, failing below 85% coverage of lib/
	npm run test:run

build: ## Build for production
	npm run build

e2e: ## Run the browser tests; needs the end-to-end stack
	npm run test:e2e

check: lint typecheck test build ## Run every check but the browser tests, as CI does
