.PHONY: up seed test test-api test-ui down sweep clean help

PLATFORM_PATH ?= $(shell echo $${PLATFORM_PATH:-../your-platform})
COMPOSE := docker compose -f docker-compose.test.yml

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}'

up: ## Start the digital twin stack
	PLATFORM_PATH=$(PLATFORM_PATH) $(COMPOSE) up -d --build
	@echo "Waiting for services to become healthy..."
	@for i in $$(seq 1 30); do \
		if curl -sf http://localhost:18080/health > /dev/null 2>&1; then \
			echo "Services ready."; break; \
		fi; \
		sleep 2; \
	done

seed: ## Seed test users and fixture data
	python fixtures/seed.py

test: ## Run all scenario tests
	pytest scenarios/ -v

test-api: ## Run API tests only (no UI)
	pytest scenarios/ -v --ignore=scenarios/ui

test-ui: ## Run UI tests only
	pytest scenarios/ui/ -v

down: ## Tear down the stack
	PLATFORM_PATH=$(PLATFORM_PATH) $(COMPOSE) down -v

sweep: up seed test down ## Full sweep: up -> seed -> test -> down

clean: ## Remove reports and caches
	rm -rf reports/ __pycache__ .pytest_cache scenarios/__pycache__ scenarios/**/__pycache__
