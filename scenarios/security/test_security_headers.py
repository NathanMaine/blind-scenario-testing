"""
Security — HTTP Security Header Scenarios

Verifies that security-critical HTTP headers are properly set.
These are baseline checks applicable to most web applications.
"""

import pytest

pytestmark = pytest.mark.security


class TestSecurityHeaders:
    """HTTP response header hardening."""

    def test_no_cors_wildcard(self, client, admin_headers):
        """Access-Control-Allow-Origin must not admit an arbitrary origin."""
        # Many servers send CORS headers only when the request has an Origin.
        untrusted = "https://untrusted.invalid"
        resp = client.get("/health", headers={"Origin": untrusted})
        origin = resp.headers.get("access-control-allow-origin", "")
        assert origin != "*", "CORS allows all origins"
        assert origin != untrusted, "CORS reflects any origin"

    def test_content_type_options(self, client, admin_headers):
        """X-Content-Type-Options should be 'nosniff'."""
        resp = client.get("/health")
        assert resp.headers.get("x-content-type-options", "").lower() == "nosniff"

    def test_frame_options(self, client, admin_headers):
        """X-Frame-Options should be DENY or SAMEORIGIN."""
        resp = client.get("/health")
        frame = resp.headers.get("x-frame-options", "").upper()
        assert frame in ("DENY", "SAMEORIGIN"), f"X-Frame-Options is '{frame}'"

    def test_server_header_no_version(self, client, admin_headers):
        """Server header should not leak version information."""
        resp = client.get("/health")
        server = resp.headers.get("server", "")
        import re
        assert not re.search(r"\d+\.\d+", server), \
            f"Server header leaks version: '{server}'"
