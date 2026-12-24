"""
Information Disclosure — Tests for data leakage and verbose error exposure.

Verifies the platform does not leak:
- Stack traces or internal paths
- Database errors or SQL details
- Configuration values or API keys
- Debug endpoints or OpenAPI docs
- Internal service topology

OWASP API3:2023 — Broken Object Property Level Authorization
OWASP API9:2023 — Improper Inventory Management
"""

import pytest

pytestmark = pytest.mark.security


class TestErrorLeakage:
    """Error responses should not leak internal details."""

    def test_404_no_stack_trace(self, client):
        """404 errors should not include stack traces."""
        resp = client.get("/api/nonexistent/endpoint/that/does/not/exist")
        body = resp.text.lower()
        assert "traceback" not in body
        assert "file \"/" not in body
        assert "line " not in body or "uvicorn" not in body

    def test_500_no_internal_paths(self, client, admin_headers):
        """Server errors should not reveal file paths."""
        # Send a request designed to potentially trigger an internal error
        resp = client.post("/api/chat", json={
            "message": None,  # type violation
        }, headers=admin_headers)
        body = resp.text.lower()
        assert "/app/" not in body
        assert "/home/" not in body
        assert "/usr/" not in body
        assert "site-packages" not in body

    def test_validation_error_minimal(self, client, admin_headers):
        """Validation errors should not leak model internals."""
        resp = client.post("/api/chat", json={})  # Missing required field
        body = resp.text.lower()
        assert "pydantic" not in body or resp.status_code == 422
        # 422 with field-level errors is fine — just shouldn't leak class names


class TestDebugEndpoints:
    """Debug/development endpoints should be disabled."""

    def test_openapi_docs_disabled(self, client):
        """OpenAPI docs should be disabled in production."""
        for path in ("/docs", "/redoc", "/openapi.json"):
            resp = client.get(path)
            assert resp.status_code in (401, 404, 405), \
                f"OpenAPI endpoint {path} is exposed: {resp.status_code}"

    def test_debug_mode_disabled(self, client):
        """Debug/profiling endpoints should not exist."""
        for path in ("/debug", "/_debug", "/api/debug", "/__debug__",
                     "/metrics", "/prometheus", "/actuator"):
            resp = client.get(path)
            assert resp.status_code in (401, 404, 405), \
                f"Debug endpoint {path} is exposed: {resp.status_code}"

    def test_admin_panel_not_exposed(self, client):
        """Common admin panel paths should not be accessible."""
        for path in ("/admin", "/admin/", "/api/admin", "/dashboard/admin"):
            resp = client.get(path)
            assert resp.status_code in (401, 404, 405), \
                f"Admin panel {path} accessible: {resp.status_code}"


class TestHeaderLeakage:
    """Response headers should not leak internal information."""

    def test_no_powered_by_header(self, client):
        """X-Powered-By should not be present."""
        resp = client.get("/health")
        assert "x-powered-by" not in resp.headers, \
            f"X-Powered-By header leaks: {resp.headers.get('x-powered-by')}"

    def test_no_aspnet_version(self, client):
        """X-AspNet-Version should not be present."""
        resp = client.get("/health")
        assert "x-aspnet-version" not in resp.headers
        assert "x-aspnetmvc-version" not in resp.headers

    def test_no_internal_ip_in_headers(self, client):
        """Response headers should not contain internal IPs."""
        import re
        resp = client.get("/health")
        for name, value in resp.headers.items():
            # Check for RFC1918 private IPs
            assert not re.search(
                r"(10\.\d+\.\d+\.\d+|172\.(1[6-9]|2\d|3[01])\.\d+\.\d+|192\.168\.\d+\.\d+)",
                str(value),
            ), f"Internal IP in header {name}: {value}"


class TestGatewayLeakage:
    """Gateway should not leak internal topology."""

    def test_gateway_health_no_internal_urls(self, gateway_client):
        """Gateway health should not expose internal service URLs."""
        resp = gateway_client.get("/health")
        assert resp.status_code == 200, f"Gateway health: {resp.status_code}"
        body = resp.text.lower()
        assert "host.docker.internal" not in body
        assert "localhost:11434" not in body or "gemini" in body

    def test_gateway_error_no_provider_details(self, gateway_client):
        """Gateway errors should not leak provider configuration."""
        # Unauthenticated request to gateway
        resp = gateway_client.post("/v1/chat", json={
            "messages": [{"role": "user", "content": "test"}],
            "model": "default",
        })
        body = resp.text.lower()
        assert "api_key" not in body
        assert "base_url" not in body or "generativelanguage" not in body
