# Blind Scenario Testing Framework

**151 black-box behavioral scenarios** for live API systems. The scenarios speak HTTP and drive a browser; they import no platform code. A failing scenario names a behavior your platform did not show, and one that could not be exercised is meant to be reported as skipped, not passed (see [Known Limits](#known-limits) for where that does not yet hold).

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

![Demo: scenarios run against the built-in reference target and the mock LLM](docs/demo/gifs/01-hero-walkthrough.gif)

*Real commands and their output, recorded against the built-in reference target and the mock LLM. No platform or Docker stack is involved, and the source patches run on a made-up two-file platform folder. [Full-resolution video (MP4)](docs/demo/videos/walkthrough.mp4).*

## What Is Blind Scenario Testing?

Traditional testing verifies code from the inside. Blind scenario testing verifies **behavior from the outside**. This test suite:

- Lives in a **separate repository** from the platform it tests
- Treats the platform as a **black box** and asserts only on observable HTTP and browser behavior
- Runs against a **digital twin**: a Docker Compose stack built from your platform's source
- Uses a **mock LLM** with canned replies by default, or Gemini or another OpenAI-compatible server if you configure one

The scenarios do not read your source. The lifecycle does: `make up` builds containers from it and temporarily patches two files in it (see [Docker Compatibility Patches](#docker-compatibility-patches)).

## Why?

| Problem | How blind testing solves it |
|---------|----------------------------|
| Tests coupled to implementation | Scenarios only know HTTP endpoints, status codes, response bodies and page selectors |
| Security regressions slip through | 105 security scenarios, from injection and JWT forgery to upload abuse |
| Auth and RBAC changes break silently | Role-based scenarios for viewer, analyst and admin |
| PII gets past the policy engine | Chat messages with SSN, credit card, phone and email values, and a document with an SSN |
| LLM costs during testing | Mock LLM by default |

## What's New

Changes in this change set:

- **Forged and expired tokens are really tried.** Forgeries also carry the claims of a token the target issued, and the expiry scenario signs one with your `CUI_AUTH_SECRET`.
- **Role scenarios write.** A viewer's upload must be refused and an analyst's must succeed.
- **A chat reply can no longer leak a credential and pass.** Where a scenario inspects a reply, quoting a setup password or key, or holding a password hash, fails it, and the failure message does not repeat the value.
- **The test stack listens on `127.0.0.1` only.**
- **The source patches leave your own `*.bak` and `*.tmp` files alone.**

![Planted flaws turn the matching scenarios red: injection and header defects, PII, forged and expired tokens, viewer uploads and quoted passwords](docs/demo/gifs/02-planted-flaws.gif)

Earlier in v2:

- **Scenarios that could not fail now can.** Four caught their own assertion errors in a broad `except`, including the tampered JWT role claim check.
- **PII blocking has to be observed.** A chat scenario passes only if the message is refused or the reply says it was not allowed. On a 502 it is skipped.
- **Unexpected statuses no longer pass.** Reply-inspection and token scenarios that asserted only on one status code now fail on a crash and skip when there was nothing to check.
- **The mock LLM matches whole words.** "Which" and "this" no longer get the greeting reply.
- **`make up` restores your platform source when interrupted**, not only when the build ends (checked on macOS).

## Walkthrough

The reference target in [`tests/fake_platform.py`](tests/fake_platform.py) is a small HTTP server that behaves correctly until a named defect is switched on. That makes it possible to watch a scenario pass, then fail on the flaw it claims to catch.

| | |
|---|---|
| ![Step 1: scenario counts and lifecycle guard rails](docs/demo/screenshots/01-overview.png) | **1. Overview.** `pytest` collects 151 scenarios. `make check-config` stops when the gateway config is missing, and the health wait exits non-zero with the URL and the last error when nothing answers. |
| ![Step 2: scenarios passing against a correct target](docs/demo/screenshots/02-compliant-target.png) | **2. A correct target.** The scenarios that fit the reference target pass. The `Secure` cookie flag check is skipped because the target is plain HTTP. |
| ![Step 3: scenarios failing on planted flaws](docs/demo/screenshots/03-planted-flaws.png) | **3. Planted flaws.** Path traversal accepted, a reflected CORS origin, no body size limit, a second cookie without flags and reflected XSS. Each matching scenario fails. |
| ![Step 4: stricter verdicts](docs/demo/screenshots/04-stricter-verdicts.png) | **4. Stricter verdicts.** An unchecked JWT signature, a readable admin conversation and PII let through all fail. With the model gateway answering 502, the PII chat scenarios skip. |
| ![Step 5: forged and expired tokens](docs/demo/screenshots/09-token-checks.png) | **5. Tokens.** Forgeries of a really issued token are refused by a correct target and accepted by one with `alg:none`, weak-key or expiry flaws. Without `CUI_AUTH_SECRET` the expiry scenario skips. |
| ![Step 6: viewer uploads and quoted passwords](docs/demo/screenshots/10-writes-and-leaks.png) | **6. Uploads and leaks.** A viewer who can upload fails the role scenario. The four prompt injection scenarios that read the reply fail when it quotes a setup password. |
| ![Step 7: local-only ports and untouched backup files](docs/demo/screenshots/11-safe-lifecycle.png) | **7. Safe lifecycle.** Both published ports are bound to `127.0.0.1`. Patching and restoring a platform folder leaves its own `Dockerfile.bak` as it was. |
| ![Step 8: browser scenarios](docs/demo/screenshots/05-ui-scenarios.png) | **8. Browser scenarios.** Headless Chromium logs in to the reference page, then again with login and the error message broken. |
| ![Step 9: mock LLM replies](docs/demo/screenshots/06-mock-llm.png) | **9. Mock LLM.** The server in `mock_llm/` answers in the OpenAI format, plain or streamed. A message with no matching keyword gets the fallback reply. |
| ![Step 10: framework self-tests](docs/demo/screenshots/07-selftest.png) | **10. Self-tests.** `make selftest` checks the framework itself. |
| ![The HTML report from the planted-flaws run](docs/demo/screenshots/08-html-report.png) | **Report.** pytest-html output from the scenarios in step 3. A sweep writes `reports/results.html` and `reports/results.xml`. |

## How It Works

### Architecture

```mermaid
flowchart LR
    subgraph host["Your machine"]
        make["Makefile and ci/run-sweep.sh"]
        seed["fixtures/seed.py"]
        tests["pytest: scenarios/"]
        reports["reports/ (HTML and JUnit)"]
    end
    source[("Platform source at PLATFORM_PATH")]
    subgraph twin["Docker Compose test stack"]
        orch["orchestrator: your platform, 127.0.0.1:18080"]
        gateway["gateway: your platform, 127.0.0.1:18000"]
        mock["mock-llm: canned replies, internal only"]
    end
    hosted["Gemini or another OpenAI-compatible server"]

    make -->|"docker compose up and down"| twin
    source -->|"image build"| twin
    seed -->|"create users, upload documents"| orch
    tests -->|"HTTP and browser"| orch
    tests -->|"HTTP"| gateway
    tests --> reports
    orch --> gateway
    gateway -->|"default"| mock
    gateway -.->|"only if configured"| hosted
```

- **Host side.** `make` runs the lifecycle, the seed script creates the test users, and pytest sends requests and writes the reports.
- **Test stack.** The orchestrator is the user-facing API and the gateway is the model-facing one. Both are built from your source. The mock LLM publishes no host port.
- **External boundary.** A hosted model is contacted only if your gateway config names it.

### A full sweep

```mermaid
sequenceDiagram
    participant S as ci/run-sweep.sh
    participant M as make
    participant D as Docker Compose
    participant P as Test stack
    participant T as seed.py and pytest

    S->>M: up
    M->>M: check gateway config, stop if missing or unfilled
    M->>M: patch platform source
    M->>D: up --build
    M->>M: restore platform source (also on failure or Ctrl-C)
    loop until healthy or HEALTH_TIMEOUT_SECONDS
        M->>P: GET /health
    end
    S->>M: seed
    M->>T: run fixtures/seed.py
    T->>P: log in, create users, upload documents
    S->>M: test
    M->>T: run scenarios
    T->>P: HTTP and browser requests
    T-->>S: exit status and reports
    Note over S,D: make sweep runs the script, whose trap runs make down however it ends
    S->>M: down
    M->>D: down -v
```

A stage that fails stops the sweep with a non-zero exit: an unfilled config, an app that never becomes healthy, a rejected login or upload in the seed, or a failed scenario. Teardown still runs.

### How a scenario ends

```mermaid
stateDiagram-v2
    [*] --> Sending
    Sending --> Waiting: 429 (signed in)
    Waiting --> Sending: 2 s, max 30 retries
    Sending --> Judging: response
    Judging --> Passed: expected behavior seen
    Judging --> Failed: flaw or unexpected result
    Judging --> Skipped: behavior not exercised
    Passed --> [*]
    Failed --> [*]
    Skipped --> [*]
```

The retry applies to the `client` fixture only. Requests without credentials are never retried, and `raw_client` returns a 429 as is.

## Quick Start

### Prerequisites

- Python 3.11+
- Docker & Docker Compose
- Your platform's source code (for building the digital twin)
- (Optional) Google AI API key, if you switch the backend to Gemini (Step 5)

### Setup

```bash
# Clone this repo
git clone https://github.com/NathanMaine/blind-scenario-testing.git
cd blind-scenario-testing

# Create virtual environment
python -m venv .venv && source .venv/bin/activate

# Install dependencies
pip install httpx pytest pytest-asyncio pytest-html pytest-timeout pytest-xdist pyotp playwright

# Install Playwright browsers (for UI tests)
playwright install chromium

# Configure environment
cp .env.example .env
# Edit .env:
#   PLATFORM_PATH  → path to your platform source
#   GEMINI_API_KEY → leave empty; the stack uses its mock LLM (see Step 5)
#   CUI_BOOTSTRAP_ADMIN_PASSWORD → 14+ character admin password
#   CUI_GATEWAY_API_KEY → shared key between orchestrator and gateway
#   CUI_AUTH_SECRET → token signing secret, also used by the expired-token scenario

# Configure the gateway. The copy is ignored by git.
cp gateway-test-config.example.json gateway-test-config.json
# Print the SHA-256 of CUI_GATEWAY_API_KEY, then paste it into
# gateway-test-config.json in place of REPLACE_WITH_SHA256_OF_CUI_GATEWAY_API_KEY
python3 -c 'import envfile, hashlib, os; envfile.load_env_file(); print(hashlib.sha256(os.environ["CUI_GATEWAY_API_KEY"].encode()).hexdigest())'
```

`make up` stops if that file is missing or still holds the placeholder. If you ran
`docker compose up` without it, Docker created an empty folder with that name:
remove the folder before copying the example.

`.env` is read by Docker Compose, `make`, the seed script, the health wait and
the scenarios. Variables already set in your shell take precedence.
`CUI_BOOTSTRAP_ADMIN_PASSWORD`, when set, overrides the admin password in
`fixtures/users.json` for both the platform and the tests.
If that password contains `$`, wrap it in single quotes: Docker Compose expands
`$` in other values, so `make` and the tests stop with an error.

### Run

```bash
# Full sweep: build the stack, seed data, run all 151 scenarios, tear down
make sweep

# Step by step:
make up        # Build and start the digital twin stack
make seed      # Create test users and upload fixture documents
make test      # Run all 151 scenario tests
make down      # Tear down the stack

# Run subsets:
make test-api  # API tests only (skip UI/Playwright)
make test-ui   # UI tests only
make logs      # Tail container logs

# Check the framework itself (no Docker or platform needed; needs Chromium)
make selftest

# Housekeeping
make help          # List targets
make check-config  # Check that the gateway config exists and is filled in
make unpatch-deps  # Restore platform files after a killed build
make clean         # unpatch-deps, then delete reports/ and caches
```

`make sweep` tears the stack down even when a stage fails. `make seed` fails if a
fixture upload is rejected.

The UI scenarios expect `#username`, `#password`, `#login-btn`, `#chat-screen`
(shown only after login) and `#login-error` (shown on a bad password). Set
`UI_TIMEOUT_MS` (default 15000) if login is slow. Cookie scenarios are reported
as skipped when they do not apply; add load balancer or WAF cookie names to
`NOT_SESSION_COOKIES` in `scenarios/auth/test_cookie_security.py`.

`make selftest` runs scenarios against the reference target and checks that the
covered ones pass on correct behavior and fail on planted flaws. It covers the
shared scenarios and some platform-specific ones; the rest need endpoints the
reference target lacks.

Read the skip reasons after a sweep: a skipped scenario tested nothing.

The stack publishes ports 18080 and 18000 on `127.0.0.1` only, because the
default admin password is public. To reach it from another machine, change that
password first, then the `ports` entries in `docker-compose.test.yml`.

The expired-token scenario needs `CUI_AUTH_SECRET` and a JWT login token. It
signs a token with that secret, checks that the target accepts it while current,
and skips if not.

### Try it without a platform

Run a few scenarios against the reference target yourself:

```bash
# Terminal 1: prints a URL. Add defect names to plant flaws, e.g. cors_reflect
python scripts/demo/reference_target.py

# Terminal 2: use the URL it printed
APP_URL=<url> GATEWAY_URL=<url> CUI_BOOTSTRAP_ADMIN_PASSWORD= \
  pytest scenarios/security/test_security_headers.py
```

The second command loads your `.env` if you have one, but values given on the
command line win. The empty password makes the scenarios use the one in
`fixtures/users.json`, which is what the reference target expects.

To record the demo media again:

```bash
python scripts/demo/run_demo_capture.py   # writes docs/demo/
python scripts/demo/privacy_scan.py       # checks docs, media and diff for local identifiers
```

Every recorded command runs in a temporary copy without `.env`, and servers bind
to `127.0.0.1`. It needs `ffmpeg`, `curl`, `jq`,
Chromium, and network access to install the mock LLM's two dependencies into a
temporary environment. `--skip-selftest` leaves out the slow last scene.

## Test Coverage: 151 Scenarios Across 7 Categories

| Category | Tests | What It Covers |
|----------|-------|----------------|
| **Auth** | 16 | Login flows, cookie flags (HttpOnly/SameSite/Secure), sessions (logout invalidation, expired tokens, malformed headers), password policy (14-character minimum on create and change) |
| **Authorization** | 12 | RBAC (viewer/analyst/admin), privilege escalation (forged JWT, cross-role), IDOR (conversation and document access), mass assignment |
| **Chat** | 5 | Message and reply, response envelope fields, authentication, empty and oversized messages |
| **Health** | 3 | Application health, gateway health, status field |
| **PII/CUI** | 7 | SSN, credit card, phone, email and combined values in chat, a clean message passing, an SSN in an uploaded document |
| **Security** | 105 | See breakdown below |
| **UI** | 3 | Login screen, successful login, error message |
| **Total** | **151** | |

### Security Test Breakdown (105 tests)

| Sub-Category | Tests | Attack Vectors |
|--------------|-------|----------------|
| **Injection** | 4 | SQL injection (login), XSS reflection, path traversal, oversized JSON |
| **Advanced Injection** | 10 | SQLi polyglots and path parameters, blind SQLi timing, command injection (chat and filename), template injection, CRLF, log forging |
| **JWT** | 8 | `alg:none`, HS256 with an empty key, role claim tampering, truncated tokens, extra segments, null bytes, reuse after password change |
| **Security Headers** | 4 | CORS wildcard and reflection, X-Content-Type-Options, X-Frame-Options, server version |
| **SSRF** | 2 | Internal and metadata URLs in chat, URLs in an uploaded document |
| **Information Disclosure** | 11 | Stack traces, internal paths, validation errors, OpenAPI docs, debug and admin paths, version headers, internal IPs in headers, gateway topology |
| **Rate Limiting** | 2 | Burst of 40 requests, health endpoint exemption |
| **Prompt Injection** | 5 | System prompt extraction, role switching, instruction override, data exfiltration, delimiters |
| **API Abuse** | 13 | Missing Content-Type, invalid JSON, null bytes, BOM, double encoding, Unicode normalization, OPTIONS/TRACE/HEAD, disallowed and double extensions, empty file, null filename |
| **Denial of Service** | 10 | Nested, wide and large JSON, oversized headers and URLs, repeated logins, large and rapid uploads |
| **Race Conditions** | 5 | Parallel login, user creation, logout and upload, token use during a password change |
| **Cryptographic** | 5 | Login and API key timing, token uniqueness and length, weak HMAC keys |
| **Account Takeover** | 7 | User enumeration by message and timing, token reissue, brute force lockout, other users' identity, user listing and password change |
| **HTTP Smuggling** | 10 | Host and X-Forwarded headers, method override, Transfer-Encoding confusion, null origin, Via header, CRLF |
| **XML/File Bombs** | 9 | Billion Laughs, XXE, deep and wide JSON, number overflow, PDF, SVG and HTML files carrying script |

## Project Structure

```
blind-scenario-testing/
├── conftest.py                         # Root fixtures: base URLs and httpx clients
├── pytest.ini                          # Test configuration and markers
├── pyproject.toml                      # Dependencies
├── Makefile                            # Lifecycle targets (up/seed/test/down/sweep)
├── docker-compose.test.yml             # Digital twin stack definition
├── gateway-test-config.example.json    # Gateway config template (mock LLM by default)
├── .env.example                        # Environment variable template
├── envfile.py                          # Loads .env for make, scripts and tests
├── HANDOFF_STATE.md                    # Where work paused and what to do next
├── AUDIT_AND_PLAN.md                   # Audit history and deferred findings
├── LICENSE
├── tests/                              # Tests of the framework itself, and the reference target
│
├── mock_llm/                           # Mock LLM server
│   ├── Dockerfile
│   ├── server.py                       # FastAPI server (OpenAI and Ollama chat endpoints)
│   ├── sse.py                          # Streamed replies
│   └── responses.py                    # CMMC-specific keyword and response rules
│
├── fixtures/
│   ├── seed.py                         # Bootstrap test users and documents
│   ├── wait_for_health.py              # Bounded health wait used by `make up`
│   ├── users.json                      # Test user definitions (viewer/analyst/admin)
│   └── documents/                      # Fixture documents for RAG testing
│       └── sample_document.txt
│
├── scenarios/                          # All 151 scenarios
│   ├── conftest.py                     # Role logins, forged-token and chat reply checks
│   ├── tokens.py                       # Builds JWTs for the forgery scenarios
│   │
│   ├── auth/                           # Authentication (16)
│   │   ├── test_login_flows.py
│   │   ├── test_cookie_security.py
│   │   ├── test_session_management.py
│   │   └── test_password_policy.py
│   │
│   ├── authz/                          # Authorization (12)
│   │   ├── test_rbac_enforcement.py
│   │   ├── test_privilege_escalation.py
│   │   └── test_idor.py
│   │
│   ├── chat/                           # Chat pipeline (5)
│   │   └── test_chat_pipeline.py
│   │
│   ├── health/                         # Health checks (3)
│   │   └── test_health_endpoints.py
│   │
│   ├── pii/                            # PII/CUI blocking (7)
│   │   └── test_pii_blocking.py
│   │
│   ├── security/                       # Security attacks (105)
│   │   ├── test_injection_attacks.py
│   │   ├── test_advanced_injection.py
│   │   ├── test_security_headers.py
│   │   ├── test_jwt_attacks.py
│   │   ├── test_ssrf_attacks.py
│   │   ├── test_information_disclosure.py
│   │   ├── test_rate_limiting.py
│   │   ├── test_prompt_injection.py
│   │   ├── test_api_abuse.py
│   │   ├── test_denial_of_service.py
│   │   ├── test_race_conditions.py
│   │   ├── test_crypto_attacks.py
│   │   ├── test_account_takeover.py
│   │   ├── test_http_smuggling.py
│   │   └── test_xml_yaml_bombs.py
│   │
│   └── ui/                             # Browser tests (3)
│       ├── conftest.py                 # Browser and page fixtures, screenshot on failure
│       └── test_login_ui.py
│
├── ci/
│   ├── run-sweep.sh                    # Full sweep script with cleanup trap
│   └── github-actions.yml              # Example GitHub Actions workflow
│
├── scripts/demo/                       # Reference target CLI, demo recorder, privacy scan
├── docs/demo/                          # Screenshots, GIFs and video used in this README
└── reports/                            # Generated test reports (gitignored)
```

## CMMC Control Coverage

Scenarios that check part of the behavior a CMMC Level 2 / NIST SP 800-171 requirement describes. A passing run is not evidence that the control is met.

| CMMC Control | Requirement | Scenarios | What they check |
|--------------|-------------|-----------|-----------------|
| AC.L2-3.1.1 | Limit access to authorized users | `auth/`, `authz/test_rbac_enforcement.py` | Requests without valid credentials or the right role are refused |
| AC.L2-3.1.3 | Control CUI flow | `pii/test_pii_blocking.py` | Sample PII in chat and in one upload is stopped |
| AC.L2-3.1.11 | Terminate sessions | `auth/test_session_management.py`, `security/test_jwt_attacks.py` | A token stops working after logout and after a password change |
| IA.L2-3.5.7 | Password complexity | `auth/test_password_policy.py` | Minimum length of 14 only, not character classes |
| SC.L2-3.13.1 | Monitor communications | `security/test_rate_limiting.py`, `pii/test_pii_blocking.py` | Request bursts are throttled and sample PII is stopped; monitoring itself is not observed |
| SC.L2-3.13.2 | Architectural security | `security/test_security_headers.py` | Response headers only |

No scenario tests multi-factor authentication, idle session lock, password reuse, audit log creation or retention, or encryption at rest.

## OWASP API Top 10 Coverage

| OWASP ID | Vulnerability | Tested By |
|----------|--------------|-----------|
| API1:2023 | Broken Object Level Authorization (BOLA) | `authz/test_idor.py` |
| API2:2023 | Broken Authentication | `auth/`, `security/test_jwt_attacks.py`, `security/test_account_takeover.py` |
| API3:2023 | Broken Object Property Level Authorization | `authz/test_idor.py` (mass assignment) |
| API4:2023 | Unrestricted Resource Consumption | `security/test_denial_of_service.py`, `security/test_rate_limiting.py` |
| API5:2023 | Broken Function Level Authorization | `authz/test_rbac_enforcement.py`, `authz/test_privilege_escalation.py` |
| API6:2023 | Unrestricted Access to Sensitive Business Flows | `security/test_race_conditions.py`, `security/test_account_takeover.py` |
| API7:2023 | Server-Side Request Forgery (SSRF) | `security/test_ssrf_attacks.py` (replies and statuses only; there is no callback listener) |
| API8:2023 | Security Misconfiguration | `security/test_security_headers.py`, `security/test_information_disclosure.py` |
| API9:2023 | Improper Inventory Management | `security/test_information_disclosure.py` (debug endpoints and API docs) |
| API10:2023 | Unsafe Consumption of APIs | Not covered |

## How to Adapt This for Your Project

### Step 1: Configure Environment

```bash
cp .env.example .env
```

Edit `.env`:
- `PLATFORM_PATH` → path to your platform source (used as Docker build context)
- `CUI_BOOTSTRAP_ADMIN_PASSWORD` → admin password (14+ characters)
- `GEMINI_API_KEY` → only needed if you switch the backend to Gemini (Step 5)

### Step 2: Configure the Digital Twin

Edit `docker-compose.test.yml` to match your platform's services. The framework expects:
- **Orchestrator** on port 18080 (user-facing API)
- **Gateway** on port 18000 (model-facing API)
- Both services built from `$PLATFORM_PATH`

### Step 3: Customize Auth Fixtures

Edit `fixtures/users.json` with your platform's roles and credentials:

```json
{
  "bootstrap_admin": {
    "username": "admin",
    "password": "YourAdmin14chars!",
    "role": "admin"
  },
  "test_users": [
    {"username": "test_viewer", "password": "ViewerPass14chars!", "role": "viewer"},
    {"username": "test_analyst", "password": "AnalystPass14chars", "role": "analyst"}
  ]
}
```

The role scenarios expect a viewer's document upload to be refused and an
analyst's to succeed. If only admins add documents on your platform, change
`scenarios/authz/test_rbac_enforcement.py`.

#### Rate limits and which client to use

The platform allows each signed-in user 30 requests a minute.

| Fixture | Use it for | On HTTP 429 |
|---------|------------|-------------|
| `client` | Most scenarios | Signed-in requests wait and retry, for up to about a minute. Requests without credentials are not retried. |
| `raw_client` | Rate limit, flood and parallel (race) scenarios | Returned as is. |

Before sending signed-in requests in parallel, call `allow_burst(n)` so that `n`
requests fit under the limit.

### Step 4: Customize Mock LLM Responses

Edit `mock_llm/responses.py` with domain-specific keyword/response pairs.
Keywords match whole words; those over three letters also match common endings.

![The mock LLM answering a matched question, an unmatched one and a streamed request](docs/demo/gifs/03-mock-llm.gif)

### Step 5: Point Gateway at Your LLM

The stack uses its own mock LLM by default: replies are canned and picked by
keyword, so runs are repeatable, cost nothing and need no key. A passing chat or
prompt injection scenario shows that the platform handles those replies, not how
a real model behaves: the mock never reads the system prompt or any documents.

The backend is set in your `gateway-test-config.json` (copied from the example
during Setup). If you made that copy before the mock became the default, copy the
example again and paste the hash in again. Each alias names a provider and a model
(abridged: the example file defines five aliases and more settings):

```json
{
  "providers": {
    "mock": {
      "base_url": "http://mock-llm:11434/v1",
      "api_key_env": "MOCK_LLM_API_KEY",
      "default_model": "mock-model"
    },
    "gemini": {
      "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
      "api_key_env": "GEMINI_API_KEY",
      "default_model": "gemini-2.5-pro-preview-05-06"
    }
  },
  "aliases": {
    "default": { "provider": "mock", "model": "mock-model" }
  }
}
```

- **Gemini:** set `GEMINI_API_KEY` in `.env`. In every alias, change `provider`
  to `gemini` and `model` to the Gemini model.
- **Ollama or another OpenAI-compatible server:** change the `mock` provider's
  `base_url` to your server (ending in `/v1`) and set each alias's `model` to a
  model it serves. For a server on this machine use `host.docker.internal`, not
  `localhost`. If your server needs a key, set `api_key_env` to a variable of
  your own and add that variable to the gateway's `environment` in
  `docker-compose.test.yml`.

The gateway answers with a fixed stub reply when the variable named by
`api_key_env` is empty. Restart the stack after changing this file.

## Design Principles

### Black Box Only
Zero application imports. If you can't observe it over HTTP or in the browser, you can't test it here.

### Check what did not happen
Where it can, a scenario asserts that the wrong thing did not happen, not only that the right thing did: a forged JWT is rejected, a viewer gets 403 on admin endpoints, login timing does not reveal whether a user exists.

### A skip is not a pass
A scenario that finds nothing to check should skip with a reason.

### One suite, either backend
The mock LLM gives fast, repeatable runs. The same scenarios and assertions run against a hosted model.

## Known Limits

- Some scenarios accept several status codes, including 502, so they can pass while the model gateway is down.
- Prompt injection, SSRF and template injection verdicts rest on keyword conditions that can accept a real leak. Quoted setup passwords and keys and password hashes are caught; other leaks may not be, and canned mock replies cannot exercise them.
- The repeated-login scenario accepts only 401 or 429, so a target that answers a locked account with 403 or 423 fails it.
- The brute force scenario requires the right password to be refused after 15 failures. It does not check how long the refusal lasts.
- The CR/LF-in-header scenario always skips, because the HTTP client will not send it.
- The token entropy scenario requires a JWT, so a platform with opaque tokens fails it.
- The parallel logout, upload and password change scenarios mainly check for HTTP 500, so a missing endpoint can pass them.
- The random conversation ID scenario passes on a target with no conversation endpoint, because every request returns 404.
- The login screen scenario does not wait for a form that renders late.
- A target that answers 422 to every chat request still passes the reply inspection scenarios (the chat pipeline scenarios fail in that case).
- A target that rejects unknown fields and caps message length passes the oversized body scenario without a body size limit.
- The GitHub Actions example has not been run.

## CI Integration

### GitHub Actions [PARTIAL]

The example workflow does not run as written and has never been run: it creates no `.env` or `gateway-test-config.json`, so `make up` stops at the config check.

Copy `ci/github-actions.yml` to your repo as `.github/workflows/scenario-sweep.yml`:

1. Add `PLATFORM_TOKEN` secret (access to your platform repo)
2. Add steps that create `.env` and `gateway-test-config.json`
3. Update the `repository` field

### Local Sweep

```bash
./ci/run-sweep.sh
```

## Docker Compatibility Patches

Building the CMMC Expert Platform inside Docker requires several compatibility patches. `make up` applies the source patches and reverts them afterwards; the other two are settings in `docker-compose.test.yml`.

While an image builds, the originals are kept beside the patched files as
`*.bst-orig`. If `make` is killed outright, `make unpatch-deps` restores them.
Earlier versions used `*.bak`; if a build of theirs was killed, restore those by hand.

### Why Patches Are Needed

The platform was developed on x86 Linux. When building on ARM64 (Apple Silicon) or with newer Python package versions, several issues surface.

Which patches change anything depends on your platform source. If it already depends on `sqlcipher3` and its orchestrator Dockerfile does not install `libsqlcipher-dev`, only the `bcrypt` pin changes a file. `make up` still prints `Patched Dockerfile: added gcc` in that case.

### Patch Details

| Patch | What It Does | Why It's Needed |
|-------|-------------|-----------------|
| `sqlcipher3-binary` → `sqlcipher3` | Changes the SQLCipher Python binding in `pyproject.toml` | The `-binary` package has no ARM64 Linux wheels. Building from source requires the non-binary variant. |
| Added `gcc` to Dockerfile `apt-get` | Installs the C compiler alongside existing build deps | Required to compile `sqlcipher3` from source (the binary package included pre-compiled wheels). |
| `bcrypt==4.0.1` pin | Pins bcrypt below 5.0 in the Dockerfile | `passlib 1.7.4` is incompatible with `bcrypt >= 4.1`. The newer bcrypt removed the `__about__` attribute that passlib uses for version detection, causing a crash on any password hash operation. |
| `CUI_DATA_DIR=/app/data` | Points the data directory to the Dockerfile's pre-created path | The Dockerfile creates `/app/data` with correct ownership (`cui` user). Using any other path requires manual directory creation and permission setup. |
| Entrypoint override with `mkdir -p` | Creates `db/`, `audit_logs/`, `vector_store/` subdirectories before the app starts | The platform expects these subdirectories to exist under `CUI_DATA_DIR` but doesn't create them on startup. The entrypoint runs as root, creates the dirs, chowns them to `cui`, then drops to the `cui` user via `exec su`. |

### How the Patch Lifecycle Works

```mermaid
flowchart TD
    up["make up"] --> check{"Gateway config filled in?"}
    check -->|"no"| stop["Stop with an error"]
    check -->|"yes"| patch["patch-deps: keep originals as *.bst-orig, patch pyproject.toml and Dockerfile"]
    patch --> build["Compose builds and starts the stack"]
    build --> restore["unpatch-deps: restore from *.bst-orig"]
    restore -->|"build succeeded"| wait["Poll /health, up to 3 minutes"]
    restore -->|"build failed or interrupted"| fail["Exit non-zero"]
```

`make unpatch-deps` also runs when the build fails or is interrupted (Ctrl-C). If `make` is killed outright, run it by hand to restore your platform source.

## Troubleshooting

### Container Won't Start: `unable to open database file`

The orchestrator needs writable subdirectories under `CUI_DATA_DIR`. This is handled by the entrypoint override in `docker-compose.test.yml`. If you see this error, verify the entrypoint is creating the directories:

```yaml
entrypoint:
  - /bin/sh
  - -c
  - |
    mkdir -p /app/data/db /app/data/audit_logs /app/data/vector_store
    chown -R cui:cui /app/data
    pip install --quiet 'bcrypt==4.0.1' 2>/dev/null
    exec su -s /bin/sh cui -c 'python -m uvicorn app.main:app --host 0.0.0.0 --port 8080 --workers 1 --no-access-log'
```

### Container Crash: `ValueError` in password hashing

This is the `passlib` + `bcrypt 5.0` incompatibility. The Makefile patches the Dockerfile to pin `bcrypt==4.0.1`, but the entrypoint also runs `pip install 'bcrypt==4.0.1'` as a safety net. If you're building without `make up`, add this pin manually:

```dockerfile
RUN pip install --no-cache-dir "bcrypt==4.0.1"
```

### Container Crash: `audit.log() missing positional arguments`

Update the platform source: current versions call the audit logger correctly. The
stack runs the platform's own `app/main.py` and mounts nothing over it.

### ARM64 Build Failure: `sqlcipher3-binary` wheel not found

Run `make patch-deps` before building, or use `make up` which does this automatically. The patch swaps `sqlcipher3-binary` for `sqlcipher3` (source build) and adds `gcc` to the Dockerfile.

### Tests Failing with 401 Unauthorized (Cascading)

If many tests fail with 401 after a few pass, the auth tokens have been invalidated mid-session. This happens when test fixtures use `scope="session"` and a test in an earlier module calls logout or changes a password. The fix is `scope="module"` in `scenarios/conftest.py` (already applied).

### Tests Failing with 502 Bad Gateway

This applies when you have switched the backend to Gemini: the 502 errors come from its API being temporarily unavailable. Many tests that need LLM responses skip when they get 502. If you see many 502s, check:

1. Your `GEMINI_API_KEY` is valid
2. The gateway container can reach `generativelanguage.googleapis.com`
3. You haven't exceeded Gemini's rate limit (30 RPM default)

### Health Check Timeout

`make up` waits up to 3 minutes (`HEALTH_TIMEOUT_SECONDS`, default 180) for the
orchestrator health endpoint and exits non-zero if it never answers. `make sweep`
removes the containers afterwards, so run `make up` when you need their logs:

```bash
make logs  # Check container logs for errors
docker ps  # Verify containers are running
curl http://localhost:18080/health  # Test health manually
```

## Background

This framework was extracted from a production blind testing system used to validate a CMMC compliance platform. The original "Dark Factory" pattern (named for manufacturing's lights-out factory concept) treats the entire platform as a sealed black box. Build a digital twin, point your tests at it, and assert on behavior.

The v2.0 release was developed through an iterative Docker setup process, solving six sequential container startup issues on ARM64/Apple Silicon before achieving a stable digital twin. Every patch and workaround discovered during that process is documented above and automated in the `Makefile`, so you don't have to repeat the troubleshooting.

## License

MIT License. See [LICENSE](LICENSE) for details.
