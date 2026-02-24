"""
Scenario-level conftest — pre-authenticates test users.

Customize the login endpoint and token extraction to match your platform.
Provides session-scoped auth headers for each role defined in users.json.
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
    """
    Authenticate and return a bearer token.
    >>> Customize this for your platform's auth endpoint. <<<
    """
    resp = client.post("/api/auth/login", json={
        "username": username,
        "password": password,
    })
    resp.raise_for_status()
    return resp.json()["access_token"]


# -- Bootstrap admin fixtures ------------------------------------------------

@pytest.fixture(scope="session")
def admin_token(client) -> str:
    users = _load_users()
    admin = users["bootstrap_admin"]
    return _login(client, admin["username"], admin["password"])


@pytest.fixture(scope="session")
def admin_headers(admin_token) -> dict:
    return {"Authorization": f"Bearer {admin_token}"}


# -- Test user fixtures -------------------------------------------------------
# Add/remove fixtures below to match the roles in your users.json.

@pytest.fixture(scope="session")
def viewer_token(client) -> str:
    users = _load_users()
    viewer = next(u for u in users["test_users"] if u["role"] == "viewer")
    return _login(client, viewer["username"], viewer["password"])


@pytest.fixture(scope="session")
def viewer_headers(viewer_token) -> dict:
    return {"Authorization": f"Bearer {viewer_token}"}


@pytest.fixture(scope="session")
def editor_token(client) -> str:
    users = _load_users()
    editor = next(u for u in users["test_users"] if u["role"] == "editor")
    return _login(client, editor["username"], editor["password"])


@pytest.fixture(scope="session")
def editor_headers(editor_token) -> dict:
    return {"Authorization": f"Bearer {editor_token}"}
