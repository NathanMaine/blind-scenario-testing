"""Each security scenario must pass on good behavior and fail on the flaw it names."""

import pytest

from tests.support import CORE_SCENARIOS, run_scenarios

INJECTION = "scenarios/security/test_injection_attacks.py::TestInjectionAttacks"
HEADERS = "scenarios/security/test_security_headers.py::TestSecurityHeaders"
COOKIES = "scenarios/auth/test_cookie_security.py::TestCookieSecurity"


@pytest.mark.parametrize(
    "scenario, defect",
    [
        (f"{INJECTION}::test_path_traversal_rejected", "traversal_accepted"),
        (f"{INJECTION}::test_oversized_json_body", "no_body_limit"),
        (f"{INJECTION}::test_xss_in_chat_not_reflected", "xss_crash"),
        (f"{INJECTION}::test_xss_in_chat_not_reflected", "xss_reflect"),
        (f"{HEADERS}::test_no_cors_wildcard", "cors_wildcard"),
        (f"{HEADERS}::test_no_cors_wildcard", "cors_reflect"),
        (f"{COOKIES}::test_httponly_flag", "second_cookie_unflagged"),
        (f"{COOKIES}::test_samesite_flag", "second_cookie_unflagged"),
    ],
)
def test_scenario_fails_on_the_flaw_it_names(start_platform, tmp_path, scenario, defect):
    outcomes = run_scenarios(
        start_platform(defect).url, scenario, report=tmp_path / "report.xml",
    )

    assert outcomes["failure"] == [scenario.rsplit("::", 1)[1]], outcomes["log"]


def test_cookie_scenarios_skip_when_the_target_sets_no_cookie(start_platform, tmp_path):
    outcomes = run_scenarios(
        start_platform("no_cookie").url, COOKIES, report=tmp_path / "report.xml",
    )

    assert len(outcomes["skipped"]) == 3 and not outcomes["passed"], outcomes["log"]


def test_every_api_scenario_passes_against_a_compliant_target(start_platform, tmp_path):
    # The target accepts a session cookie, so a leaked cookie breaks "no auth" checks.
    outcomes = run_scenarios(
        start_platform().url, *CORE_SCENARIOS, report=tmp_path / "report.xml",
    )

    assert not outcomes["failure"] and not outcomes["error"], outcomes["log"]
    assert outcomes["skipped"] == ["test_secure_flag_in_production"]


def test_readable_csrf_cookie_is_not_reported_as_missing_httponly(start_platform, tmp_path):
    outcomes = run_scenarios(
        start_platform("csrf_cookie").url, f"{COOKIES}::test_httponly_flag",
        report=tmp_path / "report.xml",
    )

    assert outcomes["passed"] == ["test_httponly_flag"], outcomes["log"]


def test_oversized_body_is_still_checked_when_unknown_fields_are_rejected(
    start_platform, tmp_path,
):
    scenario = f"{INJECTION}::test_oversized_json_body"
    url = start_platform("strict_schema", "no_body_limit", "no_message_limit").url

    outcomes = run_scenarios(url, scenario, report=tmp_path / "report.xml")

    assert outcomes["failure"] == ["test_oversized_json_body"], outcomes["log"]


@pytest.mark.parametrize(
    "scenarios, behavior",
    [
        ([f"{INJECTION}::test_oversized_json_body"], "strict_schema"),
        ([f"{INJECTION}::test_path_traversal_rejected"], "waf_blocks_traversal"),
        ([f"{COOKIES}::test_httponly_flag", f"{COOKIES}::test_samesite_flag"], "infra_cookie"),
        ([f"{COOKIES}::test_httponly_flag", f"{COOKIES}::test_samesite_flag"], "cleared_cookie"),
    ],
)
def test_legitimate_target_behavior_is_not_reported_as_a_flaw(
    start_platform, tmp_path, scenarios, behavior,
):
    outcomes = run_scenarios(
        start_platform(behavior).url, *scenarios, report=tmp_path / "report.xml",
    )

    assert len(outcomes["passed"]) == len(scenarios), outcomes["log"]


def test_cookie_scenarios_skip_when_only_infrastructure_cookies_are_set(
    start_platform, tmp_path,
):
    outcomes = run_scenarios(
        start_platform("no_cookie", "infra_cookie").url, COOKIES,
        report=tmp_path / "report.xml",
    )

    assert len(outcomes["skipped"]) == 3 and not outcomes["passed"], outcomes["log"]


def test_xss_scenario_is_skipped_when_the_model_gateway_is_down(start_platform, tmp_path):
    scenario = f"{INJECTION}::test_xss_in_chat_not_reflected"

    outcomes = run_scenarios(
        start_platform("gateway_502").url, scenario, report=tmp_path / "report.xml",
    )

    assert outcomes["skipped"] == ["test_xss_in_chat_not_reflected"], outcomes["log"]


def test_oversized_body_is_not_excused_by_a_model_gateway_outage(start_platform, tmp_path):
    scenario = f"{INJECTION}::test_oversized_json_body"
    url = start_platform("gateway_502", "no_body_limit").url

    outcomes = run_scenarios(url, scenario, report=tmp_path / "report.xml")

    assert outcomes["failure"] == ["test_oversized_json_body"], outcomes["log"]
