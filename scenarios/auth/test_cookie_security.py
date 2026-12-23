"""
Authentication — Cookie Security Scenarios

Verifies that authentication cookies have proper security flags set.
"""

import pytest

pytestmark = pytest.mark.auth

# Cookies set by load balancers and WAFs, not by the login itself. Customize:
# add your own non-session cookies here (lowercase name prefixes).
NOT_SESSION_COOKIES = (
    "awsalb", "awselb", "arraffinity", "bigipserver", "__cf", "cf_clearance",
    "incap_ses_", "visid_incap_",
)


def _login_cookies(client, credentials) -> list[tuple[str, set[str]]]:
    """Log in and return (name, attribute names) for every session cookie set."""
    resp = client.post("/api/auth/login", json=credentials)
    assert resp.status_code == 200
    cookies = []
    for header in resp.headers.get_list("set-cookie"):
        pair, *attributes = header.split(";")
        name, _, value = pair.partition("=")
        name = name.strip()
        cleared = value.strip().strip('"') == ""  # login expiring an old cookie
        if not cleared and not name.lower().startswith(NOT_SESSION_COOKIES):
            cookies.append((name, {a.split("=")[0].strip().lower() for a in attributes}))
    if not cookies:
        pytest.skip("login sets no session cookie, so cookie flags do not apply")
    return cookies


class TestCookieSecurity:
    """Session cookie hardening checks."""

    def test_httponly_flag(self, client, admin_credentials):
        """Auth cookie should have HttpOnly flag to prevent XSS theft."""
        for name, attributes in _login_cookies(client, admin_credentials):
            # CSRF tokens are meant to be read by the page's own scripts.
            if "csrf" not in name.lower() and "xsrf" not in name.lower():
                assert "httponly" in attributes, f"Cookie '{name}' missing HttpOnly flag"

    def test_samesite_flag(self, client, admin_credentials):
        """Auth cookie should have SameSite attribute for CSRF protection."""
        for name, attributes in _login_cookies(client, admin_credentials):
            assert "samesite" in attributes, f"Cookie '{name}' missing SameSite flag"

    def test_secure_flag_in_production(self, client, admin_credentials):
        """Auth cookie should have Secure flag (may be absent in local dev)."""
        if client.base_url.scheme != "https":
            pytest.skip("target is plain HTTP; the Secure flag is checked over HTTPS only")
        for name, attributes in _login_cookies(client, admin_credentials):
            assert "secure" in attributes, f"Cookie '{name}' missing Secure flag"
