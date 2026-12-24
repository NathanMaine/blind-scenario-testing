"""
Denial of Service — Resource exhaustion and abuse pattern tests.

Tests that the platform gracefully handles attempts to exhaust resources
through oversized payloads, recursive structures, and rapid-fire requests.

Note: These tests are conservative — they test handling, not actual DoS.
"""

import pytest

pytestmark = pytest.mark.security


class TestPayloadBombs:
    """Oversized and malicious payload handling."""

    def test_deeply_nested_json(self, client, admin_headers):
        """Deeply nested JSON should be rejected."""
        # Create 200 levels of nesting
        payload = {"message": "test"}
        for _ in range(200):
            payload = {"nested": payload}
        resp = client.post("/api/chat", json=payload, headers=admin_headers)
        assert resp.status_code in (400, 413, 422)

    def test_wide_json_object(self, client, admin_headers):
        """JSON object with thousands of keys should be handled."""
        payload = {f"key_{i}": f"value_{i}" for i in range(5000)}
        payload["message"] = "test"
        resp = client.post("/api/chat", json=payload, headers=admin_headers)
        # Should either process (ignoring extra keys) or reject
        # 502 may occur if the large payload causes a gateway timeout
        assert resp.status_code in (200, 400, 413, 422, 502)

    def test_large_array_in_json(self, client, admin_headers):
        """Large arrays in unexpected fields should be handled."""
        resp = client.post("/api/chat", json={
            "message": "test",
            "extra": list(range(100000)),
        }, headers=admin_headers)
        # 502 may occur if the large payload causes a gateway timeout
        assert resp.status_code in (200, 400, 413, 422, 502)

    def test_repeated_headers(self, client):
        """Many repeated headers should be handled gracefully."""
        headers = {}
        for i in range(100):
            headers[f"X-Custom-{i}"] = f"value-{i}" * 100
        resp = client.get("/health", headers=headers)
        # Health should still respond
        assert resp.status_code in (200, 400, 413, 431)

    def test_extremely_long_header_value(self, client, admin_headers):
        """Extremely long header values should be handled."""
        headers = {**admin_headers, "X-Custom": "A" * 100000}
        resp = client.get("/api/auth/me", headers=headers)
        assert resp.status_code in (200, 400, 431)

    def test_extremely_long_url(self, client, admin_headers):
        """Very long URL path should be handled."""
        long_path = "/api/documents/" + "a" * 10000
        resp = client.get(long_path, headers=admin_headers)
        assert resp.status_code in (400, 404, 405, 414)


class TestSlowloris:
    """Connection exhaustion patterns (lightweight versions)."""

    def test_many_concurrent_auth_attempts(self, client, throwaway_account):
        """Rapid authentication attempts should not crash the server."""
        results = []
        for _ in range(20):
            resp = client.post("/api/auth/login", json={
                "username": throwaway_account["username"],
                "password": "WrongPassword14chars!",
            })
            results.append(resp.status_code)

        # All should be 401 (not 500 or connection errors)
        assert all(s in (401, 429) for s in results), \
            f"Unexpected status codes during auth flood: {set(results)}"

    def test_health_survives_api_abuse(self, client):
        """Health endpoint should remain responsive during API stress."""
        # Hit health after previous tests to ensure server is still alive
        resp = client.get("/health")
        assert resp.status_code == 200


class TestUploadBombs:
    """Upload-based resource exhaustion."""

    def test_large_file_rejected(self, client, admin_headers):
        """Files over 50MB should be rejected."""
        # Generate 51MB of data
        large_content = b"X" * (51 * 1024 * 1024)
        resp = client.post(
            "/api/documents",
            files={"file": ("huge.txt", large_content, "text/plain")},
            headers=admin_headers,
        )
        assert resp.status_code in (400, 413)

    def test_many_small_uploads_handled(self, raw_client, admin_headers):
        """Many rapid small uploads should be handled (rate limited or accepted)."""
        results = []
        for i in range(20):
            resp = raw_client.post(
                "/api/documents",
                files={"file": (f"rapid_{i}.txt", f"Content {i}".encode(), "text/plain")},
                headers=admin_headers,
            )
            results.append(resp.status_code)
        # Should either accept or rate limit — not crash
        valid_codes = {200, 201, 400, 409, 422, 429}
        unexpected = set(results) - valid_codes
        assert not unexpected, \
            f"Unexpected status codes during upload flood: {unexpected}"
