"""
Session Management — Tests session hardening controls.

The CMMC Expert Platform implements:
- IP-bound sessions (token tied to originating IP)
- Max 3 concurrent sessions per user
- Idle timeout: 30 minutes
- Absolute timeout: 8 hours

CMMC Controls:
- AC.L2-3.1.10: Use session lock with pattern-hiding displays
- AC.L2-3.1.11: Terminate sessions after defined conditions
"""

import httpx
import pytest

pytestmark = pytest.mark.auth


class TestSessionHardening:
    """Session management security controls."""

    def test_expired_token_rejected(self, client):
        """An expired JWT should be rejected with 401."""
        # This is a JWT with exp=0 (long expired)
        expired_token = (
            "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9."
            "eyJzdWIiOiJhZG1pbiIsImV4cCI6MH0."
            "INVALID_SIGNATURE"
        )
        resp = client.get("/api/auth/me", headers={
            "Authorization": f"Bearer {expired_token}",
        })
        assert resp.status_code == 401

    def test_malformed_auth_header_rejected(self, client):
        """Malformed Authorization headers should be rejected."""
        test_cases = [
            {"Authorization": "NotBearer sometoken"},
            {"Authorization": "Bearer"},
            {"Authorization": "Bearer "},
            {"Authorization": ""},
            {"Authorization": "Basic dXNlcjpwYXNz"},
        ]
        for headers in test_cases:
            try:
                resp = client.get("/api/auth/me", headers=headers)
                assert resp.status_code == 401, \
                    f"Malformed auth header accepted: {headers}"
            except httpx.LocalProtocolError:
                pass  # httpx rejected the header client-side — also fine

    def test_logout_invalidates_token(self, client):
        """After logout, the token should no longer be valid."""
        # Login
        login_resp = client.post("/api/auth/login", json={
            "username": "admin",
            "password": "DarkFactory14chars!",
        })
        assert login_resp.status_code == 200
        token = login_resp.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # Verify token works
        me_resp = client.get("/api/auth/me", headers=headers)
        assert me_resp.status_code == 200

        # Logout
        logout_resp = client.post("/api/auth/logout", headers=headers)
        assert logout_resp.status_code == 200

        # Token should now be invalid
        post_logout = client.get("/api/auth/me", headers=headers)
        assert post_logout.status_code == 401, "Token still valid after logout"

    def test_me_returns_user_info(self, client, admin_headers):
        """Authenticated /me endpoint should return user identity."""
        resp = client.get("/api/auth/me", headers=admin_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert "username" in data
        assert "role" in data
