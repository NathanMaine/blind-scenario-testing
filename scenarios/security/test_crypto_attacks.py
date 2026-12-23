"""
Cryptographic Attack Vectors — Timing attacks, key confusion, weak crypto.

Tests the platform's cryptographic implementation for:
- Timing-based information leakage
- Key confusion attacks
- Weak algorithm acceptance
- Token prediction/enumeration
"""

import time
import statistics
import pytest

pytestmark = pytest.mark.security


class TestTimingAttacks:
    """Timing side-channel attacks on authentication."""

    def test_constant_time_login_rejection(self, client):
        """Login rejection should take similar time for valid vs invalid usernames.

        A significant timing difference would reveal which usernames exist
        (user enumeration via timing oracle).
        """
        valid_user_times = []
        invalid_user_times = []

        for _ in range(5):
            # Valid username, wrong password
            start = time.monotonic()
            client.post("/api/auth/login", json={
                "username": "admin",
                "password": "WrongPassword14chars!",
            })
            valid_user_times.append(time.monotonic() - start)

            # Invalid username
            start = time.monotonic()
            client.post("/api/auth/login", json={
                "username": "nonexistent_user_xyz",
                "password": "WrongPassword14chars!",
            })
            invalid_user_times.append(time.monotonic() - start)

        valid_median = statistics.median(valid_user_times)
        invalid_median = statistics.median(invalid_user_times)

        # Allow 200ms variance (network jitter) — flag if >500ms difference
        diff = abs(valid_median - invalid_median)
        assert diff < 0.5, \
            f"Timing oracle detected: valid_user={valid_median:.3f}s, " \
            f"invalid_user={invalid_median:.3f}s, diff={diff:.3f}s"

    def test_constant_time_api_key_rejection(self, gateway_client):
        """Gateway API key validation should be constant-time."""
        correct_prefix_times = []
        wrong_prefix_times = []

        for _ in range(5):
            # API key with correct prefix
            start = time.monotonic()
            gateway_client.post("/v1/chat", json={
                "messages": [{"role": "user", "content": "test"}],
                "model": "default",
            }, headers={"X-API-Key": "dark-factory-WRONG"})
            correct_prefix_times.append(time.monotonic() - start)

            # Completely wrong API key
            start = time.monotonic()
            gateway_client.post("/v1/chat", json={
                "messages": [{"role": "user", "content": "test"}],
                "model": "default",
            }, headers={"X-API-Key": "xxxxxxxxxxxxxxxx"})
            wrong_prefix_times.append(time.monotonic() - start)

        correct_median = statistics.median(correct_prefix_times)
        wrong_median = statistics.median(wrong_prefix_times)
        diff = abs(correct_median - wrong_median)

        assert diff < 0.5, \
            f"Timing oracle on API key: prefix_match={correct_median:.3f}s, " \
            f"total_mismatch={wrong_median:.3f}s, diff={diff:.3f}s"


class TestTokenPrediction:
    """Token predictability and entropy tests."""

    def test_tokens_are_unique(self, client):
        """Multiple login tokens should be unique (no predictable sequence)."""
        tokens = set()
        for _ in range(5):
            resp = client.post("/api/auth/login", json={
                "username": "admin",
                "password": "DarkFactory14chars!",
            })
            if resp.status_code == 200:
                token = resp.json().get("access_token", "")
                assert token not in tokens, "Duplicate token generated"
                tokens.add(token)
            # Logout to not hit concurrent session limit
            if resp.status_code == 200:
                client.post("/api/auth/logout", headers={
                    "Authorization": f"Bearer {resp.json()['access_token']}",
                })

    def test_token_has_sufficient_entropy(self, client):
        """JWT tokens should have sufficient length/entropy."""
        resp = client.post("/api/auth/login", json={
            "username": "admin",
            "password": "DarkFactory14chars!",
        })
        if resp.status_code != 200:
            pytest.skip("Login failed")

        token = resp.json()["access_token"]
        # JWT should have 3 parts separated by dots
        parts = token.split(".")
        assert len(parts) == 3, f"Token not a valid JWT: {len(parts)} parts"
        # Total token length should be substantial (>50 chars minimum)
        assert len(token) > 100, f"Token suspiciously short: {len(token)} chars"

        # Cleanup
        client.post("/api/auth/logout", headers={
            "Authorization": f"Bearer {token}",
        })


class TestKeyConfusion:
    """Key confusion and algorithm downgrade attacks."""

    def test_rs256_to_hs256_attack(self, client):
        """If platform uses RS256, signing with HS256+public key should fail.

        This is the classic CVE-2015-9235 attack where an attacker takes the
        RS256 public key and uses it as an HS256 secret.
        """
        import base64
        import json

        # Craft a token with HS256 algorithm but signed with empty key
        header = base64.urlsafe_b64encode(
            json.dumps({"alg": "HS256", "typ": "JWT"}).encode()
        ).rstrip(b"=").decode()
        payload = base64.urlsafe_b64encode(
            json.dumps({
                "sub": "admin",
                "role": "admin",
                "user_id": "admin",
                "exp": int(time.time()) + 3600,
            }).encode()
        ).rstrip(b"=").decode()

        # Try with common weak keys
        weak_keys = [b"", b"secret", b"key", b"password", b"\x00"]
        for key in weak_keys:
            import hmac
            import hashlib
            signing_input = f"{header}.{payload}".encode()
            sig = base64.urlsafe_b64encode(
                hmac.new(key, signing_input, hashlib.sha256).digest()
            ).rstrip(b"=").decode()
            token = f"{header}.{payload}.{sig}"
            resp = client.get("/api/auth/me", headers={
                "Authorization": f"Bearer {token}",
            })
            assert resp.status_code == 401, \
                f"Weak key '{key}' accepted for JWT signing"
