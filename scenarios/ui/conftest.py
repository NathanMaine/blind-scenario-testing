"""
UI test conftest — Playwright browser and page fixtures.

Provides a session-scoped headless Chromium browser and per-test page
with automatic screenshot capture on failure.
"""

import os
import pytest
from playwright.sync_api import sync_playwright


@pytest.fixture(scope="session")
def browser():
    """Session-scoped headless Chromium browser."""
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        yield browser
        browser.close()


@pytest.fixture
def page(browser, request, app_url):
    """Per-test browser page with screenshot-on-failure."""
    context = browser.new_context()
    pg = context.new_page()
    pg.goto(app_url)
    yield pg

    # Capture screenshot on test failure
    if hasattr(request.node, "rep_call") and request.node.rep_call.failed:
        os.makedirs("reports/screenshots", exist_ok=True)
        name = request.node.name.replace("/", "_")
        pg.screenshot(path=f"reports/screenshots/{name}.png")

    context.close()


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """Attach test result to the node for use in the page fixture."""
    outcome = yield
    rep = outcome.get_result()
    setattr(item, f"rep_{rep.when}", rep)
