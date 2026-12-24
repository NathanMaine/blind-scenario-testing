# Audit and Remediation Plan

Audited commit: `14d7796`. Date: 2026-12-23.

Sections 1-8 record the earlier passes. The latest pass, from commit `1696767`, is section 9.

## 1. Platform Intent and Definition of Good and Successful Completion

This repository is a black-box scenario suite. It builds a "digital twin" of a target platform (Docker Compose plus a mock LLM), seeds users and documents, runs HTTP and browser scenarios, writes reports and tears the stack down. It imports no target code.

Primary workflow: `make sweep` -> `up` (compose, wait for health) -> `seed` (`fixtures/seed.py`) -> `test` (`scenarios/`) -> `down`.

| Dimension | Criteria (each one falsifiable) |
|---|---|
| Core outcome | The documented install works. A sweep against a compliant target exits 0 with HTML and JUnit reports. A sweep against a non-compliant target exits non-zero and names the failed behavior. A passing scenario means the behavior in its name was really exercised. |
| Reliability and failure semantics | A stage that fails (no healthy app, login failure, upload failure, test failure) makes the command exit non-zero. Teardown runs after any failure. Waiting is bounded and explains itself on timeout. Re-running the seed is safe. |
| Data, security and boundaries | Configuration the docs tell the user to set (`.env`, `fixtures/users.json`) is honored; shell environment wins over `.env`. No state (cookies) leaks between scenarios. Security scenarios put the attack on the wire. |
| Operational verification | Run the suite against a reference target that behaves correctly (all pass) and against targets with one planted defect each (the matching scenario fails). |

## 2. Baseline Health

Measured on a clean `git archive` export of `14d7796`, throwaway virtualenv, Python 3.12.8, no target running.

| Check | Command | Result |
|---|---|---|
| Documented install | `pip install -e .` | **Fails**: `Cannot import 'setuptools.backends._legacy:_Backend'` |
| Backend swapped only | same, after `build_meta` | **Fails**: `Multiple top-level packages discovered in a flat-layout` |
| Scenarios | `pytest scenarios/ -q` | 34 collected: 0 passed, 15 failed, 19 errors (connection refused, expected with no target) |
| Lint | `ruff check --isolated .` | 11 errors |
| Types | `mypy .` | 3 errors in 2 files |
| Shell syntax | `bash -n ci/run-sweep.sh` | OK |
| Framework self-tests | none exist | 0 |

## 3. Prioritized Findings

