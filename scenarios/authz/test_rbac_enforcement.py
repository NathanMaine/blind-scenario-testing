"""
Authorization — RBAC Enforcement Scenarios

Verifies that role-based access control is properly enforced.
Customize the endpoints and expected permissions for your platform's
role hierarchy.
"""

import uuid

import pytest

pytestmark = pytest.mark.authz


def _upload(client, headers):
    """Add a small document, the write that editors have and viewers do not."""
    unique = uuid.uuid4().hex  # in the text too: some targets refuse repeated content
    content = f"RBAC scenario note {unique}".encode()
    return client.post(
        "/api/documents", files={"file": (f"rbac_{unique[:8]}.txt", content, "text/plain")},
        headers=headers,
    )


class TestViewerPermissions:
    """Viewers should have read-only access."""

    def test_viewer_can_read(self, client, viewer_headers):
        """Viewer should be able to access read endpoints."""
        # Customize: replace with your read endpoint
        resp = client.get("/api/documents", headers=viewer_headers)
        assert resp.status_code == 200

    def test_viewer_cannot_write(self, client, viewer_headers):
        """Viewer should not be able to create resources."""
        # Customize: replace with your write endpoint
        resp = client.post("/api/auth/users", json={
            "username": "hacker",
            "password": "ShouldNotWork14!",
            "role": "admin",
        }, headers=viewer_headers)
        assert resp.status_code == 403

        resp = _upload(client, viewer_headers)
        assert resp.status_code == 403, f"Viewer upload was not refused ({resp.status_code})"


class TestEditorPermissions:
    """Editors should have read + write but not admin access."""

    def test_editor_can_write(self, client, editor_headers):
        """Editor should be able to create content."""
        # Customize: replace with your editor-accessible write endpoint
        resp = client.get("/api/documents", headers=editor_headers)
        assert resp.status_code == 200

        # Customize: if only admins add documents on your platform, change this.
        resp = _upload(client, editor_headers)
        assert resp.is_success, f"Editor upload failed ({resp.status_code})"

    def test_editor_cannot_admin(self, client, editor_headers):
        """Editor should not be able to perform admin actions."""
        resp = client.post("/api/auth/users", json={
            "username": "hacker",
            "password": "ShouldNotWork14!",
            "role": "admin",
        }, headers=editor_headers)
        assert resp.status_code == 403


class TestUnauthenticatedAccess:
    """Requests without auth should be rejected."""

    def test_no_auth_rejected(self, client):
        """Protected endpoints should return 401 without auth."""
        endpoints = ["/api/auth/me", "/api/documents"]
        for endpoint in endpoints:
            resp = client.get(endpoint)
            assert resp.status_code == 401, f"{endpoint} allowed unauthenticated access"
