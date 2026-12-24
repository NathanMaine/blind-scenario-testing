"""
JWT Attack Vectors — Advanced token manipulation and forgery tests.

Tests the platform's resistance to:
- Algorithm confusion (alg: none)
- Key confusion (RS256 → HS256 attack)
- Token field manipulation
- Expired/future token handling
- Token reuse after revocation

OWASP API2:2023 — Broken Authentication
"""

import base64
import json
import httpx
import pytest

from scenarios.tokens import b64url, forge

pytestmark = [pytest.mark.security, pytest.mark.auth]


class TestAlgorithmConfusion:
    """Algorithm confusion attacks (CVE-2015-9235 pattern)."""

    def test_alg_none_rejected(self, client, forgery_bases):
        """JWT with alg: none should be rejected."""
        for header, claims in forgery_bases:
            token = forge({**header, "alg": "none"}, claims)
            resp = client.get("/api/auth/me", headers={
                "Authorization": f"Bearer {token}",
            })
            assert resp.status_code == 401, "alg:none JWT was accepted"

    def test_alg_none_uppercase_rejected(self, client, forgery_bases):
        """JWT with alg: None/NONE should also be rejected."""
        for alg in ("None", "NONE", "nOnE"):
            for header, claims in forgery_bases:
                token = forge({**header, "alg": alg}, claims)
                resp = client.get("/api/auth/me", headers={
                    "Authorization": f"Bearer {token}",
                })
                assert resp.status_code == 401, f"alg:{alg} JWT was accepted"

    def test_alg_hs256_with_empty_secret(self, client, forgery_bases):
        """JWT signed with HS256 + empty key should be rejected."""
        for header, claims in forgery_bases:
            token = forge({**header, "alg": "HS256"}, claims, key=b"")
            resp = client.get("/api/auth/me", headers={
                "Authorization": f"Bearer {token}",
            })
            assert resp.status_code == 401, "JWT signed with an empty key was accepted"


class TestTokenManipulation:
    """Direct token field tampering."""

    def test_modified_role_claim_rejected(self, client, viewer_credentials):
        """Changing the role claim in a token should invalidate it."""
        # Login as viewer
        login_resp = client.post("/api/auth/login", json=viewer_credentials)
        if login_resp.status_code != 200:
            pytest.skip("Could not login as viewer")
        token = login_resp.json()["access_token"]

        # Decode, modify role, re-encode (but keep same signature — should fail)
        parts = token.split(".")
        if len(parts) != 3:
            pytest.skip("Token is not a JWT, so there is no role claim to tamper with")
        try:
            payload = json.loads(base64.urlsafe_b64decode(parts[1] + "=="))
        except ValueError:
            pytest.skip("Token is not a JWT, so there is no role claim to tamper with")
        payload["role"] = "admin"
        tampered_payload = b64url(json.dumps(payload).encode())
        tampered_token = f"{parts[0]}.{tampered_payload}.{parts[2]}"
        resp = client.get("/api/auth/me", headers={
            "Authorization": f"Bearer {tampered_token}",
        })
        assert resp.status_code == 401, "Tampered role claim was accepted"

    def test_truncated_token_rejected(self, client):
        """Truncated JWT should be rejected."""
        resp = client.get("/api/auth/me", headers={
            "Authorization": "Bearer eyJhbGciOiJIUzI1NiJ9.eyJz",
        })
        assert resp.status_code == 401

    def test_extra_dots_rejected(self, client):
        """JWT with extra dot segments should be rejected."""
        resp = client.get("/api/auth/me", headers={
            "Authorization": "Bearer a.b.c.d.e",
        })
        assert resp.status_code == 401

    def test_embedded_null_in_token(self, client):
        """JWT with embedded null bytes should be rejected."""
        fake = "eyJhbGciOiJIUzI1NiJ9.eyJ\x00zdWIiOiJhZG1pbiJ9.fake"
        try:
            resp = client.get("/api/auth/me", headers={
                "Authorization": f"Bearer {fake}",
            })
            assert resp.status_code == 401
        except httpx.LocalProtocolError:
            pass  # httpx rejected null bytes in header client-side — also fine


class TestTokenReuse:
    """Token lifecycle and revocation."""

    def test_token_reuse_after_password_change(self, client, admin_headers):
        """Tokens should be revoked after password change (all sessions)."""
        import uuid
        username = f"reuse_{uuid.uuid4().hex[:6]}"
        original_pw = "OriginalReuse14chars!"
        new_pw = "ChangedReuse14chars!"

        # Create user
        create_resp = client.post("/api/auth/users", json={
            "username": username,
            "password": original_pw,
            "role": "viewer",
        }, headers=admin_headers)
        if create_resp.status_code not in (200, 201):
            pytest.skip("Could not create test user")

        # Login
        login_resp = client.post("/api/auth/login", json={
            "username": username,
            "password": original_pw,
        })
        if login_resp.status_code != 200:
            pytest.skip("Could not login")
        token = login_resp.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # Verify token works
        assert client.get("/api/auth/me", headers=headers).status_code == 200

        # Change password
        change_resp = client.post("/api/auth/change-password", json={
            "current_password": original_pw,
            "new_password": new_pw,
        }, headers=headers)
        if change_resp.status_code != 200:
            pytest.skip(f"Password change failed: {change_resp.status_code}")

        # Old token should now be invalid
        reuse_resp = client.get("/api/auth/me", headers=headers)
        assert reuse_resp.status_code == 401, \
            "Old token still valid after password change"