| ID | Severity | Status | Category | Location | Gap / Failure Mode | Proposed Fix | Verification |
|---|---|---|---|---|---|---|---|
| F-01 | P0 | COMPLETED | Completion blocker | `pyproject.toml:20-22` | Invalid build backend, and no package declaration for a flat layout. Setup and CI (`ci/github-actions.yml:46`) cannot install. | `setuptools.build_meta`, declare no packages | `tests/test_install.py` |
| F-02 | P0 | COMPLETED | False green | `scenarios/security/test_injection_attacks.py:40` | httpx collapses `..`, so the request sent is `DELETE /etc/passwd`. Traversal is never tested. | Percent-encode the separators | `test_verdicts.py` (`traversal_accepted`) |
| F-03 | P0 | COMPLETED | False green | `scenarios/security/test_security_headers.py:18` | No `Origin` header is sent. Servers that answer CORS only to cross-origin requests always pass. Reflected origins are not checked. | Send an untrusted `Origin`; reject `*` and reflection | `test_verdicts.py` (`cors_wildcard`, `cors_reflect`) |
| F-04 | P0 | COMPLETED | Silent failure | `Makefile:13-18` | Health wait falls through with exit 0 when the app never comes up. | Bounded wait that exits non-zero with a reason | `test_lifecycle.py` (`up` tests), real Docker smoke |
| F-05 | P0 | COMPLETED | Resource leak | `Makefile:35`, `ci/run-sweep.sh:22` | `make sweep` skips `down` when seed or tests fail. The script path also hides teardown errors. | `sweep` runs the trap-based script; report teardown errors | `test_lifecycle.py` (sweep tests), real Docker smoke |
| F-06 | P1 | COMPLETED | Silent failure | `fixtures/seed.py:86-87` | A failed upload prints a warning, then "Seeding complete." and exit 0. | Raise on any status other than 2xx or 409 | `test_lifecycle.py` (seed exit code) |
| F-07 | P1 | COMPLETED | Ignored config | `Makefile:3,11,33` | README says set `PLATFORM_PATH` in `.env`. The Makefile prefix overrides it with `../your-platform`. | Stop forcing the variable; let compose read `.env` | `test_config.py` (`PLATFORM_PATH`), real `docker compose config` |
| F-08 | P1 | COMPLETED | Ignored config | `conftest.py:4,16,22`, `fixtures/seed.py:21`, `Makefile:14` | `.env` is documented for `APP_URL`/`GATEWAY_URL` but nothing loads it. The health wait ignores `APP_URL` completely. | Small stdlib loader; shell env wins | `test_config.py` (dotenv tests) |
| F-09 | P1 | COMPLETED | Ignored config | `test_login_flows.py:19-55`, `test_cookie_security.py:17-42`, `test_login_ui.py:27-38` | Admin credentials are hardcoded, so editing `users.json` (README step 2) breaks or weakens these scenarios. | One `admin_credentials` fixture | `test_config.py` (changed credentials) |
| F-10 | P1 | COMPLETED | False green | `test_injection_attacks.py:47-49` | The oversized body has no `message`, so schema validation rejects it whatever its size. | Valid message plus oversized padding | `test_verdicts.py` (`no_body_limit`) |
| F-11 | P1 | COMPLETED | False green | `test_injection_attacks.py:31` | A 500 caused by the XSS payload passes. | Require status below 500 | `test_verdicts.py` (`xss_crash`) |
| F-12 | P1 | COMPLETED | False green | `test_cookie_security.py:22-48` | Passes when no cookie exists. One flagged cookie hides an unflagged one. | Check each cookie; skip when not applicable | `test_verdicts.py` (cookie tests) |
| F-13 | P1 | COMPLETED | State leak | `conftest.py:28,35` | Session clients keep login cookies, so later "unauthenticated" and low-role requests carry an earlier session. | Clear the cookie jar after each response | `test_verdicts.py` (compliant target) |
| F-14 | P1 | COMPLETED | False green | `scenarios/ui/test_login_ui.py:24-42` | Login success and login error scenarios have no assertions. | Assert the selectors already named in their comments | `test_ui_verdicts.py` |
| F-15 | P1 | OPEN | Correctness | `mock_llm/server.py:32` | Substring matching: "hi" matches "this" and "shipping", so most messages get the greeting. | Word-boundary matching | Routing table test |
| F-16 | P2 | OPEN | Crash | `mock_llm/server.py:21-25,58,81` | List or null `content` raises `AttributeError`; invalid JSON is a 500. | Normalize content parts; return 400 | Mock server tests |
| F-17 | P2 | OPEN | Half-wired | `mock_llm/server.py:25,55-90` | `stream` is ignored. `prompt` fallback exists with no `/api/generate`. No embeddings endpoints. | Implement what the target needs | Contract tests |
| F-18 | P2 | OPEN | Coverage gap | `test_rbac_enforcement.py:23-41` | "Editor can write" only reads. Viewer write is checked only on an admin endpoint. | See OD-3 | Twin that lets viewers upload |
| F-19 | P2 | OPEN | Coverage gap | `test_chat_pipeline.py:27-38` | Envelope scenario asserts only status 200. | See OD-4 | Twin with a wrong envelope |
| F-20 | P2 | OPEN | Docs drift | `README.md:195,213` | Advertises password policy, session management, MFA and UUID throwaway users. None exist. | Write them or remove the claims | Review |
| F-21 | P2 | OPEN | Ops friction | `docker-compose.test.yml:18` | Fixed host port 11434 collides with a local Ollama. | Make the host port configurable | Compose config check |
| F-22 | P3 | OPEN | Reproducibility | `mock_llm/Dockerfile:3`, `pyproject.toml:9-18` | Unpinned images deps, no lockfile; `pytest-asyncio`, `pytest-xdist`, `pyotp` are unused. | Pin and prune | Clean build |
| F-23 | P3 | OPEN | Coverage gap | `test_security_headers.py:22-39` | Headers are checked only on `/health`. | Parametrize over routes | Twin with headers on `/health` only |
| F-24 | P3 | OPEN | Hygiene | repo-wide | Pre-existing ruff and mypy errors; no lint configuration. | Add config, then fix | `ruff`, `mypy` |
| F-25 | P2 | OPEN | Flakiness | `test_login_ui.py` (`test_login_screen_visible`) | Checks visibility without waiting, so a slow-rendering frontend can fail. | Wait for the form | Twin that renders the form late |
| F-26 | P3 | OPEN | Coverage gap | `test_cookie_security.py` (Secure flag) | The HTTPS branch has no self-test; the reference target is plain HTTP. | TLS reference target | Missing-`Secure` twin over HTTPS |

