"""
Race Conditions — TOCTOU and parallel request exploitation.

Tests for time-of-check-time-of-use vulnerabilities, double-spend
patterns, and concurrent state manipulation attacks.

These are among the hardest bugs to detect — they require precise
timing and parallel execution.
"""

import concurrent.futures
import uuid
import pytest

pytestmark = pytest.mark.security


class TestAuthRaceConditions:
    """Race conditions in authentication flows."""

    def test_parallel_login_same_user(self, client, admin_credentials):
        """Parallel logins for the same user should all succeed or
        be rate-limited — not create duplicate sessions that bypass limits."""
        def login():
            return client.post("/api/auth/login", json=admin_credentials)

        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
            futures = [pool.submit(login) for _ in range(10)]
            results = [f.result() for f in futures]

        statuses = [r.status_code for r in results]
        # All should be 200 or some should be 429 (rate limited)
        valid = {200, 429}
        unexpected = set(statuses) - valid
        assert not unexpected, \
            f"Unexpected statuses during parallel login: {unexpected}"

    def test_parallel_user_creation_no_duplicates(
        self, raw_client, admin_headers, allow_burst,
    ):
        """Creating the same user in parallel should not create duplicates."""
        username = f"race_{uuid.uuid4().hex[:6]}"

        def create():
            return raw_client.post("/api/auth/users", json={
                "username": username,
                "password": "RaceCondition14chars!",
                "role": "viewer",
            }, headers=admin_headers)

        allow_burst(5)
        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
            futures = [pool.submit(create) for _ in range(5)]
            results = [f.result() for f in futures]

        statuses = [r.status_code for r in results]
        # Exactly one should succeed, rest should get 409 (conflict)
        success_count = statuses.count(200) + statuses.count(201)
        conflict_count = statuses.count(409)
        assert success_count <= 1, \
            f"Multiple parallel creates succeeded: {statuses}"
        assert success_count + conflict_count + statuses.count(429) == len(statuses)
        if 429 in statuses:
            pytest.skip(f"Rate limited, so the race was not exercised: {statuses}")


class TestSessionRaceConditions:
    """Race conditions in session management."""

    def test_parallel_logout_no_crash(
        self, client, raw_client, admin_credentials, allow_burst,
    ):
        """Logging out the same session in parallel should not crash."""
        # Login
        login_resp = client.post("/api/auth/login", json=admin_credentials)
        if login_resp.status_code != 200:
            pytest.skip("Login failed")
        token = login_resp.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        def logout():
            return raw_client.post("/api/auth/logout", headers=headers)

        allow_burst(5)
        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
            futures = [pool.submit(logout) for _ in range(5)]
            results = [f.result() for f in futures]

        statuses = [r.status_code for r in results]
        # Should be 200 or 401 — never 500
        assert 500 not in statuses, \
            f"Server error during parallel logout: {statuses}"
        if 429 in statuses:
            pytest.skip(f"Rate limited, so the race was not exercised: {statuses}")

    def test_use_token_during_password_change(self, client, admin_headers):
        """Using a token while password change is in-flight — race condition."""
        username = f"pwrace_{uuid.uuid4().hex[:6]}"
        password = "PasswordRace14chars!"
        new_password = "NewPassRace14chars!!"

        # Create user
        create_resp = client.post("/api/auth/users", json={
            "username": username,
            "password": password,
            "role": "viewer",
        }, headers=admin_headers)
        if create_resp.status_code not in (200, 201):
            pytest.skip("Could not create test user")

        # Login
        login_resp = client.post("/api/auth/login", json={
            "username": username,
            "password": password,
        })
        if login_resp.status_code != 200:
            pytest.skip("Login failed")
        token = login_resp.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        def change_pw():
            return client.post("/api/auth/change-password", json={
                "current_password": password,
                "new_password": new_password,
            }, headers=headers)

        def use_token():
            return client.get("/api/auth/me", headers=headers)

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            pw_future = pool.submit(change_pw)
            me_future = pool.submit(use_token)
            pw_result = pw_future.result()
            me_result = me_future.result()

        # Neither should be 500
        assert pw_result.status_code != 500
        assert me_result.status_code != 500


class TestDocumentRaceConditions:
    """Race conditions in document operations."""

    def test_parallel_upload_same_filename(
        self, raw_client, admin_headers, allow_burst,
    ):
        """Uploading the same filename in parallel should not corrupt data."""
        filename = f"race_{uuid.uuid4().hex[:6]}.txt"

        def upload(i):
            return raw_client.post(
                "/api/documents",
                files={"file": (filename, f"Content version {i}".encode(), "text/plain")},
                headers=admin_headers,
            )

        allow_burst(5)
        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
            futures = [pool.submit(upload, i) for i in range(5)]
            results = [f.result() for f in futures]

        statuses = [r.status_code for r in results]
        # Should not have server errors
        assert 500 not in statuses, \
            f"Server error during parallel upload: {statuses}"
        if 429 in statuses:
            pytest.skip(f"Rate limited, so the race was not exercised: {statuses}")
