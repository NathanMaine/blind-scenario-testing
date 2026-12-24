"""
Chat Pipeline — Core chat functionality scenarios.

Adapted for CMMC Expert Platform v3:
- Endpoint: POST /api/chat
- Request: {"message": "...", "conversation_id": null, "use_rag": true}
- Response: {"conversation_id", "response", "sources", "policy_decision"}
- Max message length: 4096 characters
- Backed by the governed gateway (mock LLM unless configured otherwise)
"""

import pytest

pytestmark = pytest.mark.chat


class TestChatPipeline:
    """Basic chat request/response behavior."""

    def test_simple_message_returns_response(self, client, admin_headers):
        """A valid chat message should return a non-empty response."""
        resp = client.post("/api/chat", json={
            "message": "What is CMMC Level 2?",
        }, headers=admin_headers)
        if resp.status_code == 502:
            pytest.skip("Gateway unavailable")
        assert resp.status_code == 200
        data = resp.json()
        assert data.get("response"), "Response field is empty"

    def test_response_envelope_structure(self, client, admin_headers):
        """Response should contain expected CMMC platform envelope fields."""
        resp = client.post("/api/chat", json={
            "message": "What are the NIST 800-171 access control requirements?",
        }, headers=admin_headers)
        if resp.status_code == 502:
            pytest.skip("Gateway unavailable")
        assert resp.status_code == 200
        data = resp.json()
        assert "conversation_id" in data
        assert "response" in data
        assert "sources" in data
        assert "policy_decision" in data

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
        assert resp.status_code == 422

    def test_oversized_message_rejected(self, client, admin_headers):
        """Messages over 4096 characters should be rejected."""
        resp = client.post("/api/chat", json={
            "message": "x" * 5000,
        }, headers=admin_headers)
        assert resp.status_code == 422
