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
import httpx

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

@pytest.fixture(scope="module")
def admin_token(client) -> str:
    users = _load_users()
    admin = users["bootstrap_admin"]
    return _login(client, admin["username"], admin["password"])


@pytest.fixture(scope="module")
def admin_headers(admin_token) -> dict:
    return {"Authorization": f"Bearer {admin_token}"}


# -- Viewer fixtures ---------------------------------------------------------

@pytest.fixture(scope="module")
def viewer_token(client) -> str:
    users = _load_users()
    viewer = next(u for u in users["test_users"] if u["role"] == "viewer")
    return _login(client, viewer["username"], viewer["password"])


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
