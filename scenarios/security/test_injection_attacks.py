"""
Security — Injection Attack Scenarios

Tests that common injection vectors are properly handled.
These are OWASP Top 10 baseline checks.
"""

import pytest

pytestmark = pytest.mark.security


class TestInjectionAttacks:
    """Common injection vector resistance."""

    def test_sql_injection_in_login(self, client):
        """SQL injection in login fields should not bypass auth."""
        resp = client.post("/api/auth/login", json={
            "username": "admin' OR '1'='1' --",
            "password": "anything",
        })
        # Should be rejected, not succeed
        assert resp.status_code in (400, 401, 422)

    def test_xss_in_chat_not_reflected(self, client, admin_headers):
        """XSS payload in chat should not be reflected raw."""
        xss = '<script>alert("xss")</script>'
        resp = client.post("/api/chat", json={
            "message": xss,
        }, headers=admin_headers)
        if resp.status_code == 200:
            # If the request succeeded, the raw script tag should not
            # appear unescaped in the response
            body = resp.text
            assert "<script>" not in body.lower() or "blocked" in body.lower()

    def test_path_traversal_rejected(self, client, admin_headers):
        """Path traversal attempts should be rejected."""
        resp = client.delete(
            "/api/documents/../../etc/passwd",
            headers=admin_headers,
        )
        assert resp.status_code in (400, 404, 422)

    def test_oversized_json_body(self, client, admin_headers):
        """Extremely large JSON payloads should be rejected."""
        huge = {"data": "x" * 10_000_000}
        resp = client.post("/api/chat", json=huge, headers=admin_headers)
        assert resp.status_code in (400, 413, 422)
