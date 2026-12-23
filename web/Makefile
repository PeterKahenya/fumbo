.DEFAULT_GOAL := help

# The password that `e2e-stack` makes up for the stack, which the tests sign in with.
E2E_ENV := ../.data/e2e.env

.PHONY: help install lint typecheck test build e2e-stack e2e-down e2e check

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

e2e-stack: e2e-down ## Start an empty end-to-end stack from production images
	mkdir -p -m 777 ../.data/e2e  # the containers write to it as a user of their own
	umask 077 && echo "E2E_PASSWORD=$$(openssl rand -hex 24)" > $(E2E_ENV)
	docker compose --env-file $(E2E_ENV) -f ../compose.e2e.yaml up --build --wait

e2e-down: ## Stop the end-to-end stack and forget all of it
	docker compose -f ../compose.e2e.yaml down --volumes
	rm -rf ../.data/e2e

e2e: ## Run the browser tests; needs a new end-to-end stack each time
	set -a && . $(E2E_ENV) && npm run test:e2e

check: lint typecheck test build ## Run every check but the browser tests, as CI does
