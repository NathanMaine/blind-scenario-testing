#!/usr/bin/env bash
# =============================================================================
# Full Sweep Runner
# =============================================================================
# Runs the complete test lifecycle: start services, seed data, run tests,
# tear down. Handles cleanup on failure via trap.
#
# Usage:
#   ./ci/run-sweep.sh
#   PLATFORM_PATH=../my-app ./ci/run-sweep.sh
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

cd "$PROJECT_DIR"

cleanup() {
    echo "Tearing down test stack..."
    make down || echo "WARNING: teardown failed; run 'make down' by hand." >&2
}
trap cleanup EXIT

echo "=== Starting digital twin stack ==="
make up

echo "=== Seeding test data ==="
make seed

echo "=== Running scenario tests ==="
make test

echo "=== Sweep complete ==="
