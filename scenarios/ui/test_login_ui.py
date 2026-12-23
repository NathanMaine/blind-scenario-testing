"""
UI — Login screen scenarios.

Verifies that the login UI renders correctly and handles user interaction.
Customize selectors and expected behavior for your platform's frontend.
"""

import os

import pytest
from playwright.sync_api import Error as PlaywrightError

pytestmark = pytest.mark.ui

UI_TIMEOUT_MS = float(os.environ.get("UI_TIMEOUT_MS", "15000"))


def _fill(page, selector, value):
    # Playwright's error text quotes the typed value, so keep it out of reports.
    try:
        page.fill(selector, value, timeout=UI_TIMEOUT_MS)
    except PlaywrightError:
        # "from None" drops the chained Playwright message.
        raise AssertionError(f"Could not type into {selector}") from None


def _wait_until_visible(page, selector):
    # Not expect(): its failure message dumps the page, including typed
    # passwords, into reports that CI uploads.
    page.locator(selector).wait_for(state="visible", timeout=UI_TIMEOUT_MS)


def _assert_chat_hidden_before_login(page):
    # Checked before typing anything, so a visibility bug is not read as a login.
    shown = page.locator("#chat-screen").is_visible()
    assert not shown, "Chat screen visible before login, so login cannot be judged"


class TestLoginUI:
    """Login screen rendering and behavior."""

    def test_login_screen_visible(self, page):
        """Login form should be visible on page load."""
        # Customize: replace selectors with your login form elements
        assert page.locator("#login-screen").is_visible() or \
               page.locator("form[action*='login']").is_visible() or \
               page.locator("input[type='password']").is_visible(), \
               "No login form detected on page"

    def test_successful_login(self, page, admin_credentials):
        """Valid credentials should navigate past the login screen."""
        # Customize: replace selectors and credentials
        _assert_chat_hidden_before_login(page)
        _fill(page, "#username", admin_credentials["username"])
        _fill(page, "#password", admin_credentials["password"])
        page.click("#login-btn")
        # Customize: your post-login indicator
        _wait_until_visible(page, "#chat-screen")

    def test_wrong_password_shows_error(self, page, admin_credentials):
        """Invalid credentials should show an error message."""
        _assert_chat_hidden_before_login(page)
        _fill(page, "#username", admin_credentials["username"])
        _fill(page, "#password", "WrongPassword!")
        page.click("#login-btn")
        # Customize: your error message element
        _wait_until_visible(page, "#login-error")
        chat_shown = page.locator("#chat-screen").is_visible()
        assert not chat_shown, "Chat screen shown after a wrong password"
