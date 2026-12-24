"""
Authorization — Privilege Escalation Scenarios

Attempts to bypass authorization using forged tokens and cross-role access.
"""

import pytest

from scenarios.tokens import forge

pytestmark = pytest.mark.authz


class TestPrivilegeEscalation:
    """Verify the system rejects privilege escalation attempts."""

    def test_forged_jwt_rejected(self, client, forgery_bases):
        """A tampered/forged JWT should be rejected with 401."""
        for header, claims in forgery_bases:
            token = forge({**header, "alg": "HS256"}, claims, signature="FORGED_SIGNATURE_HERE")
            resp = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
            assert resp.status_code == 401, "Token with a forged signature was accepted"

    def test_viewer_on_admin_endpoint(self, client, viewer_headers):
        """Viewer token used on admin-only endpoint should return 403."""
        # Customize: replace with an admin-only endpoint
        resp = client.post("/api/auth/users", json={
            "username": "escalation_test",
            "password": "TestPass14chars!",
            "role": "viewer",
        }, headers=viewer_headers)
        assert resp.status_code == 403
