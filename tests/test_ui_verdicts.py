"""UI scenarios must fail when the login screen misbehaves."""

import pytest

from tests.fake_platform import fixture_users
from tests.support import run_scenarios

UI = "scenarios/ui/test_login_ui.py"


@pytest.fixture(autouse=True)
def short_ui_timeout(monkeypatch):
    monkeypatch.setenv("UI_TIMEOUT_MS", "3000")


@pytest.mark.parametrize("behavior", [(), ("slow_login",)])
def test_ui_scenarios_pass_against_a_working_login_page(
    start_platform, tmp_path, project, monkeypatch, behavior,
):
    if behavior:  # slower than Playwright's 5s assertion default
        monkeypatch.delenv("UI_TIMEOUT_MS")
    outcomes = run_scenarios(
        start_platform(*behavior).url, UI, report=tmp_path / "report.xml", project=project,
    )

    assert len(outcomes["passed"]) == 3, outcomes["log"]


@pytest.mark.parametrize(
    "defect, scenario",
    [
        ("ui_login_broken", "test_successful_login"),
        ("ui_silent_error", "test_wrong_password_shows_error"),
        ("ui_disabled_password", "test_successful_login"),
        ("ui_screens_always_visible", "test_successful_login"),
    ],
)
def test_ui_scenario_fails_on_a_broken_login_page(
    start_platform, tmp_path, project, defect, scenario,
):
    report = tmp_path / "report.xml"
    outcomes = run_scenarios(
        start_platform(defect).url, f"{UI}::TestLoginUI::{scenario}",
        report=report, project=project,
    )

    assert outcomes["failure"] == [scenario], outcomes["log"]
    # Reports are uploaded by CI, so a failure must not echo the credentials.
    for secret in (fixture_users()["admin"]["password"], "WrongPassword!"):
        for published in (report, report.with_suffix(".html")):
            assert secret not in published.read_text()
        assert secret not in outcomes["log"]


def test_wrong_password_failure_does_not_blame_auth_for_a_visibility_bug(
    start_platform, tmp_path, project,
):
    scenario = "test_wrong_password_shows_error"

    outcomes = run_scenarios(
        start_platform("ui_screens_always_visible").url, f"{UI}::TestLoginUI::{scenario}",
        report=tmp_path / "report.xml", project=project,
    )

    assert outcomes["failure"] == [scenario], outcomes["log"]
    assert "visible before login" in outcomes["log"], outcomes["log"]
    assert "after a wrong password" not in outcomes["log"], outcomes["log"]
