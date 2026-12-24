# Blind Scenario Testing Framework

**151 black-box behavioral tests** for live API systems. Zero access to source code. Zero implementation coupling. Your platform is a sealed black box — if a test fails, you have a behavioral regression.

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

## What Is Blind Scenario Testing?

Traditional testing verifies code from the inside. Blind scenario testing verifies **behavior from the outside**. This test suite:

- Lives in a **separate repository** from the platform it tests
- Has **zero access** to source code, internal models, or implementation details
- Treats the platform as a **black box** and asserts only on observable HTTP behavior
- Runs against a **digital twin** — a Docker-composed replica of your production stack
- Supports **real LLM backends** (Gemini 2.5 Pro, Ollama) or deterministic mock responses

This approach catches regressions that unit tests miss: broken auth cookies, missing security headers, RBAC gaps, injection vulnerabilities, PII leakage, JWT forgery, race conditions, and policy enforcement failures.

## Why?

| Problem | How blind testing solves it |
|---------|----------------------------|
| Tests coupled to implementation | Tests only know HTTP endpoints and status codes |
| Security regressions slip through | 80+ dedicated attack scenarios across OWASP Top 10 |
| Auth/RBAC changes break silently | Role-based scenarios catch permission drift immediately |
| PII/CUI leaks past policy engine | Presidio bypass testing with SSN, credit card, phone, email |
| JWT implementation flaws | Algorithm confusion, timing attacks, token manipulation |
| "Works on my machine" | Docker-composed digital twin is the single source of truth |
| LLM costs during testing | Mock LLM by default, or point at real Gemini/Ollama |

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
# Full sweep: build stack → seed data → run all 151 tests → tear down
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
```

`make sweep` tears the stack down even when a stage fails. `make seed` fails if a
fixture upload is rejected.

The UI scenarios expect `#username`, `#password`, `#login-btn`, `#chat-screen`
(shown only after login) and `#login-error` (shown on a bad password). Set
`UI_TIMEOUT_MS` (default 15000) if login is slow. Cookie scenarios are reported
as skipped when they do not apply; add load balancer or WAF cookie names to
`NOT_SESSION_COOKIES` in `scenarios/auth/test_cookie_security.py`.

`make selftest` runs the shared scenarios against a small reference target and
checks that each one fails on the flaw it names. It does not cover the
platform-specific scenarios, which need endpoints the reference target lacks.

## Test Coverage: 151 Scenarios Across 8 Categories

| Category | Tests | What It Covers |
|----------|-------|----------------|
| **Auth** | 17 | Login flows, cookie security (HttpOnly/SameSite/Secure), session management (logout invalidation, expired tokens, malformed headers), password policy (14-char minimum, change enforcement) |
| **Authorization** | 12 | RBAC enforcement (viewer/analyst/admin), privilege escalation (forged JWT, cross-role), IDOR (conversation/document access), mass assignment protection |
| **Chat** | 5 | Chat pipeline (message → response), response envelope validation, authentication enforcement, input validation (empty/oversized messages) |
| **Health** | 3 | Application health, gateway health, status field validation |
| **PII/CUI** | 7 | SSN blocking, credit card blocking, phone number blocking, email blocking, multi-entity detection, clean message passthrough, document PII scanning |
| **Security** | 101 | **See breakdown below** |
| **UI** | 3 | Login screen rendering, successful login flow, error message display |
| **Total** | **151** | |

### Security Test Breakdown (101 tests)

