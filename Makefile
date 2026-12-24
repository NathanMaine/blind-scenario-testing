.PHONY: check-config up seed test test-api test-ui down sweep selftest clean help patch-deps unpatch-deps

# Shell and command-line values win over .env. Compose, the seed script and the
# tests read .env themselves; only PLATFORM_PATH is needed by make.
PLATFORM_PATH ?= $(shell python3 -c 'import os, envfile; envfile.load_env_file(); print(os.path.expandvars(os.path.expanduser(os.environ.get("PLATFORM_PATH", "../cmmc-expert-platform-v3"))))')
export PLATFORM_PATH
COMPOSE := docker compose -f docker-compose.test.yml

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

# The backup and scratch names are this repo's own, so that the platform's
# *.bak and *.tmp files are never read, overwritten or removed.
patch-deps: ## Patch platform deps for ARM64 build compatibility
	@test -f "$$PLATFORM_PATH/orchestrator/Dockerfile" || \
		{ echo "ERROR: PLATFORM_PATH ($$PLATFORM_PATH) has no orchestrator/Dockerfile. Set it in .env." >&2; exit 1; }
	@if grep -q 'sqlcipher3-binary' "$$PLATFORM_PATH/orchestrator/pyproject.toml"; then \
		cp "$$PLATFORM_PATH/orchestrator/pyproject.toml" "$$PLATFORM_PATH/orchestrator/pyproject.toml.bst-orig"; \
		sed -i.bst-tmp 's/sqlcipher3-binary/sqlcipher3/' "$$PLATFORM_PATH/orchestrator/pyproject.toml"; \
		rm -f "$$PLATFORM_PATH/orchestrator/pyproject.toml.bst-tmp"; \
		echo "Patched sqlcipher3-binary → sqlcipher3 (ARM64 compat)"; \
	fi
	@if ! grep -q 'gcc' "$$PLATFORM_PATH/orchestrator/Dockerfile"; then \
		cp "$$PLATFORM_PATH/orchestrator/Dockerfile" "$$PLATFORM_PATH/orchestrator/Dockerfile.bst-orig"; \
		sed -i.bst-tmp 's/libsqlcipher-dev/libsqlcipher-dev gcc/' "$$PLATFORM_PATH/orchestrator/Dockerfile"; \
		rm -f "$$PLATFORM_PATH/orchestrator/Dockerfile.bst-tmp"; \
		echo "Patched Dockerfile: added gcc for sqlcipher3 source build"; \
	fi
	@if ! grep -q 'bcrypt' "$$PLATFORM_PATH/orchestrator/Dockerfile"; then \
		if [ ! -f "$$PLATFORM_PATH/orchestrator/Dockerfile.bst-orig" ]; then \
			cp "$$PLATFORM_PATH/orchestrator/Dockerfile" "$$PLATFORM_PATH/orchestrator/Dockerfile.bst-orig"; \
		fi; \
		sed -i.bst-tmp 's|python -m spacy download en_core_web_lg|python -m spacy download en_core_web_lg \&\& pip install --no-cache-dir "bcrypt==4.0.1"|' "$$PLATFORM_PATH/orchestrator/Dockerfile"; \
		rm -f "$$PLATFORM_PATH/orchestrator/Dockerfile.bst-tmp"; \
		echo "Patched Dockerfile: pinned bcrypt==4.0.1 (passlib compat)"; \
	fi

unpatch-deps: ## Restore original platform deps
	@if [ -f "$$PLATFORM_PATH/orchestrator/pyproject.toml.bst-orig" ]; then \
		mv "$$PLATFORM_PATH/orchestrator/pyproject.toml.bst-orig" "$$PLATFORM_PATH/orchestrator/pyproject.toml"; \
		echo "Restored pyproject.toml"; \
	fi
	@if [ -f "$$PLATFORM_PATH/orchestrator/Dockerfile.bst-orig" ]; then \
		mv "$$PLATFORM_PATH/orchestrator/Dockerfile.bst-orig" "$$PLATFORM_PATH/orchestrator/Dockerfile"; \
		echo "Restored Dockerfile"; \
	fi

check-config: ## Fail early if the gateway config is missing or unfilled
	@test -f gateway-test-config.json || \
		{ echo "ERROR: gateway-test-config.json is missing. See Setup in README.md." >&2; exit 1; }
	@! grep -q REPLACE_WITH gateway-test-config.json || \
		{ echo "ERROR: gateway-test-config.json still holds the placeholder. See Setup in README.md." >&2; exit 1; }

# The trap restores the platform source however the build ends, Ctrl-C included.
up: check-config patch-deps ## Start the digital twin stack
	@trap '$(MAKE) unpatch-deps || exit 1' EXIT; trap 'exit 130' INT TERM HUP; \
		echo "$(COMPOSE) up -d --build"; $(COMPOSE) up -d --build
	@echo "Waiting for services to become healthy..."
	@python fixtures/wait_for_health.py

seed: ## Seed test users and fixture data
	python fixtures/seed.py

test: ## Run all scenario tests
	pytest scenarios/ -v --timeout=120

test-api: ## Run API tests only (no UI)
	pytest scenarios/ -v --ignore=scenarios/ui --timeout=120

test-ui: ## Run UI tests only
	pytest scenarios/ui/ -v --timeout=120

down: ## Tear down the stack
	$(COMPOSE) down -v

sweep: ## Full sweep: up -> seed -> test -> down (tears down on failure too)
	@./ci/run-sweep.sh

selftest: ## Test the framework itself against a built-in reference target
	pytest tests/ -o addopts="--tb=short --strict-markers"

clean: unpatch-deps ## Remove reports, caches, and restore patches
	rm -rf reports/ __pycache__ .pytest_cache scenarios/__pycache__ scenarios/**/__pycache__

logs: ## Show container logs
	$(COMPOSE) logs -f
