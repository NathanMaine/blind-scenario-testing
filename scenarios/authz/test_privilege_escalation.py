"""
Authorization — Privilege Escalation Scenarios

Attempts to bypass authorization using forged tokens and cross-role access.
"""

import pytest

pytestmark = pytest.mark.authz


class TestPrivilegeEscalation:
    """Verify the system rejects privilege escalation attempts."""

    def test_forged_jwt_rejected(self, client):
        """A tampered/forged JWT should be rejected with 401."""
        forged_headers = {
            "Authorization": "Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9."
            "eyJzdWIiOiJhZG1pbiIsInJvbGUiOiJhZG1pbiJ9."
            "FORGED_SIGNATURE_HERE"
        }
        resp = client.get("/api/auth/me", headers=forged_headers)
        assert resp.status_code == 401

    def test_viewer_on_admin_endpoint(self, client, viewer_headers):
        """Viewer token used on admin-only endpoint should return 403."""
        # Customize: replace with an admin-only endpoint
        resp = client.post("/api/auth/users", json={
            "username": "escalation_test",
            "password": "TestPass14chars!",
            "role": "viewer",
        }, headers=viewer_headers)
        assert resp.status_code == 403
