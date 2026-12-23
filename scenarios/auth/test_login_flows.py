"""
Authentication — Login Flow Scenarios

These tests verify that the login endpoint behaves correctly for valid
credentials, invalid credentials, and edge cases. Customize the endpoint
paths and expected responses for your platform.
"""

import pytest

pytestmark = pytest.mark.auth


class TestLoginFlows:
    """Core login behavior."""

    def test_valid_login_returns_token(self, client, admin_credentials):
        """Successful login should return an access token."""
        resp = client.post("/api/auth/login", json=admin_credentials)
        assert resp.status_code == 200
        data = resp.json()
        assert "access_token" in data

    def test_wrong_password_rejected(self, client, admin_credentials):
        """Invalid password should return 401."""
        resp = client.post("/api/auth/login", json={
            "username": admin_credentials["username"],
            "password": "WrongPassword123!",
        })
        assert resp.status_code == 401

    def test_nonexistent_user_rejected(self, client):
        """Login with a user that doesn't exist should return 401."""
        resp = client.post("/api/auth/login", json={
            "username": "nobody_here",
            "password": "DoesntMatter123!",
        })
        assert resp.status_code == 401

    def test_empty_username_rejected(self, client):
        """Empty username should be rejected (400 or 422)."""
        resp = client.post("/api/auth/login", json={
            "username": "",
            "password": "SomePassword123!",
        })
        assert resp.status_code in (400, 401, 422)

    def test_empty_password_rejected(self, client, admin_credentials):
        """Empty password should be rejected (400 or 422)."""
        resp = client.post("/api/auth/login", json={
            "username": admin_credentials["username"],
            "password": "",
        })
        assert resp.status_code in (400, 401, 422)