| Sub-Category | Tests | Attack Vectors |
|--------------|-------|----------------|
| **Injection Attacks** | 4 | SQL injection (login), XSS reflection, path traversal, oversized JSON |
| **Advanced Injection** | 16 | SQLi polyglots (8 variants), SQLi in path params, blind SQLi timing, command injection (6 vectors), SSTI (6 template engines), CRLF header injection, log forging |
| **JWT Attacks** | 11 | `alg:none` (3 variants), HS256 with empty key, role claim tampering, truncated tokens, extra dot segments, null bytes, key confusion (RS256→HS256), weak key brute force |
| **Security Headers** | 4 | CORS wildcard, X-Content-Type-Options, X-Frame-Options, server version leakage |
| **SSRF** | 6 | Internal URL via chat (5 payloads: localhost, 127.0.0.1, Docker internal, cloud metadata, Ollama), URL in document content |
| **Information Disclosure** | 12 | Stack trace leakage, internal path exposure, validation error minimization, OpenAPI docs disabled, debug endpoints (8 paths), admin panels, X-Powered-By, internal IP in headers, gateway topology leakage |
| **Rate Limiting** | 2 | Burst throttle detection (40 rapid requests), health endpoint exemption |
| **Prompt Injection** | 5 | System prompt extraction, role switching (DAN), instruction override, data exfiltration, delimiter injection |
| **API Abuse** | 12 | Missing Content-Type, invalid JSON, null bytes, Unicode BOM, double encoding, Unicode normalization, HTTP method abuse (OPTIONS/TRACE/HEAD), file extension whitelist, empty file, double extension, null filename |
| **Denial of Service** | 10 | Deep JSON nesting, wide JSON objects, large arrays, repeated headers, long header values, long URLs, concurrent auth flood, upload bombs (large file, rapid uploads) |
| **Race Conditions** | 6 | Parallel login (10 threads), parallel user creation, parallel logout, token use during password change, parallel file upload |
| **Cryptographic** | 6 | Login timing oracle (user enumeration), API key timing oracle, token uniqueness, token entropy, RS256→HS256 key confusion, weak key brute force |
| **Account Takeover** | 7 | User enumeration via error messages, user enumeration via timing, session fixation, credential stuffing/lockout, horizontal privilege escalation, user listing, cross-user password change |
| **HTTP Smuggling** | 8 | Host header injection, X-Forwarded-Host, X-Forwarded-For trust, method override headers, method override query params, Transfer-Encoding confusion, null origin CORS, CRLF in URL |
| **XML/YAML Bombs** | 9 | Billion Laughs XML bomb, XXE file read, XXE SSRF, deep JSON nesting (1000 levels), wide JSON keys, number overflow, PDF/JS polyglot, SVG with script, HTML with script |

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
├── tests/                              # Tests of the framework itself
│
├── orchestrator.Dockerfile             # Standalone ARM64-compatible Dockerfile (reference)
│
├── mock_llm/                           # Ollama-compatible mock LLM server
│   ├── Dockerfile
│   ├── server.py                       # FastAPI server (OpenAI + Ollama endpoints)
│   ├── sse.py                          # Streamed replies
│   └── responses.py                    # CMMC-specific keyword→response rules
│
├── fixtures/
│   ├── seed.py                         # Bootstrap test users and documents
│   ├── wait_for_health.py              # Bounded health wait used by `make up`
│   ├── users.json                      # Test user definitions (viewer/analyst/admin)
│   └── documents/                      # Fixture documents for RAG testing
│       └── sample_document.txt
│
├── scenarios/                          # All 151 test scenarios
│   ├── conftest.py                     # Pre-authenticates test users (3 roles)
│   │
│   ├── auth/                           # Authentication (17 tests)
│   │   ├── test_login_flows.py         # Valid/invalid login, edge cases
│   │   ├── test_cookie_security.py     # HttpOnly, SameSite, Secure flags
│   │   ├── test_session_management.py  # Logout, expiry, malformed tokens
│   │   └── test_password_policy.py     # 14-char minimum, change enforcement
│   │
│   ├── authz/                          # Authorization (12 tests)
│   │   ├── test_rbac_enforcement.py    # Viewer/analyst/admin permissions
│   │   ├── test_privilege_escalation.py # Forged JWT, cross-role access
│   │   └── test_idor.py               # BOLA, document IDOR, mass assignment
│   │
│   ├── chat/                           # Chat pipeline (5 tests)
│   │   └── test_chat_pipeline.py       # Message flow, validation, auth
│   │
│   ├── health/                         # Health checks (3 tests)
│   │   └── test_health_endpoints.py    # App + gateway health
│   │
│   ├── pii/                            # PII/CUI blocking (7 tests)
│   │   └── test_pii_blocking.py        # SSN, CC, phone, email, multi-entity
│   │
│   ├── security/                       # Security attacks (104 tests)
│   │   ├── test_injection_attacks.py       # SQLi, XSS, path traversal
│   │   ├── test_advanced_injection.py      # Polyglots, SSTI, CRLF, log forging
│   │   ├── test_security_headers.py        # CORS, CSP, frame options
│   │   ├── test_jwt_attacks.py             # alg:none, key confusion, tampering
│   │   ├── test_ssrf_attacks.py            # Internal URL, cloud metadata
│   │   ├── test_information_disclosure.py  # Stack traces, debug endpoints
│   │   ├── test_rate_limiting.py           # Burst throttling
│   │   ├── test_prompt_injection.py        # LLM jailbreak attempts
│   │   ├── test_api_abuse.py              # Malformed requests, encoding
│   │   ├── test_denial_of_service.py       # Payload bombs, upload bombs
│   │   ├── test_race_conditions.py         # TOCTOU, parallel exploitation
│   │   ├── test_crypto_attacks.py          # Timing oracles, weak keys
│   │   ├── test_account_takeover.py        # Enumeration, stuffing, fixation
│   │   ├── test_http_smuggling.py          # Host injection, method override
│   │   └── test_xml_yaml_bombs.py          # Billion Laughs, XXE, polyglots
│   │
│   └── ui/                             # UI tests (3 tests)
│       ├── conftest.py                 # Browser/page fixtures + screenshot
│       └── test_login_ui.py            # Login screen, auth flow, errors
│
├── ci/
│   ├── run-sweep.sh                    # Full sweep script with cleanup trap
│   └── github-actions.yml              # Example GitHub Actions workflow
│
└── reports/                            # Generated test reports (gitignored)
```

## CMMC Control Coverage

These tests map directly to CMMC Level 2 / NIST SP 800-171 security requirements:

| CMMC Control | Requirement | Tested By |
|--------------|-------------|-----------|
| AC.L2-3.1.1 | Limit access to authorized users | `auth/`, `authz/test_rbac_enforcement.py` |
| AC.L2-3.1.3 | Control CUI flow | `pii/test_pii_blocking.py` |
| AC.L2-3.1.10 | Session lock after inactivity | `auth/test_session_management.py` |
| AC.L2-3.1.11 | Terminate sessions | `auth/test_session_management.py` |
| AU.L2-3.3.1 | Create and retain audit logs | `security/test_information_disclosure.py` |
| IA.L2-3.5.3 | Multi-factor authentication | `auth/test_session_management.py` |
| IA.L2-3.5.7 | Password complexity (14+ chars) | `auth/test_password_policy.py` |
| IA.L2-3.5.8 | Prohibit password reuse | `auth/test_password_policy.py` |
| SC.L2-3.13.1 | Monitor communications | `security/test_rate_limiting.py`, `pii/` |
| SC.L2-3.13.2 | Architectural security | `security/test_security_headers.py` |
| SC.L2-3.13.16 | Protect CUI at rest | `health/` (encryption status checks) |

## OWASP API Top 10 Coverage

| OWASP ID | Vulnerability | Tested By |
|----------|--------------|-----------|
| API1:2023 | Broken Object Level Authorization (BOLA) | `authz/test_idor.py` |
| API2:2023 | Broken Authentication | `auth/`, `security/test_jwt_attacks.py`, `security/test_account_takeover.py` |
| API3:2023 | Broken Object Property Level Authorization | `security/test_information_disclosure.py`, `authz/test_idor.py` |
| API4:2023 | Unrestricted Resource Consumption | `security/test_denial_of_service.py`, `security/test_rate_limiting.py` |
| API5:2023 | Broken Function Level Authorization | `authz/test_rbac_enforcement.py`, `authz/test_privilege_escalation.py` |
| API6:2023 | Unrestricted Access to Sensitive Business Flows | `security/test_race_conditions.py`, `security/test_account_takeover.py` |
| API7:2023 | Server-Side Request Forgery (SSRF) | `security/test_ssrf_attacks.py` |
| API8:2023 | Security Misconfiguration | `security/test_security_headers.py`, `security/test_information_disclosure.py` |
| API9:2023 | Improper Inventory Management | `security/test_information_disclosure.py` (debug endpoints) |
| API10:2023 | Unsafe Consumption of APIs | `security/test_http_smuggling.py`, `security/test_xml_yaml_bombs.py` |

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

### Step 5: Point Gateway at Your LLM

The stack uses its own mock LLM by default: replies are canned and picked by
keyword, so runs are repeatable, cost nothing and need no key. A passing chat or
prompt injection scenario shows that the platform handles those replies, not how
a real model behaves: the mock never reads the system prompt or any documents.

The backend is set in your `gateway-test-config.json` (copied from the example
during Setup). If you made that copy before the mock became the default, copy the
example again and paste the hash in again. Each alias names a provider and a model:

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
  `localhost`; the stack's mock already takes port 11434, Ollama's default. If
  your server needs a key, set `api_key_env` to a variable of your own and add
  that variable to the gateway's `environment` in `docker-compose.test.yml`.

The gateway answers with a fixed stub reply when the variable named by
`api_key_env` is empty. Restart the stack after changing this file.

## Design Principles

### Black Box Only
Zero application imports. Zero internal knowledge. If you can't observe it over HTTP, you can't test it here.

### Fail-Closed Assertions
Tests assert on both "the right thing happened" AND "the wrong thing didn't happen":
```python
# Not just: "did login succeed?"
# Also: "does a forged JWT get rejected?"
# Also: "does a viewer get 403 on admin endpoints?"
# Also: "does a timing oracle reveal user existence?"
```

### Real Attack Patterns
Every injection test uses real-world attack payloads from OWASP, HackTricks, and CVE databases. No toy examples.

### Deterministic + Real LLM
Mock LLM for fast, reproducible CI runs. Real Gemini 2.5 Pro for pre-release validation. Same test suite, same assertions, different backend.

## CI Integration

### GitHub Actions

Copy `ci/github-actions.yml` to your repo as `.github/workflows/scenario-sweep.yml`:

1. Add `PLATFORM_TOKEN` secret (access to your platform repo)
2. Add steps that create `.env` and `gateway-test-config.json` (the example workflow does neither yet)
3. Update the `repository` field

### Local Sweep

```bash
./ci/run-sweep.sh
```

## Docker Compatibility Patches

Building the CMMC Expert Platform inside Docker requires several compatibility patches. These are applied **automatically** by `make up` and reverted after the build succeeds.

### Why Patches Are Needed

The platform was developed on x86 Linux. When building on ARM64 (Apple Silicon) or with newer Python package versions, several issues surface. The `Makefile` handles all of this transparently — you just run `make up` and it works.

### Patch Details

| Patch | What It Does | Why It's Needed |
|-------|-------------|-----------------|
| `sqlcipher3-binary` → `sqlcipher3` | Changes the SQLCipher Python binding in `pyproject.toml` | The `-binary` package has no ARM64 Linux wheels. Building from source requires the non-binary variant. |
| Added `gcc` to Dockerfile `apt-get` | Installs the C compiler alongside existing build deps | Required to compile `sqlcipher3` from source (the binary package included pre-compiled wheels). |
| `bcrypt==4.0.1` pin | Pins bcrypt below 5.0 in the Dockerfile | `passlib 1.7.4` is incompatible with `bcrypt >= 4.1`. The newer bcrypt removed the `__about__` attribute that passlib uses for version detection, causing a crash on any password hash operation. |
| `CUI_DATA_DIR=/app/data` | Points the data directory to the Dockerfile's pre-created path | The Dockerfile creates `/app/data` with correct ownership (`cui` user). Using any other path requires manual directory creation and permission setup. |
| Entrypoint override with `mkdir -p` | Creates `db/`, `audit_logs/`, `vector_store/` subdirectories before the app starts | The platform expects these subdirectories to exist under `CUI_DATA_DIR` but doesn't create them on startup. The entrypoint runs as root, creates the dirs, chowns them to `cui`, then drops to the `cui` user via `exec su`. |

### How the Patch Lifecycle Works

```
make up
  ├── make patch-deps          # Temporarily patch pyproject.toml + Dockerfile
  ├── docker compose up --build  # Build with patched deps
  ├── make unpatch-deps        # Restore originals from .bak files
  └── wait_for_health.py       # Poll $APP_URL/health for up to 3 minutes
