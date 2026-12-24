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

import os
import time

import httpx
import pytest

from scenarios.tokens import decode, forge

pytestmark = pytest.mark.auth


class TestSessionHardening:
    """Session management security controls."""

    def test_expired_token_rejected(self, client, viewer_token):
        """
        An expired JWT should be rejected with 401. Only a correctly signed one
        shows that, so this needs the twin's CUI_AUTH_SECRET.
        """
        def status(token):
            return client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code

        header = {"alg": "HS256", "typ": "JWT"}
        # exp=0 (long expired) with an invalid signature: refused on any account.
        unsigned = forge(header, {"sub": "admin", "exp": 0}, signature="INVALID_SIGNATURE")
        assert status(unsigned) == 401

        secret = os.environ.get("CUI_AUTH_SECRET", "").encode()
        issued = decode(viewer_token)
        if not secret or issued is None:
            pytest.skip("Needs a JWT login token and CUI_AUTH_SECRET to sign an expired one")
        header, claims = {**issued[0], "alg": "HS256"}, issued[1]

        # Control: unless this is accepted, a refusal below would say nothing about expiry.
        current = forge(header, {**claims, "exp": int(time.time()) + 600}, key=secret)
        if status(current) != 200:
            pytest.skip("A token signed with CUI_AUTH_SECRET is refused, so expiry was not tested")

        # Keep the token out of assert messages: a target that accepts it would
        # turn a copy in an uploaded report into a working credential.
        code = status(forge(header, {**claims, "exp": int(time.time()) - 3600}, key=secret))
        if code != 401:
            pytest.fail(f"Expired token was not refused ({code})", pytrace=False)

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

    def test_logout_invalidates_token(self, client, admin_credentials):
        """After logout, the token should no longer be valid."""
        # Login
        login_resp = client.post("/api/auth/login", json=admin_credentials)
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
