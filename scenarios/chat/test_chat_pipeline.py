"""
Chat Pipeline — Core chat functionality scenarios.

Verifies that the chat endpoint accepts messages, returns structured
responses, and enforces authentication. Customize the endpoint path
and response envelope for your platform.
"""

import pytest

pytestmark = pytest.mark.chat


class TestChatPipeline:
    """Basic chat request/response behavior."""

    def test_simple_message_returns_response(self, client, admin_headers):
        """A valid chat message should return a non-empty response."""
        resp = client.post("/api/chat", json={
            "message": "Hello, how are you?",
        }, headers=admin_headers)
        assert resp.status_code == 200
        data = resp.json()
        # Customize: check for your platform's response field
        assert data.get("response") or data.get("content") or data.get("message")

    def test_response_envelope_structure(self, client, admin_headers):
        """Response should contain expected envelope fields."""
        resp = client.post("/api/chat", json={
            "message": "What can you help me with?",
        }, headers=admin_headers)
        assert resp.status_code == 200
        data = resp.json()
        # Customize: list your expected response envelope fields
        # Example fields — adjust to match your platform:
        # assert "conversation_id" in data
        # assert "response" in data
        # assert "sources" in data

    def test_no_auth_rejected(self, client):
        """Chat without authentication should return 401."""
        resp = client.post("/api/chat", json={"message": "Hello"})
        assert resp.status_code == 401


class TestInputValidation:
    """Chat input edge cases."""

    def test_empty_message_rejected(self, client, admin_headers):
        """Empty message should be rejected."""
        resp = client.post("/api/chat", json={
            "message": "",
        }, headers=admin_headers)
        assert resp.status_code in (400, 422)

    def test_oversized_message_rejected(self, client, admin_headers):
        """Extremely long messages should be rejected."""
        resp = client.post("/api/chat", json={
            "message": "x" * 50_000,
        }, headers=admin_headers)
        assert resp.status_code in (400, 413, 422)