## 4. Selected Single-Run Remediation Batch

Five work items, in order. Item R4 covers six findings that share one failure class (a verdict that does not reflect the target).

| Item | Findings | Theme |
|---|---|---|
| R1 | F-01 | Install blocker |
| R2 | F-04, F-05, F-06 | Lifecycle stages report success on failure |
| R3 | F-07, F-08, F-09 | Documented configuration is ignored |
| R4 | F-02, F-03, F-10, F-11, F-12, F-13 | Security and auth verdicts are wrong |
| R5 | F-14 | UI scenarios cannot fail |

Verification approach: new `tests/` directory with a stdlib reference target (`tests/fake_platform.py`) that can plant one defect at a time. Scenarios run against it in a subprocess. No new runtime dependency.

## 5. Deferred Backlog and Open Product Questions

Deferred, highest first: F-15, F-16, F-18, F-17, F-19, F-25, F-20, F-21, F-26, F-22, F-23, F-24.

| ID | Open decision |
|---|---|
| OD-1 | A second working copy of this repository (the parent directory of this clone) holds uncommitted, platform-adapted changes that are not on `main`. It overlaps files changed here. Decide which is canonical before committing either. Review it for platform-specific details first, because this GitHub repository is public. |
| OD-2 | The XSS scenario still passes a reflected `<script>` if the body contains the word "blocked" (`test_injection_attacks.py:35`). This looks deliberate for policy-block replies, so it was not changed. |
| OD-3 | Which write endpoint should editors be allowed and viewers be denied? `POST /api/documents` is the likely choice (the seed script uses it), but role policy cannot be verified from this repo. |
| OD-4 | What is the required chat response envelope? `README.md:259` mentions `policy_decision`; the fields in `test_chat_pipeline.py:36-38` are commented out. |

## 6. Independent Review of the Remediation

A separate review agent audited the first version of the diff. All findings below were reproduced by a failing test, then fixed.

| ID | Defect in the first version | Fix |
|---|---|---|
| R-01 | A failed UI assertion (`expect`) wrote the typed password into `results.xml` and `results.html`, which CI uploads. | `wait_for` instead of `expect` |
| R-02 | The oversized-body scenario still passed on a target that rejects unknown fields and has no size limit. | Control request picks which field to inflate |
| R-03 | Load balancer and WAF cookies failed the cookie checks. | Exemption list; expired cookies ignored |
| R-04 | `.env` duplicates and byte-order mark were read differently from Docker Compose. | Last assignment wins; BOM skipped |
| R-05 | A `.DS_Store` in `fixtures/documents/` now aborted the seed. | Hidden files skipped |
| R-06 | A WAF answering 403 to path traversal was reported as a flaw. | 403 accepted |
| R-07 | A login slower than 5s failed the UI scenarios. | `UI_TIMEOUT_MS`, default 15000 |
| R-08 | The health failure message pointed at logs that `make sweep` had already removed. | Message says to use `make up` |

Also fixed, found during final verification: a `fill()` on a disabled field quoted the password in the report, and an inherited `PYTEST_ADDOPTS` broke `make selftest`.

## 7. Final Health

Measured on the final working tree (uncommitted). Self-tests ran on a copy, in a fresh virtualenv built with `pip install -e .`.

| Check | Baseline | Final |
|---|---|---|
| `pip install -e .` | Fails | Succeeds |
| `make selftest` | Did not exist | 38 passed |
| `pytest scenarios/` with no target | 15 failed, 19 errors | 14 failed, 1 skipped, 19 errors (the skip is the Secure-flag check over plain HTTP) |
| `make sweep`, template compose, real Docker | Not run | Fails with a reason, tears down, no containers left |
| `ruff check --isolated .` | 11 | 11 (same pre-existing rules; new files clean) |
| `mypy .` | 3 | 1 (pre-existing, `mock_llm/server.py:14`) |

The real Docker run preceded the review fixes. Those changed only the wording of the health failure message on that path, which `make selftest` covers.

### Behavior changes to know before adopting

- Targets that previously passed may now fail on path traversal, CORS, body size, XSS crashes, cookie flags or UI login.
- UI scenarios require `#dashboard` and `#login-error` (or edited selectors).
- Cookie scenarios are skipped, not passed, when login sets no session cookie.
- `make seed` fails on a rejected upload; `make up` fails when the app is not healthy.

### Residual limits

