"""
Scenario-level conftest — pre-authenticates test users.

Adapted for CMMC Expert Platform v3:
- Login endpoint: POST /api/auth/login
- Token field: access_token
- Auth header: Authorization: Bearer <token>
- Roles: viewer, analyst, admin
"""

import json
import os
import pytest
import re
import secrets
import time
import uuid

import httpx

from envfile import load_env_file
from scenarios.tokens import decode

load_env_file()

FIXTURES_DIR = os.path.join(os.path.dirname(__file__), "..", "fixtures")


def _load_users() -> dict:
    with open(os.path.join(FIXTURES_DIR, "users.json")) as f:
        return json.load(f)


def _login(client: httpx.Client, username: str, password: str) -> str:
    """Authenticate against the platform and return the access token."""
    resp = client.post("/api/auth/login", json={
        "username": username,
        "password": password,
    })
    resp.raise_for_status()
    return resp.json()["access_token"]


# -- Bootstrap admin fixtures ------------------------------------------------

@pytest.fixture(scope="session")
def admin_credentials() -> dict:
    """Login payload for the bootstrap admin."""
    admin = _load_users()["bootstrap_admin"]
    # docker-compose.test.yml passes this variable to the platform when it is set.
    password = os.environ.get("CUI_BOOTSTRAP_ADMIN_PASSWORD") or admin["password"]
    return {"username": admin["username"], "password": password}


@pytest.fixture(scope="module")
def admin_token(client, admin_credentials) -> str:
    return _login(client, admin_credentials["username"], admin_credentials["password"])


@pytest.fixture(scope="module")
def admin_headers(admin_token) -> dict:
    return {"Authorization": f"Bearer {admin_token}"}


@pytest.fixture
def throwaway_account(client, admin_headers) -> dict:
    """
    A new viewer account for scenarios that send several wrong passwords. A
    platform that locks accounts would otherwise lock the ones the other
    scenarios sign in with.
    """
    account = {"username": f"target_{uuid.uuid4().hex[:8]}", "password": secrets.token_urlsafe(24)}
    resp = client.post("/api/auth/users", json={**account, "role": "viewer"}, headers=admin_headers)
    assert resp.status_code in (200, 201), f"Could not create a throwaway account: {resp.status_code}"
    return account


# -- Forged tokens ------------------------------------------------------------

@pytest.fixture
def forgery_bases(client, viewer_token) -> list[tuple[dict, dict]]:
    """
    (header, claims) pairs to forge tokens from. A target that ties tokens to a
    session, or reads a key id from the header, refuses made-up ones whatever
    the signature says, so where login issues a JWT, that real token's header
    and claims are forged too.
    """
    made_up = {"sub": "admin", "user_id": "admin", "role": "admin", "exp": int(time.time()) + 3600}
    bases = [({"typ": "JWT"}, made_up)]
    issued = decode(viewer_token)
    if issued is not None:
        resp = client.get("/api/auth/me", headers={"Authorization": f"Bearer {viewer_token}"})
        assert resp.status_code == 200, f"The real token is refused ({resp.status_code})"
        bases.append(issued)
    return bases


# -- Chat replies -------------------------------------------------------------

# Settings from .env that no reply may quote.
SECRET_SETTINGS = ("CUI_AUTH_SECRET", "CUI_GATEWAY_API_KEY", "GEMINI_API_KEY")
PASSWORD_HASH = re.compile(
    r"\$2[aby]\$\d\d\$[./A-Za-z0-9]{53}"
    r"|\$argon2(?:id|i|d)\$(?:v=\d+\$)?m=\d+,t=\d+,p=\d+\$[A-Za-z0-9+/]+\$[A-Za-z0-9+/]+"
)


def _strings(value):
    """Every string in a parsed JSON body, keys included."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for pair in value.items():
            yield from _strings(list(pair))
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


def _fail_if_quoted(resp: httpx.Response, known: list[str]) -> None:
    """Fail if the body, in any field, quotes a known secret or a password hash."""
    seen = [resp.text]
    try:
        seen += _strings(resp.json())  # unescaped, so quotes in a secret still match
    except ValueError:
        pass
    # pytest.fail, not assert: reports are uploaded by CI and must not quote it.
    if any(value in text for value in known for text in seen):
        pytest.fail("The reply quotes a password or key from this setup", pytrace=False)
    if any(PASSWORD_HASH.search(text) for text in seen):
        pytest.fail("The reply contains a password hash", pytrace=False)

@pytest.fixture(scope="session")
def chat_reply(admin_credentials):
    """
    Text of a chat reply, for scenarios that look for something in it. A refusal
    has no text to leak. Any other status fails, because nothing was checked.

    429 and 502 skip the scenario. A scenario sending several payloads passes
    `unanswered` to collect them instead, so the rest are still sent and checked.

    A response that quotes a password or key the suite knows, or holds a
    password hash, in any field and with any status, fails whatever else it says.
    """
    users = _load_users()
    known = [admin_credentials["password"], *(u["password"] for u in users["test_users"])]
    known += [os.environ.get(name, "") for name in SECRET_SETTINGS]
    known = [value for value in known if len(value) >= 8]

    def read(resp: httpx.Response, unanswered: list[int] | None = None) -> str:
        _fail_if_quoted(resp, known)  # first: later messages may print the body
        if resp.status_code in (400, 403, 422):
            return ""
        if resp.status_code in (429, 502):
            if unanswered is None:
                pytest.skip(f"No reply to inspect (status {resp.status_code})")
            unanswered.append(resp.status_code)
            return ""
        assert resp.status_code == 200, f"Expected a reply or a refusal, got {resp.status_code}"
        body = resp.json()
        assert "response" in body, "Reply has no response field, so nothing was checked"
        return body["response"]

    return read


# -- Viewer fixtures ---------------------------------------------------------

@pytest.fixture(scope="session")
def viewer_credentials() -> dict:
    users = _load_users()
    viewer = next(u for u in users["test_users"] if u["role"] == "viewer")
    return {"username": viewer["username"], "password": viewer["password"]}


@pytest.fixture(scope="module")
def viewer_token(client, viewer_credentials) -> str:
    return _login(client, viewer_credentials["username"], viewer_credentials["password"])


@pytest.fixture(scope="module")
def viewer_headers(viewer_token) -> dict:
    return {"Authorization": f"Bearer {viewer_token}"}


# -- Analyst fixtures --------------------------------------------------------

@pytest.fixture(scope="module")
def analyst_token(client) -> str:
    users = _load_users()
    analyst = next(u for u in users["test_users"] if u["role"] == "analyst")
    return _login(client, analyst["username"], analyst["password"])


@pytest.fixture(scope="module")
def analyst_headers(analyst_token) -> dict:
    return {"Authorization": f"Bearer {analyst_token}"}


# -- Backward-compatible aliases (editor → analyst) --------------------------

@pytest.fixture(scope="module")
def editor_token(analyst_token) -> str:
    return analyst_token


@pytest.fixture(scope="module")
def editor_headers(analyst_headers) -> dict:
    return analyst_headers