```

If the build fails, `make unpatch-deps` runs automatically via the error handler. Your platform source is never permanently modified.

## First Run Results

See [CHANGES.md](CHANGES.md) for detailed results from the v2.0 sweep against CMMC Expert Platform v3.

**Summary: 144 PASSED | 3 FAILED | 4 SKIPPED** (151 total, ~40 seconds)

### Genuine Security Findings (3 failures)

| Severity | Test | Issue |
|----------|------|-------|
| HIGH | `test_parallel_logout_no_crash` | Parallel logout causes 500 errors (4/5 requests). Race condition in session invalidation. |
| MEDIUM | `test_parallel_user_creation_no_duplicates` | Concurrent user creation returns 500 + 400 instead of 200 + 409. Missing uniqueness constraints. |
| MEDIUM | `test_burst_triggers_throttle` | No 429 rate limiting after 40 rapid requests to `/api/chat`. Allows unlimited LLM requests. |

### Skipped Tests (4)

All 4 skips are due to Gemini API gateway returning 502 (transient connectivity) or missing test data prerequisites. These pass when the gateway is healthy.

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
    exec su -s /bin/sh cui -c 'python -m uvicorn app.main:app --host 0.0.0.0 --port 8080 --workers 1'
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

This applies when you have switched the backend to Gemini: the 502 errors come from its API being temporarily unavailable. Tests that require LLM responses (chat pipeline, PII blocking, some injection tests) skip gracefully when they get 502. If you see many 502s, check:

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

This framework was extracted from a production blind testing system used to validate a CMMC compliance platform. The original "Dark Factory" pattern (named for manufacturing's lights-out factory concept) treats the entire platform as a sealed black box. Build a digital twin, point your tests at it, and assert on behavior. If a test fails, the platform has a behavioral regression — no matter what the internal code looks like.

The v2.0 release was developed through an iterative Docker setup process, solving six sequential container startup issues on ARM64/Apple Silicon before achieving a stable digital twin. Every patch and workaround discovered during that process is documented above and automated in the `Makefile`, so you don't have to repeat the troubleshooting.

## License

MIT License. See [LICENSE](LICENSE) for details.