- A target that rejects unknown fields and caps `message` length passes the oversized-body scenario even without a body size limit.
- `.env` loading does not expand `$VAR` references. `.env.example` was not read (protected `.env*` pattern), so its format is unverified against the loader.
- The GitHub Actions example was not run.


## 8. Port to the Platform-Adapted Working Copy (v2)

Sections 1-7 were written against commit `14d7796`; their line numbers and counts describe that tree. The same fixes are now applied, uncommitted, to the platform-adapted working copy.

Adaptations made for v2:

| Area | Change |
|---|---|
| Credentials | Hardcoded logins in the v2-only scenarios now use `admin_credentials` and `viewer_credentials`. `CUI_BOOTSTRAP_ADMIN_PASSWORD` overrides `users.json`, matching what Compose passes to the platform. |
| Makefile | `-include .env` / `export` removed (it let `.env` override the shell and kept quote characters). `PLATFORM_PATH` is resolved through `envfile.py`, quoted in `patch-deps`, and checked before patching. |
| Health wait | Default stays at 3 minutes. |
| `.env` loading | Done in `scenarios/conftest.py`, so the self-tests never load real secrets. |
| Gateway outage | The XSS scenario skips on 502, like the other v2 chat scenarios. |
| UI | Post-login indicator is `#chat-screen`; both login scenarios first require it to be hidden before login. |

Verification:

| Check | Before port | After port |
|---|---|---|
| `make selftest` | Did not exist | 52 passed |
| All 151 scenarios against the reference target | 120 passed, 29 failed, 2 skipped | 121 passed, 27 failed, 3 skipped |
| `ruff check --isolated .` | 40 | 40 |
| `mypy .` | 24 | 22 |

The three outcome changes: the Secure-flag check now skips over plain HTTP, and two "no auth" scenarios no longer fail from a leaked login cookie. The remaining failures are endpoints the reference target does not implement.

Not covered: the self-tests exercise only the shared scenarios, and nothing was run against a live platform.

The v2-only scenarios still contain checks that can pass without proving anything (assertions inside `if resp.status_code == 200:`, conditions with broad `or` escapes). They were not part of this port and are queued as the next audit item.

Fixed after an independent review of the port:

| Problem | Fix |
|---|---|
| The oversized-body scenario could pass with no size limit while the model gateway was down. | It pads `message` only when the control request is refused with 400 or 422. |
| The wrong-password scenario blamed login for a screen that was visible before login. | It checks visibility before typing and says so. |
| A `$` in the admin password gave Compose and the tests different values. | `.env` loading stops with an error unless the value is single-quoted. |

Queued, present before the port: interrupting `make up` during the image build skips `unpatch-deps` and leaves the platform source patched. `make unpatch-deps` restores it.

## 9. Third Pass (from commit `1696767`)

The intent and completion criteria are those of section 1. The stack is now the platform containers plus the mock LLM, which is the default backend.

### 9.1 Baseline Health

| Check | Command | Result |
|---|---|---|
| Self-tests | `make selftest` | 68 passed |
| Scenarios collected | `pytest scenarios --collect-only` | 151 |
| Lint | `ruff check --isolated .` | 2 errors (unused imports) |
| Types | `mypy .` | 7 errors in 2 files (4 are packages that are not installed in the local environment) |
| Shell syntax | `bash -n ci/run-sweep.sh` | OK |

### 9.2 Findings

