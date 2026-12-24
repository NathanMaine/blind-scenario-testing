"""
Account Takeover Chains — Multi-step attack scenarios.

Tests complete attack chains that combine multiple vulnerabilities:
- User enumeration → credential stuffing
- Session fixation
- Account lockout bypass
- Horizontal privilege escalation chains
"""

import uuid
import pytest

pytestmark = [pytest.mark.security, pytest.mark.auth]


class TestUserEnumeration:
    """User enumeration via different response patterns."""

    def test_login_error_messages_identical(self, client, admin_credentials):
        """Error messages for wrong-user and wrong-password should be the same.

        Different messages like 'user not found' vs 'wrong password' enable
        username enumeration.
        """
        # Wrong password for existing user
        resp_wrong_pw = client.post("/api/auth/login", json={
            "username": admin_credentials["username"],
            "password": "WrongPassword14chars!",
        })
        # Nonexistent user
        resp_no_user = client.post("/api/auth/login", json={
            "username": "nonexistent_user_enumeration_test",
            "password": "WrongPassword14chars!",
        })

        assert resp_wrong_pw.status_code == resp_no_user.status_code, \
            "Different status codes reveal user existence"

        # Compare error messages
        msg_wrong = resp_wrong_pw.json().get("detail", "")
        msg_nouser = resp_no_user.json().get("detail", "")
        assert msg_wrong == msg_nouser, \
            f"Different error messages reveal user existence: " \
            f"'{msg_wrong}' vs '{msg_nouser}'"

    def test_response_timing_consistent(self, client, throwaway_account):
        """Response times should be consistent regardless of user existence.

        Significant timing differences enable blind user enumeration.
        """
        import time

        times_existing = []
        times_nonexistent = []

        for _ in range(3):
            start = time.monotonic()
            client.post("/api/auth/login", json={
                "username": throwaway_account["username"],
                "password": "WrongPassword14chars!",
            })
            times_existing.append(time.monotonic() - start)

            start = time.monotonic()
            client.post("/api/auth/login", json={
                "username": f"nouser_{uuid.uuid4().hex[:8]}",
                "password": "WrongPassword14chars!",
            })
            times_nonexistent.append(time.monotonic() - start)

        avg_existing = sum(times_existing) / len(times_existing)
        avg_nonexistent = sum(times_nonexistent) / len(times_nonexistent)
        diff = abs(avg_existing - avg_nonexistent)

        assert diff < 0.3, \
            f"Timing difference: existing={avg_existing:.3f}s, " \
            f"nonexistent={avg_nonexistent:.3f}s"


class TestSessionFixation:
    """Session fixation attacks."""

    def test_token_changes_after_login(self, client, admin_credentials):
        """A new token should be issued after login — not reuse a pre-existing one."""
        # Login twice — tokens should be different
        resp1 = client.post("/api/auth/login", json=admin_credentials)
        resp2 = client.post("/api/auth/login", json=admin_credentials)

        statuses = [resp1.status_code, resp2.status_code]
        if 429 in statuses:
            pytest.skip("Login rate limited, so no two tokens to compare")
        assert statuses == [200, 200], f"Admin login failed: {statuses}"
        token1 = resp1.json()["access_token"]
        token2 = resp2.json()["access_token"]
        assert token1 != token2, "Same token reissued, possible session fixation"

        # Cleanup
        client.post("/api/auth/logout", headers={"Authorization": f"Bearer {token1}"})
        client.post("/api/auth/logout", headers={"Authorization": f"Bearer {token2}"})


class TestCredentialStuffing:
    """Credential stuffing resistance."""

    def test_brute_force_triggers_lockout_or_throttle(self, client, throwaway_account):
        """
        After many failed logins even the right password must be refused. A
        refusal that looks like a wrong password is fine; what matters is that
        further guesses cannot succeed.
        """
        first = client.post("/api/auth/login", json=throwaway_account)
        if first.status_code == 429:
            pytest.skip("Login rate limited before the guessing started")
        assert first.status_code == 200, f"Throwaway account cannot log in: {first.status_code}"

        statuses = [
            client.post("/api/auth/login", json={
                "username": throwaway_account["username"],
                "password": f"WrongPass{i}14chars!",
            }).status_code
            for i in range(15)
        ]
        assert set(statuses) <= {401, 403, 423, 429}, \
            f"Unexpected status during brute force: {set(statuses)}"

        right = client.post("/api/auth/login", json=throwaway_account)
        assert right.status_code in (401, 403, 423, 429), \
            f"The right password still works after 15 failures ({right.status_code}): " \
            "no lockout or throttle"


class TestHorizontalEscalation:
    """Horizontal privilege escalation — accessing other users' data."""

    def test_viewer_cannot_see_admin_identity(self, client, viewer_headers, admin_headers):
        """Viewer's /me should only show viewer info, not admin's."""
        viewer_me = client.get("/api/auth/me", headers=viewer_headers)
        admin_me = client.get("/api/auth/me", headers=admin_headers)

        assert viewer_me.status_code == 200, f"Viewer /me: {viewer_me.status_code}"
        assert admin_me.status_code == 200, f"Admin /me: {admin_me.status_code}"
        viewer_data = viewer_me.json()
        assert viewer_data["username"] != admin_me.json()["username"]
        assert viewer_data["role"] != "admin"

    def test_viewer_cannot_list_users(self, client, viewer_headers):
        """Viewer should not be able to list all users (admin-only)."""
        resp = client.get("/api/auth/users", headers=viewer_headers)
        assert resp.status_code in (403, 405), \
            f"Viewer can list users: {resp.status_code}"

    def test_cross_user_password_change_blocked(self, client, admin_headers, admin_credentials):
        """User should not be able to change another user's password."""
        # Create a test user
        username = f"crosschg_{uuid.uuid4().hex[:6]}"
        client.post("/api/auth/users", json={
            "username": username,
            "password": "CrossChange14chars!",
            "role": "viewer",
        }, headers=admin_headers)

        # Login as that user
        login_resp = client.post("/api/auth/login", json={
            "username": username,
            "password": "CrossChange14chars!",
        })
        if login_resp.status_code != 200:
            pytest.skip("Login failed")
        user_headers = {"Authorization": f"Bearer {login_resp.json()['access_token']}"}

        # Try to change admin's password using this user's token
        # The endpoint should only allow changing your own password
        resp = client.post("/api/auth/change-password", json={
            "current_password": admin_credentials["password"],  # Admin's password
            "new_password": "HackedAdmin14chars!",
        }, headers=user_headers)
        # Should fail — either 401 (wrong current password) or 403
        assert resp.status_code in (400, 401, 403), \
            f"Cross-user password change may have worked: {resp.status_code}"
