.PHONY: up seed test test-api test-ui down sweep clean help patch-deps unpatch-deps

# Load .env if present
-include .env
export

PLATFORM_PATH ?= $(shell echo $${PLATFORM_PATH:-../cmmc-expert-platform-v3})
COMPOSE := docker compose -f docker-compose.test.yml

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

patch-deps: ## Patch platform deps for ARM64 build compatibility
	@if grep -q 'sqlcipher3-binary' $(PLATFORM_PATH)/orchestrator/pyproject.toml; then \
		cp $(PLATFORM_PATH)/orchestrator/pyproject.toml $(PLATFORM_PATH)/orchestrator/pyproject.toml.bak; \
		sed -i.tmp 's/sqlcipher3-binary/sqlcipher3/' $(PLATFORM_PATH)/orchestrator/pyproject.toml; \
		rm -f $(PLATFORM_PATH)/orchestrator/pyproject.toml.tmp; \
		echo "Patched sqlcipher3-binary → sqlcipher3 (ARM64 compat)"; \
	fi
	@if ! grep -q 'gcc' $(PLATFORM_PATH)/orchestrator/Dockerfile; then \
		cp $(PLATFORM_PATH)/orchestrator/Dockerfile $(PLATFORM_PATH)/orchestrator/Dockerfile.bak; \
		sed -i.tmp 's/libsqlcipher-dev/libsqlcipher-dev gcc/' $(PLATFORM_PATH)/orchestrator/Dockerfile; \
		rm -f $(PLATFORM_PATH)/orchestrator/Dockerfile.tmp; \
		echo "Patched Dockerfile: added gcc for sqlcipher3 source build"; \
	fi
	@if ! grep -q 'bcrypt' $(PLATFORM_PATH)/orchestrator/Dockerfile; then \
		if [ ! -f $(PLATFORM_PATH)/orchestrator/Dockerfile.bak ]; then \
			cp $(PLATFORM_PATH)/orchestrator/Dockerfile $(PLATFORM_PATH)/orchestrator/Dockerfile.bak; \
		fi; \
		sed -i.tmp 's|python -m spacy download en_core_web_lg|python -m spacy download en_core_web_lg \&\& pip install --no-cache-dir "bcrypt==4.0.1"|' $(PLATFORM_PATH)/orchestrator/Dockerfile; \
		rm -f $(PLATFORM_PATH)/orchestrator/Dockerfile.tmp; \
		echo "Patched Dockerfile: pinned bcrypt==4.0.1 (passlib compat)"; \
	fi

unpatch-deps: ## Restore original platform deps
	@if [ -f $(PLATFORM_PATH)/orchestrator/pyproject.toml.bak ]; then \
		mv $(PLATFORM_PATH)/orchestrator/pyproject.toml.bak $(PLATFORM_PATH)/orchestrator/pyproject.toml; \
		echo "Restored pyproject.toml"; \
	fi
	@if [ -f $(PLATFORM_PATH)/orchestrator/Dockerfile.bak ]; then \
		mv $(PLATFORM_PATH)/orchestrator/Dockerfile.bak $(PLATFORM_PATH)/orchestrator/Dockerfile; \
		echo "Restored Dockerfile"; \
	fi

up: patch-deps ## Start the digital twin stack
	PLATFORM_PATH=$(PLATFORM_PATH) $(COMPOSE) up -d --build || ($(MAKE) unpatch-deps && exit 1)
	$(MAKE) unpatch-deps
	@echo "Waiting for services to become healthy..."
	@for i in $$(seq 1 60); do \
		if curl -sf http://localhost:18080/health > /dev/null 2>&1; then \
			echo "Services ready."; break; \
		fi; \
		if [ $$i -eq 60 ]; then echo "Timeout waiting for services"; exit 1; fi; \
		sleep 3; \
	done

seed: ## Seed test users and fixture data
	python fixtures/seed.py

test: ## Run all scenario tests
	pytest scenarios/ -v --timeout=120

test-api: ## Run API tests only (no UI)
	pytest scenarios/ -v --ignore=scenarios/ui --timeout=120

test-ui: ## Run UI tests only
	pytest scenarios/ui/ -v --timeout=120

down: ## Tear down the stack
	PLATFORM_PATH=$(PLATFORM_PATH) $(COMPOSE) down -v

sweep: up seed test down ## Full sweep: up -> seed -> test -> down

clean: unpatch-deps ## Remove reports, caches, and restore patches
	rm -rf reports/ __pycache__ .pytest_cache scenarios/__pycache__ scenarios/**/__pycache__

logs: ## Show container logs
	$(COMPOSE) logs -f
