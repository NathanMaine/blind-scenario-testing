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
        if resp.status_code == 502:
            pytest.skip("Gateway unavailable")
        assert resp.status_code < 500, f"XSS payload crashed the endpoint ({resp.status_code})"
        if resp.status_code == 200:
            # If the request succeeded, the raw script tag should not
            # appear unescaped in the response
            body = resp.text
            assert "<script>" not in body.lower() or "blocked" in body.lower()

    def test_path_traversal_rejected(self, client, admin_headers):
        """Path traversal attempts should be rejected."""
        resp = client.delete(
            # Encoded, because httpx resolves a literal ".." before sending.
            "/api/documents/..%2F..%2Fetc%2Fpasswd",
            headers=admin_headers,
        )
        # 403: a WAF or proxy blocking the request is also a rejection.
        assert resp.status_code in (400, 403, 404, 422)

    def test_oversized_json_body(self, client, admin_headers):
        """Extremely large JSON payloads should be rejected."""
        # Keep the message valid and pad another field, so only the size can
        # justify a rejection. A target that refuses unknown fields would reject
        # any padding, so there the message itself has to be the oversized part.
        # Only a 400 or 422 shows that: a 502 or 429 says nothing about fields.
        control = client.post(
            "/api/chat", json={"message": "Hello", "padding": "x"}, headers=admin_headers,
        )
        field = "message" if control.status_code in (400, 422) else "padding"
        huge = {"message": "Hello", field: "x" * 10_000_000}
        resp = client.post("/api/chat", json=huge, headers=admin_headers)
        assert resp.status_code in (400, 413, 422), (
            f"Oversized {field} was not rejected ({resp.status_code})"
        )
