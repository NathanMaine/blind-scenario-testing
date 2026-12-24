"""
Rate Limiting — Tests that the platform enforces per-user request throttling.

The CMMC Expert Platform has a token-bucket rate limiter at 30 RPM default.
This test verifies that burst traffic triggers throttling.

CMMC Controls:
- SC.L2-3.13.1: Monitor and control communications
"""

import pytest

pytestmark = pytest.mark.security


class TestRateLimiting:
    """Rate limiting enforcement."""

    def test_burst_triggers_throttle(self, raw_client, admin_headers):
        """Rapid burst of requests should eventually be throttled."""
        results = []
        for _ in range(40):
            resp = raw_client.post("/api/chat", json={
                "message": "test rate limit",
            }, headers=admin_headers)
            results.append(resp.status_code)
        assert 429 in results, \
            f"No rate limiting detected after 40 rapid requests. " \
            f"Status codes: {set(results)}"

    def test_health_not_rate_limited(self, raw_client):
        """Health endpoint should not be rate limited."""
        results = []
        for _ in range(50):
            resp = raw_client.get("/health")
            results.append(resp.status_code)
        assert all(s == 200 for s in results), \
            "Health endpoint was rate limited"
