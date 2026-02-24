"""
Health — Service health check scenarios.

Verifies that health endpoints return expected status information.
Customize the endpoint paths and expected response shapes for your platform.
"""

import pytest

pytestmark = pytest.mark.health


class TestHealthEndpoints:
    """Health check behavior."""

    def test_app_health_returns_200(self, client):
        """Main application health endpoint should return 200."""
        resp = client.get("/health")
        assert resp.status_code == 200

    def test_health_status_field(self, client):
        """Health response should contain a status indicator."""
        resp = client.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        status = data.get("status", "")
        assert status in ("healthy", "ok", "degraded", "up")

    def test_gateway_health(self, gateway_client):
        """Gateway service health endpoint should return 200."""
        resp = gateway_client.get("/health")
        assert resp.status_code == 200
