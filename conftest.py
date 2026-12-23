"""
Root conftest — session-scoped fixtures for all scenario tests.

Configure APP_URL and GATEWAY_URL via environment variables or .env file
(loaded by scenarios/conftest.py).
These fixtures provide httpx clients pointed at your running services.
"""

import os
from collections.abc import Iterator

import pytest
import httpx


@pytest.fixture(scope="session")
def app_url() -> str:
    """Base URL for the main application service."""
    return os.environ.get("APP_URL", "http://localhost:18080")


@pytest.fixture(scope="session")
def gateway_url() -> str:
    """Base URL for the gateway / policy enforcement service."""
    return os.environ.get("GATEWAY_URL", "http://localhost:18000")


def _stateless_client(base_url: str) -> httpx.Client:
    """
    Client that never carries cookies from one request to the next.

    Otherwise a login leaves a session behind, and later "no auth" or
    low-privilege requests are silently authenticated as someone else.
    """
    client = httpx.Client(base_url=base_url, timeout=30.0)
    client.event_hooks = {"response": [lambda _response: client.cookies.clear()]}
    return client


@pytest.fixture(scope="session")
def client(app_url) -> Iterator[httpx.Client]:
    """HTTP client for the main application."""
    with _stateless_client(app_url) as c:
        yield c


@pytest.fixture(scope="session")
def gateway_client(gateway_url) -> Iterator[httpx.Client]:
    """HTTP client for the gateway service."""
    with _stateless_client(gateway_url) as c:
        yield c
