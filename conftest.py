"""
Root conftest — session-scoped fixtures for all scenario tests.

Configure APP_URL and GATEWAY_URL via environment variables or .env file
(loaded by scenarios/conftest.py).
These fixtures provide httpx clients pointed at your running services.
"""

import os
import time
from collections.abc import Iterator

import pytest
import httpx

# The platform limits each signed-in user to 30 requests a minute, and the
# suite sends most of its requests as one admin. Retrying for this long
# (30 x 2 s) is enough to refill an empty allowance.
RATE_LIMIT_WAIT_SECONDS = 2.0
RATE_LIMIT_RETRIES = 30


class _PacedClient(httpx.Client):
    """
    Waits out a 429 on signed-in requests, so a scenario gets the answer it
    asked about. Requests without credentials are never retried: how logins
    are throttled and timed is behavior that scenarios observe.
    """

    def send(self, request, **kwargs):
        response = super().send(request, **kwargs)
        if "authorization" not in request.headers:
            return response
        for _ in range(RATE_LIMIT_RETRIES):
            if response.status_code != 429:
                break
            response.close()
            time.sleep(RATE_LIMIT_WAIT_SECONDS)
            response = super().send(request, **kwargs)
        return response


@pytest.fixture(scope="session")
def app_url() -> str:
    """Base URL for the main application service."""
    return os.environ.get("APP_URL", "http://localhost:18080")


@pytest.fixture(scope="session")
def gateway_url() -> str:
    """Base URL for the gateway / policy enforcement service."""
    return os.environ.get("GATEWAY_URL", "http://localhost:18000")


def _stateless_client(
    base_url: str, client_class: type[httpx.Client] = httpx.Client,
) -> httpx.Client:
    """
    Client that never carries cookies from one request to the next.

    Otherwise a login leaves a session behind, and later "no auth" or
    low-privilege requests are silently authenticated as someone else.
    """
    client = client_class(base_url=base_url, timeout=30.0)
    client.event_hooks = {"response": [lambda _response: client.cookies.clear()]}
    return client


@pytest.fixture(scope="session")
def client(app_url) -> Iterator[httpx.Client]:
    """HTTP client for the main application. Waits out rate limits."""
    with _stateless_client(app_url, _PacedClient) as c:
        yield c


@pytest.fixture(scope="session")
def raw_client(app_url) -> Iterator[httpx.Client]:
    """Application client that returns 429 as is, for rate limit and flood scenarios."""
    with _stateless_client(app_url) as c:
        yield c


@pytest.fixture(scope="session")
def allow_burst():
    """
    Before sending requests in parallel: wait until that many fit under the
    rate limit. Retrying them instead would send them one at a time.
    """
    return lambda requests: time.sleep(RATE_LIMIT_WAIT_SECONDS * requests)


@pytest.fixture(scope="session")
def gateway_client(gateway_url) -> Iterator[httpx.Client]:
    """HTTP client for the gateway service."""
    with _stateless_client(gateway_url) as c:
        yield c
