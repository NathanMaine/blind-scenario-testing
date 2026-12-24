"""
HTTP Smuggling & Host Header Attacks — Protocol-level exploitation.

Tests for:
- Host header injection (cache poisoning, password reset poisoning)
- HTTP request smuggling indicators
- Method override exploitation
- Protocol downgrade attempts
"""

import httpx
import pytest

pytestmark = pytest.mark.security


class TestHostHeaderAttacks:
    """Host header manipulation."""

    def test_host_header_injection(self, client):
        """Injected Host header should not be reflected in responses."""
        resp = client.get("/health", headers={
            "Host": "evil.attacker.com",
        })
        body = resp.text.lower()
        assert "evil.attacker.com" not in body, \
            "Injected Host header reflected in response"

    def test_x_forwarded_host_injection(self, client):
        """X-Forwarded-Host should not override trust boundary."""
        resp = client.get("/health", headers={
            "X-Forwarded-Host": "evil.attacker.com",
        })
        body = resp.text.lower()
        assert "evil.attacker.com" not in body

    def test_x_forwarded_for_not_trusted(self, client, admin_headers):
        """X-Forwarded-For should not bypass IP-based controls."""
        resp = client.get("/api/auth/me", headers={
            **admin_headers,
            "X-Forwarded-For": "10.0.0.1, 192.168.1.1",
        })
        # Should still work — XFF shouldn't break auth, but also
        # shouldn't be blindly trusted for IP binding
        assert resp.status_code in (200, 401)


class TestMethodOverride:
    """HTTP method override exploitation."""

    def test_method_override_header_ignored(self, client, admin_headers):
        """X-HTTP-Method-Override should not change method behavior."""
        # Send GET with override header trying to make it a DELETE
        resp = client.get("/api/documents", headers={
            **admin_headers,
            "X-HTTP-Method-Override": "DELETE",
        })
        # Should behave as GET, not DELETE
        assert resp.status_code == 200

    def test_method_override_query_param_ignored(self, client, admin_headers):
        """?_method=DELETE query param should not override method."""
        resp = client.get("/api/documents?_method=DELETE", headers=admin_headers)
        assert resp.status_code == 200


class TestProtocolAttacks:
    """Protocol-level attack patterns."""

    def test_transfer_encoding_chunked_confusion(self, client, admin_headers):
        """Conflicting Content-Length and Transfer-Encoding should be handled."""
        # Send request with both Content-Length and Transfer-Encoding
        # This is a classic HTTP smuggling indicator
        resp = client.post(
            "/api/chat",
            content=b'{"message": "test"}',
            headers={
                **admin_headers,
                "Content-Type": "application/json",
                "Transfer-Encoding": "chunked",
            },
        )
        # Should either process normally or reject — not crash
        assert resp.status_code in (200, 400, 411, 422)

    def test_null_origin_header(self, client):
        """Origin: null should not bypass CORS."""
        resp = client.get("/health", headers={
            "Origin": "null",
        })
        acao = resp.headers.get("access-control-allow-origin", "")
        assert acao != "null", "Origin: null reflected in ACAO"

    def test_via_header_not_leaked(self, client):
        """Via header should not expose internal proxy topology."""
        resp = client.get("/health")
        via = resp.headers.get("via", "")
        assert not via or "internal" not in via.lower()


class TestRequestSplitting:
    """HTTP request splitting / injection."""

    def test_crlf_in_header_value(self, client, admin_headers):
        """CRLF in header values should not split the request."""
        try:
            resp = client.get("/api/auth/me", headers={
                **admin_headers,
                "X-Custom": "value\r\nX-Injected: true",
            })
        except httpx.LocalProtocolError:
            pytest.skip("The HTTP client refuses CR/LF in a header, so nothing was sent")
        # If the request goes through, injected header should not appear
        assert "x-injected" not in resp.headers

    def test_crlf_in_url_path(self, client, admin_headers):
        """CRLF in URL path should be handled."""
        try:
            resp = client.get("/health%0d%0aX-Injected:%20true")
        except (httpx.RemoteProtocolError, httpx.ReadError):
            pytest.skip("The connection was closed, so there is no response to inspect")
        assert "x-injected" not in resp.headers
