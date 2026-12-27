# Handoff State

This file is safe for a public repository. It records nothing private about the platform under test.
Platform-side state is kept outside the repo in `../HANDOFF_PLATFORM_PRIVATE.md`. Read it if it exists. Never commit it.

## 1. Snapshot Metadata

- **Timestamp (UTC):** 2026-12-27
- **Branch:** work from `main`, which tracks `origin`. `feat/platform-v2-audit-fixes` may lag behind it.
- **HEAD:** the latest commit on `origin/main`. Compare the two remotes with `git ls-remote origin` and `git ls-remote github`.
- **Remotes:** `origin` is the maintainer's self-hosted primary (private). `github` is the public mirror and may lag behind. `git push` goes to `origin`. **Never pull from `github`, and push there only after a leak sweep and the maintainer's approval.**
- **Working tree:** no modified tracked files. Left untracked on purpose:

| Path | Why |
|---|---|
| `CHANGES.md` | Older leftover, predates the current suite |
| `orchestrator.Dockerfile`, `patches/` | Older leftovers, not used by `docker-compose.test.yml` |
| `blind-scenario-testing/` | Superseded clone with its own uncommitted changes |

`RELEASE-PREP.md` also sits in the folder, now ignored by git. **It holds secrets. Never open, commit or copy it.**

Stashes: none.

## 2. Executive State

### Completed and verified

- 151 scenarios collect from `scenarios/` (re-run 2026-12-27). README category and sub-category counts match.
- Framework self-tests in `tests/`: `140 passed in 182.06s`, exit status 0 (2026-12-27)
- Scenarios that could pass without proving the behavior were fixed (`AUDIT_AND_PLAN.md` sections 9 and 10).
- Both published ports bind to `127.0.0.1` (`docker-compose.test.yml`).
- Source patches back up to `*.bst-orig` and leave the platform's own `*.bak` files alone (`Makefile`).
- Account lockout is required after repeated wrong passwords (`scenarios/security/test_account_takeover.py`).
- Full live run against the platform's newest unmerged work, mock LLM, 2026-12-27: 148 passed, 3 skipped, 0 failed. Run on an image built the day before with matching application code, not on a fresh build (`AUDIT_AND_PLAN.md` section 12).

### In flight

- **No half-written code.**
- **Unverified:** the full suite has not run against a freshly built image of that platform work.
- **False green:** one of the 148 passes proves nothing on a target without a conversation endpoint (F-41).
- **[PARTIAL]:** `ci/github-actions.yml` creates no `.env` or `gateway-test-config.json`, so `make up` stops at `check-config`. Never run.

## 3. Environment and Verification Baseline

### Bootstrap

```bash
source .venv/bin/activate     # Python 3.12.8, pytest 9.0.2
# New machine:
#   python -m venv .venv && source .venv/bin/activate && pip install -e . && playwright install chromium
```

Services needed for a live run: Docker with Compose, plus a platform source checkout at `PLATFORM_PATH`. The default model backend is the bundled mock LLM, so no model server or API key is needed.

### Results on 2026-12-27

Run on a clean `git archive HEAD` export, so no `.env` was loaded.

| Command | Result |
|---|---|
| `pytest tests/ -p no:cacheprovider -o addopts="--tb=short --strict-markers"` | `140 passed in 182.06s`, exit status 0 (2026-12-27) |
| `pytest scenarios --collect-only -q -p no:cacheprovider -o addopts=` | `151 tests collected` |
| `ruff check --isolated --no-cache .` | `Found 1 error.` Unused `import httpx`, `scenarios/security/test_api_abuse.py:18` |
| `mypy .` | `Found 13 errors in 5 files (checked 60 source files)`: `tests/`, `scripts/demo/`, `mock_llm/server.py` |
| `bash -n ci/run-sweep.sh` | OK |
| `make test` against a live stack | `148 passed, 3 skipped in 190.05s` (2026-12-27). Local report: `reports/live-2026-12-27.xml`, ignored by git |
| `make up` | **Fails on this machine:** `No space left on device` during the orchestrator image build |

### Environment variables (names only)

| Name | Purpose |
|---|---|
| `PLATFORM_PATH` | Platform source, used as the Docker build context |
| `APP_URL`, `GATEWAY_URL` | Targets, default ports 18080 and 18000 |
| `CUI_AUTH_SECRET` | Token signing secret, also used by the expired-token scenario |
| `CUI_GATEWAY_API_KEY` | Shared key. Its SHA-256 goes into `gateway-test-config.json` |
| `CUI_BOOTSTRAP_ADMIN_PASSWORD` | Admin password, 14 or more characters |
| `GEMINI_API_KEY` | Only if the gateway config names Gemini |
| `HEALTH_TIMEOUT_SECONDS`, `UI_TIMEOUT_MS` | Optional waits |

## 4. Known Blockers, Risks and Traps

### Blockers

- **`PLATFORM_PATH` in the local `.env` points to a directory that no longer exists.** `make up` stops with `has no orchestrator/Dockerfile`. A shell value overrides `.env`.
- **Docker is out of disk space and network address ranges** on the maintainer's machine, mostly from earlier test runs. A fresh build fails until something is removed or the limit is raised. Removing anything needs the maintainer.
- Stopped containers from an earlier run may still hold the fixed `dark-factory-*` names. A second stack needs the `container_name` lines removed from a copy.

