"""
Password Policy — Tests password strength enforcement.

The CMMC Expert Platform requires:
- Minimum 14 characters (NIST 800-171 3.5.7)
- Last 12 passwords tracked for reuse prevention (3.5.8)
- Bcrypt hashing

CMMC Controls:
- IA.L2-3.5.7: Enforce minimum password complexity
- IA.L2-3.5.8: Prohibit password reuse for a specified number of generations
"""

import uuid
import pytest

pytestmark = pytest.mark.auth


class TestPasswordPolicy:
    """Password strength and policy enforcement."""

    def test_short_password_rejected_on_create(self, client, admin_headers):
        """User creation with password < 14 characters should be rejected."""
        resp = client.post("/api/auth/users", json={
            "username": f"short_pw_{uuid.uuid4().hex[:6]}",
            "password": "Short123!",  # Only 9 chars
            "role": "viewer",
        }, headers=admin_headers)
        assert resp.status_code in (400, 422), \
            f"Short password accepted: status {resp.status_code}"

    def test_minimum_length_password_accepted(self, client, admin_headers):
        """User creation with exactly 14-character password should succeed."""
        username = f"minlen_{uuid.uuid4().hex[:6]}"
        resp = client.post("/api/auth/users", json={
            "username": username,
            "password": "Exactly14chars",  # Exactly 14 chars
            "role": "viewer",
        }, headers=admin_headers)
        assert resp.status_code in (200, 201), \
            f"14-char password rejected: {resp.status_code} {resp.text}"

    def test_empty_password_rejected(self, client, admin_headers):
        """User creation with empty password should fail validation."""
        resp = client.post("/api/auth/users", json={
            "username": f"empty_pw_{uuid.uuid4().hex[:6]}",
            "password": "",
            "role": "viewer",
        }, headers=admin_headers)
        assert resp.status_code in (400, 422)

    def test_change_password_enforces_policy(self, client, admin_headers):
        """Password change should enforce the same 14-char minimum."""
        # First create a user to test password change on
        username = f"chpw_{uuid.uuid4().hex[:6]}"
        create_resp = client.post("/api/auth/users", json={
            "username": username,
            "password": "OriginalPass14chars!",
            "role": "viewer",
        }, headers=admin_headers)
        if create_resp.status_code not in (200, 201):
            pytest.skip(f"Could not create test user: {create_resp.status_code}")

        # Login as the new user
        login_resp = client.post("/api/auth/login", json={
            "username": username,
            "password": "OriginalPass14chars!",
        })
        if login_resp.status_code != 200:
            pytest.skip("Could not login as test user")
        token = login_resp.json()["access_token"]
        user_headers = {"Authorization": f"Bearer {token}"}

        # Try to change to a short password
        change_resp = client.post("/api/auth/change-password", json={
            "current_password": "OriginalPass14chars!",
            "new_password": "Short1!",  # Too short
        }, headers=user_headers)
        assert change_resp.status_code in (400, 422), \
            f"Short password accepted on change: {change_resp.status_code}"
