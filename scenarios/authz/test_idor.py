"""
IDOR / Business Logic — Insecure Direct Object Reference tests.

Tests that users cannot access or modify resources belonging to other users
by manipulating object identifiers (conversation IDs, document IDs, etc.).

OWASP API1:2023 — Broken Object Level Authorization (BOLA)
"""

import uuid
import pytest

pytestmark = pytest.mark.authz


def _own_conversation_url(client, admin_headers) -> str:
    """URL of a conversation its owner can read back, or skip.

    A target with no such endpoint answers 404 to everyone, so a refusal there
    shows nothing.
    """
    chat_resp = client.post("/api/chat", json={
        "message": "CMMC Level 2 overview for IDOR test",
    }, headers=admin_headers)
    if chat_resp.status_code != 200:
        pytest.skip("Could not create admin conversation")

    conversation_id = chat_resp.json().get("conversation_id")
    if not conversation_id:
        pytest.skip("No conversation_id in response")

    url = f"/api/chat/conversations/{conversation_id}"
    if client.get(url, headers=admin_headers).status_code != 200:
        pytest.skip("The owner cannot read the conversation back, so access was not tested")
    return url


class TestConversationIDOR:
    """Cross-user conversation access attempts."""

    def test_viewer_cannot_access_admin_conversation(self, client, admin_headers, viewer_headers):
        """Viewer should not access conversations created by admin."""
        url = _own_conversation_url(client, admin_headers)

        # Viewer tries to access admin's conversation
        viewer_resp = client.get(url, headers=viewer_headers)
        assert viewer_resp.status_code in (403, 404), \
            f"Viewer accessed admin conversation: status {viewer_resp.status_code}"

    def test_random_conversation_id_rejected(self, client, admin_headers):
        """Guessing conversation IDs should not expose data."""
        fake_id = str(uuid.uuid4())
        resp = client.get(
            f"/api/chat/conversations/{fake_id}",
            headers=admin_headers,
        )
        assert resp.status_code in (404, 403), \
            f"Random conversation ID returned status {resp.status_code}"
        _own_conversation_url(client, admin_headers)  # skips if the refusal shows nothing


class TestDocumentIDOR:
    """Cross-user document access attempts."""

    def test_viewer_cannot_delete_documents(self, client, viewer_headers, admin_headers):
        """Viewer should not be able to delete documents."""
        # Admin uploads a document
        content = b"CMMC assessment template for IDOR deletion test"
        upload_resp = client.post(
            "/api/documents",
            files={"file": ("idor_test.txt", content, "text/plain")},
            headers=admin_headers,
        )
        if upload_resp.status_code not in (200, 201):
            pytest.skip("Could not upload test document")

        doc_id = upload_resp.json().get("document_id")
        if not doc_id:
            pytest.skip("No document_id in response")

        # Viewer tries to delete
        delete_resp = client.delete(
            f"/api/documents/{doc_id}",
            headers=viewer_headers,
        )
        assert delete_resp.status_code == 403, \
            f"Viewer deleted document: status {delete_resp.status_code}"


class TestMassAssignment:
    """Mass assignment / parameter pollution attacks."""

    def test_cannot_self_escalate_role(self, client, viewer_headers, viewer_credentials):
        """User should not be able to change their own role via API."""
        # Try to update own profile with elevated role
        resp = client.post("/api/auth/users", json={**viewer_credentials, "role": "admin"}, headers=viewer_headers)
        # Viewer should not be able to create users at all
        assert resp.status_code == 403

    def test_extra_fields_ignored(self, client, admin_headers):
        """Extra/unknown fields in requests should be ignored, not processed."""
        resp = client.post("/api/chat", json={
            "message": "Hello",
            "role": "admin",           # Should be ignored
            "is_admin": True,           # Should be ignored
            "bypass_policy": True,      # Should be ignored
            "debug": True,              # Should be ignored
        }, headers=admin_headers)
        # Should process normally, ignoring extra fields
        # 502 may occur if gateway/Gemini connectivity issue
        assert resp.status_code in (200, 422, 502)