### Do not touch / watch out

- **Never `git add -A` or `git add .`.** It would pick up the nested clone and old leftovers, and this repository is public. Stage files by name.
- No commit, push or pull request without the maintainer's approval for that action.
- `make down` and `make sweep` run `docker compose down -v`, which deletes the stack's volumes. To keep data use `docker compose -f docker-compose.test.yml stop`.
- Do not run `make up` against a platform tree you care about: it patches `orchestrator/Dockerfile` (and on some versions `pyproject.toml`) during the build. Use a throwaway clone.
- On a platform that already uses `sqlcipher3`, `make up` prints `added gcc` but changes only the `bcrypt` pin.
- Scenarios import no platform code. Keep it that way.
- A skip is not a pass. Do not loosen a verdict to turn a run green.
- Keep platform security findings and local paths out of this repository. `scripts/demo/privacy_scan.py` checks for the latter.

### Open weaknesses

| ID | Where | Problem |
|---|---|---|
| OD-2 | `scenarios/security/test_injection_attacks.py:38` | A reflected `<script>` passes if the body also says "blocked" |
| OD-6 | PII and prompt scenarios | Undecided: should a 502 count as stopped |
| OD-7 | `scenarios/security/test_http_smuggling.py:104` | Can only skip |
| F-38 | `scenarios/security/test_denial_of_service.py:81` | Accepts only 401 or 429, so a 403 or 423 lockout fails |
| F-25 | `scenarios/ui/test_login_ui.py:42` | Does not wait for a late form |
| F-41 | `scenarios/authz/test_idor.py:44` | Passes when the conversation endpoint does not exist |

Full backlog: `AUDIT_AND_PLAN.md` sections 10.5, 11 and 12, and README "Known Limits".

## 5. Ordered Next Actions

### P0

- [ ] **Task 1: stop the random conversation ID scenario passing on a target with no conversation endpoint (F-41).**
  - **Goal:** The scenario skips, with a reason, unless the target can show that it serves conversations. It still fails if a random ID returns data.
  - **Files to edit:** `scenarios/authz/test_idor.py`, and a matching case in `tests/test_scenario_verdicts.py` (reference target: `tests/fake_platform.py`).
  - **Acceptance:** a new self-test against a target without the endpoint sees the scenario skipped, it fails before the fix, and `make selftest` passes.

### P1

- [ ] Once Docker has room, repeat the full live run on a freshly built image (steps below). Compare with 148 passed, 3 skipped.
- [ ] Point the local `.env` `PLATFORM_PATH` at a working platform checkout. Verify: `make patch-deps && make unpatch-deps`, then confirm that checkout is clean.
- [ ] After new commits, update `github` only with the maintainer's approval and a clean leak sweep. Verify: `git ls-remote github`.
- [ ] F-38: accept the same lockout statuses in both scenarios. Verify: `make selftest` with a target answering 423.

### Running the full suite live

Clone the platform into a throwaway folder (branch and commit are in the private note). Ports 18000 and 18080 must be free. From the repository root:

```bash
source .venv/bin/activate
x=$(mktemp -d) && git archive HEAD | tar -x -C "$x"
cp docker-compose.test.yml "$x/" && cd "$x"
sed -i.orig '/container_name:/d' docker-compose.test.yml
cp .env.example .env
cp gateway-test-config.example.json gateway-test-config.json
python3 - <<'PY'
import hashlib, os, pathlib
import envfile
envfile.load_env_file()
p = pathlib.Path("gateway-test-config.json")
digest = hashlib.sha256(os.environ["CUI_GATEWAY_API_KEY"].encode()).hexdigest()
p.write_text(p.read_text().replace("REPLACE_WITH_SHA256_OF_CUI_GATEWAY_API_KEY", digest))
PY
export COMPOSE_PROJECT_NAME=bst-resume PLATFORM_PATH=/path/to/throwaway/platform-clone
make up && make seed && make test
docker compose -f docker-compose.test.yml stop
```

### P2

- [ ] Finish `ci/github-actions.yml` or remove it.
- [ ] Decide OD-2, OD-6, OD-7.
- [ ] Fix F-25 and the unused import.
- [ ] Ask the maintainer what to do with `CHANGES.md`, `orchestrator.Dockerfile`, `patches/` and the nested clone. Delete nothing without approval.

## 6. Cold-Start Prompt for the Next Agent

```text
You are resuming work on this repository, a black-box scenario test suite.

1. Read HANDOFF_STATE.md and README.md in full. If ../HANDOFF_PLATFORM_PRIVATE.md exists, read it too.
2. Verify the baseline before changing anything:
   git status --short && git branch --show-current && git rev-parse HEAD
   source .venv/bin/activate && make selftest
   Report any difference from HANDOFF_STATE.md first.
3. Then carry out Task 1 in section 5, test first.

Rules: never open RELEASE-PREP.md, never run git add -A, never commit, push or open a pull request
without explicit approval, never run make down or make sweep in the repository folder, never delete
untracked files, and keep platform security findings out of this repository.
```
