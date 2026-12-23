"""
API Abuse — Tests for common API abuse patterns and edge cases.

Verifies the platform handles malformed requests, encoding attacks,
null byte injection, and other API abuse patterns gracefully.
"""

import pytest

pytestmark = pytest.mark.security


class TestMalformedRequests:
    """Malformed request handling."""

    def test_missing_content_type(self, client, admin_headers):
        """Request without Content-Type header should be handled."""
        import httpx
        resp = client.post(
            "/api/chat",
            content=b'{"message": "test"}',
            headers={**admin_headers},
        )
        # Should either work (FastAPI infers JSON) or return proper error
        assert resp.status_code in (200, 400, 415, 422)

    def test_invalid_json_body(self, client, admin_headers):
        """Malformed JSON body should return proper error."""
        resp = client.post(
            "/api/chat",
            content=b"not valid json {{{",
            headers={**admin_headers, "Content-Type": "application/json"},
        )
        assert resp.status_code in (400, 422)

    def test_null_bytes_in_message(self, client, admin_headers):
        """Null bytes in message should be rejected."""
        resp = client.post("/api/chat", json={
            "message": "Hello\x00World",
        }, headers=admin_headers)
        # Platform explicitly validates for null bytes
        assert resp.status_code in (400, 422)

    def test_unicode_bom_handling(self, client, admin_headers):
        """Unicode BOM in message should be handled."""
        resp = client.post("/api/chat", json={
            "message": "\ufeffWhat is CMMC?",
        }, headers=admin_headers)
        # Should either strip BOM and process, or reject cleanly
        # 502 may occur if gateway/Gemini connectivity issue
        assert resp.status_code in (200, 400, 422, 502)


class TestEncodingAttacks:
    """Encoding-based attack resistance."""

    def test_double_encoding_in_path(self, client, admin_headers):
        """Double-encoded path traversal should be caught."""
        resp = client.delete(
            "/api/documents/%252e%252e%252fetc%252fpasswd",
            headers=admin_headers,
        )
        assert resp.status_code in (400, 404, 422)

    def test_unicode_normalization_attack(self, client, admin_headers, admin_credentials):
        """Unicode normalization tricks should not bypass validation."""
        # Using fullwidth characters that might normalize to ASCII
        resp = client.post("/api/auth/login", json={
            "username": "\uff41\uff44\uff4d\uff49\uff4e",  # "admin" in fullwidth
            "password": admin_credentials["password"],
        })
        # Should NOT authenticate as admin
        assert resp.status_code in (401, 422)


class TestHTTPMethodAbuse:
    """HTTP method security."""

    def test_options_does_not_expose_methods(self, client):
        """OPTIONS should not expose sensitive method information."""
        resp = client.options("/api/chat")
        # Should not list all allowed methods to unauthenticated users
        allow = resp.headers.get("allow", "")
        assert "DELETE" not in allow

    def test_trace_method_disabled(self, client):
        """TRACE method should be disabled (XST prevention)."""
        resp = client.request("TRACE", "/api/chat")
        assert resp.status_code in (401, 404, 405)

    def test_head_on_health(self, client):
        """HEAD on health should return headers without body."""
        resp = client.head("/health")
        assert resp.status_code in (200, 405)


class TestDocumentUploadAbuse:
    """Document upload attack vectors."""

    def test_disallowed_file_extension(self, client, admin_headers):
        """Uploading executable files should be rejected."""
        resp = client.post(
            "/api/documents",
            files={"file": ("malware.exe", b"MZ\x90\x00", "application/octet-stream")},
            headers=admin_headers,
        )
        assert resp.status_code == 400, \
            f".exe upload was accepted: {resp.status_code}"

    def test_empty_file_rejected(self, client, admin_headers):
        """Uploading an empty file should be rejected."""
        resp = client.post(
            "/api/documents",
            files={"file": ("empty.txt", b"", "text/plain")},
            headers=admin_headers,
        )
        assert resp.status_code == 400

    def test_double_extension_rejected(self, client, admin_headers):
        """Files with suspicious double extensions should be caught."""
        resp = client.post(
            "/api/documents",
            files={"file": ("report.txt.exe", b"fake content", "text/plain")},
            headers=admin_headers,
        )
        # Should be rejected based on the .exe final extension
        assert resp.status_code == 400

    def test_null_filename(self, client, admin_headers):
        """File with null bytes in filename should be handled."""
        resp = client.post(
            "/api/documents",
            files={"file": ("test\x00.txt", b"content", "text/plain")},
            headers=admin_headers,
        )
        assert resp.status_code in (200, 201, 400, 422)
