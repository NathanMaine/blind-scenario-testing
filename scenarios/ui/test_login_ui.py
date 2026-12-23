"""
UI — Login screen scenarios.

Verifies that the login UI renders correctly and handles user interaction.
Customize selectors and expected behavior for your platform's frontend.
"""

import pytest

pytestmark = pytest.mark.ui


class TestLoginUI:
    """Login screen rendering and behavior."""

    def test_login_screen_visible(self, page):
        """Login form should be visible on page load."""
        # Customize: replace selectors with your login form elements
        assert page.locator("#login-screen").is_visible() or \
               page.locator("form[action*='login']").is_visible() or \
               page.locator("input[type='password']").is_visible(), \
               "No login form detected on page"

    def test_successful_login(self, page):
        """Valid credentials should navigate past the login screen."""
        # Customize: replace selectors and credentials
        page.fill("#username", "admin")
        page.fill("#password", "DarkFactory14chars!")
        page.click("#login-btn")
        page.wait_for_timeout(2000)
        # After login, the login screen should be hidden or a dashboard visible
        # Customize: check for your post-login indicator
        # assert page.locator("#dashboard").is_visible()

    def test_wrong_password_shows_error(self, page):
        """Invalid credentials should show an error message."""
        page.fill("#username", "admin")
        page.fill("#password", "WrongPassword!")
        page.click("#login-btn")
        page.wait_for_timeout(2000)
        # Customize: check for your error message element
        # assert page.locator("#login-error").is_visible()