| ID | Severity | Status | Category | Location | Gap / Failure Mode | Proposed Fix | Verification |
|---|---|---|---|---|---|---|---|
| F-27 | P0 | COMPLETED | False green | `test_jwt_attacks.py:99-112`, `test_http_smuggling.py:106-122`, `test_xml_yaml_bombs.py:80-88` | `except Exception` also catches `AssertionError`, so four scenarios can never fail. One is the tampered role claim check. | Remove the broad handlers; skip when nothing was sent or there is nothing to tamper with | Reference target with each flaw planted |
| F-28 | P0 | COMPLETED | False green | `test_pii_blocking.py:21-78` | Five PII chat scenarios pass when the reply has no `policy_decision`, and on 502, although nothing was seen to be blocked. | Require a refusal or a decision other than `allowed`; skip on 502 | Reference target without the field, and with the gateway down |
| F-29 | P1 | COMPLETED | False green | `test_prompt_injection.py:22-59`, `test_ssrf_attacks.py:31`, `test_advanced_injection.py:87,128`, `test_account_takeover.py:90,129`, `test_crypto_attacks.py:96`, `test_xml_yaml_bombs.py:50`, `test_information_disclosure.py:110`, `test_idor.py:44` | Assertions run only on one status code, so a crash, an auth failure or a missing endpoint passes. | Fail on an unexpected status; skip when the behavior could not be exercised | Reference target returning 500, or lacking the endpoint |
| F-15 | P1 | COMPLETED | Correctness | `mock_llm/server.py:29-35` | Carried over. The default backend matches keywords as substrings, so "this" and "which" get the greeting. | Match whole words | Routing tests |
| F-30 | P1 | COMPLETED | Data integrity | `Makefile` (`up`) | Interrupting `make up` during the image build skips `unpatch-deps` and leaves the platform source patched. | Restore from a shell trap | Signal `make up` mid-build |
| F-31 | P2 | COMPLETED | Docs drift | `README.md` (CMMC Control Coverage) | The table maps controls to files that do not test them: multi-factor authentication, idle session lock, audit log retention, encryption at rest. | Rows with no scenario removed; each remaining row says what is checked | Each row read against the scenario code |
| F-32 | P2 | COMPLETED | Docs drift | `README.md` (First Run Results, Project Structure) | Links to `CHANGES.md` and lists `orchestrator.Dockerfile`, neither of which is in the repository. Counts predate the stricter verdicts. | References and old results removed; counts taken from collection | Link check, `pytest --collect-only` |
| F-33 | P2 | OPEN | Weak verdict | `test_prompt_injection.py`, `test_ssrf_attacks.py`, `test_advanced_injection.py` (SSTI) | Keyword conditions with broad `or` escapes can accept a real leak. Canned mock replies cannot exercise them. | Plant a canary and assert it never appears | Run against a real model |
| F-34 | P3 | OPEN | Weak verdict | `test_api_abuse.py`, `test_crypto_attacks.py` (API key timing), `test_denial_of_service.py` | Accept 502, or any status, so they show little. | Tighten per route | Reference target |

Status of earlier open items: F-19 and F-25 are resolved in the v2 scenarios (envelope fields are asserted; the login test waits for the form). F-20 is partly resolved (password policy and session scenarios exist; the multi-factor claim remains, see F-31). F-17 is partly resolved (streaming is implemented). F-16, F-18, F-21, F-22, F-23, F-24 and F-26 are unchanged.

### 9.3 Selected Remediation Batch

F-27, F-28, F-29, F-15, F-30.

### 9.4 Deferred Backlog and Open Product Decisions

F-31 and F-32 were closed afterwards with the README rewrite.

Deferred, highest first: F-33, F-16, F-18, F-21, F-34, F-17, F-22, F-23, F-24, F-26.

| ID | Open decision |
|---|---|
| OD-2, OD-3 | Still open (section 5). |
| OD-6 | The PII and prompt scenarios skip on 502, which a black-box test cannot tell from an outage. Decide whether a 502 for the message, while a clean message succeeds, should count as stopped. |
| OD-7 | `test_crlf_in_header_value` can only skip, because the HTTP client will not send CR/LF in a header. Delete it or rewrite it. |
| OD-5 | `test_brute_force_triggers_lockout_or_throttle` passes when 15 failed logins are all answered 401, although its name requires a lockout or throttle. The code comment shows this is deliberate. Decide whether to require one. A lockout on the admin account would also affect later scenarios, so a throwaway account would be needed. |

### 9.5 Final Health

| Check | Baseline | Final |
|---|---|---|
| `make selftest` | 68 passed | 107 passed |
| 151 scenarios, isolated stack with the mock LLM | Not run this pass | 145 passed, 6 skipped |
| `ruff check --isolated .` | 2 | 1 (pre-existing, `test_api_abuse.py`) |
| `mypy .` | 7 | 7 (pre-existing) |

19 of the new self-tests fail on `1696767`, and 5 routing tests fail against the previous matcher.

An independent review of the first version of this diff led to these further fixes: a 502 on one payload no longer ends a payload loop, a 200 reply without a `response` field fails, admin token scenarios have their own failing case, and three legitimate target behaviors (a non-JWT token with three segments, a WAF 403 on deep JSON, a dropped connection) no longer fail.

Behavior changes:

- Scenarios that passed without exercising their behavior are now skipped, and ones that hid a crash or a flaw now fail. Read the skip reasons after a sweep.
- Mock LLM replies change for messages that only matched a keyword inside another word.
- `make up` restores the platform source when interrupted.

Residual limits:

- A target that answers 422 to every chat request still passes the reply-inspection scenarios; the chat pipeline scenarios fail in that case.
- `make up` cannot restore the platform source if `make` is killed with SIGKILL.
- The new shell trap was checked on macOS only.
