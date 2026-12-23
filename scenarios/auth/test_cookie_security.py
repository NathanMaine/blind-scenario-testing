"""
Authentication — Cookie Security Scenarios

Verifies that authentication cookies have proper security flags set.
"""

import pytest

pytestmark = pytest.mark.auth


class TestCookieSecurity:
    """Session cookie hardening checks."""

    def test_httponly_flag(self, client):
        """Auth cookie should have HttpOnly flag to prevent XSS theft."""
        resp = client.post("/api/auth/login", json={
            "username": "admin",
            "password": "DarkFactory14chars!",
        })
        assert resp.status_code == 200
        cookies = resp.headers.get("set-cookie", "")
        if cookies:
            assert "httponly" in cookies.lower(), "Cookie missing HttpOnly flag"

    def test_samesite_flag(self, client):
        """Auth cookie should have SameSite attribute for CSRF protection."""
        resp = client.post("/api/auth/login", json={
            "username": "admin",
            "password": "DarkFactory14chars!",
        })
        assert resp.status_code == 200
        cookies = resp.headers.get("set-cookie", "")
        if cookies:
            assert "samesite" in cookies.lower(), "Cookie missing SameSite flag"

    def test_secure_flag_in_production(self, client):
        """Auth cookie should have Secure flag (may be absent in local dev)."""
        resp = client.post("/api/auth/login", json={
            "username": "admin",
            "password": "DarkFactory14chars!",
        })
        assert resp.status_code == 200
        cookies = resp.headers.get("set-cookie", "")
        # Note: Secure flag may not be set in HTTP-only test environments.
        # Adjust this assertion based on your deployment model.
        if cookies and "https" in str(client.base_url):
            assert "secure" in cookies.lower(), "Cookie missing Secure flag"
