"""
Root conftest — session-scoped fixtures for all scenario tests.

Configure APP_URL and GATEWAY_URL via environment variables or .env file.
These fixtures provide httpx clients pointed at your running services.
"""

import os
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


@pytest.fixture(scope="session")
def client(app_url) -> httpx.Client:
    """HTTP client for the main application."""
    with httpx.Client(base_url=app_url, timeout=30.0) as c:
        yield c


@pytest.fixture(scope="session")
def gateway_client(gateway_url) -> httpx.Client:
    """HTTP client for the gateway service."""
    with httpx.Client(base_url=gateway_url, timeout=30.0) as c:
        yield c
