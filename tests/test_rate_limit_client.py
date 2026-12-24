"""The app client waits out a rate limit on signed-in requests, and only those."""

import importlib.util

import pytest

from tests.support import REPO, run_scenarios

_spec = importlib.util.spec_from_file_location("suite_conftest", REPO / "conftest.py")
suite = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(suite)

ADMIN = {"Authorization": "Bearer token-admin"}


@pytest.fixture
def paced(monkeypatch):
    """Build the suite's app client with no pause between attempts."""
    monkeypatch.setattr(suite, "RATE_LIMIT_WAIT_SECONDS", 0, raising=False)
    opened = []

    def build(url):
        opened.append(suite._stateless_client(url, suite._PacedClient))
        return opened[-1]

    yield build
    for client in opened:
        client.close()


def test_signed_in_request_waits_for_the_limit_to_clear(start_platform, paced):
    target = start_platform("throttled")

    response = paced(target.url).get("/api/auth/me", headers=ADMIN)

    assert response.status_code == 200
    assert target.refusals == 1


def test_upload_is_sent_whole_again_after_a_429(start_platform, paced):
    target = start_platform("throttled", "reject_hidden_files")

    response = paced(target.url).post(
        "/api/documents", files={"file": (".hidden", b"text")}, headers=ADMIN,
    )

    assert response.status_code == 415  # the target saw the file name on the retry
    assert target.refusals == 1


def test_request_without_credentials_keeps_its_429(start_platform, paced):
    target = start_platform("login_throttled")

    response = paced(target.url).post(
        "/api/auth/login", json={"username": "admin", "password": "wrong"},
    )

    assert response.status_code == 429
    assert target.refusals == 1


def test_client_gives_up_on_a_limit_that_never_clears(start_platform, paced):
    target = start_platform("always_throttled")

    response = paced(target.url).get("/api/auth/me", headers=ADMIN)

    assert response.status_code == 429
    assert target.refusals == 1 + suite.RATE_LIMIT_RETRIES


def test_scenario_gets_its_answer_from_a_throttling_target(start_platform, tmp_path):
    outcomes = run_scenarios(
        start_platform("throttled").url,
        "scenarios/security/test_injection_attacks.py::TestInjectionAttacks"
        "::test_path_traversal_rejected",
        report=tmp_path / "report.xml",
    )

    assert outcomes["passed"] == ["test_path_traversal_rejected"], outcomes["log"]


def test_rate_limit_scenario_still_sees_the_429(start_platform, tmp_path):
    outcomes = run_scenarios(
        start_platform("throttled").url,
        "scenarios/security/test_rate_limiting.py::TestRateLimiting"
        "::test_burst_triggers_throttle",
        report=tmp_path / "report.xml",
    )

    assert outcomes["passed"] == ["test_burst_triggers_throttle"], outcomes["log"]


RACES = "scenarios/security/test_race_conditions.py"
SIGNED_IN_RACES = {
    "test_parallel_user_creation_no_duplicates":
        f"{RACES}::TestAuthRaceConditions::test_parallel_user_creation_no_duplicates",
    "test_parallel_upload_same_filename":
        f"{RACES}::TestDocumentRaceConditions::test_parallel_upload_same_filename",
}


def test_race_that_was_throttled_is_not_reported_as_passed(start_platform, tmp_path):
    outcomes = run_scenarios(
        start_platform("throttled").url, *SIGNED_IN_RACES.values(),
        report=tmp_path / "report.xml",
    )

    assert sorted(outcomes["skipped"]) == sorted(SIGNED_IN_RACES), outcomes["log"]


def test_race_waits_until_its_burst_fits_under_the_limit(start_platform, tmp_path):
    name = "test_parallel_upload_same_filename"

    outcomes = run_scenarios(
        start_platform("empty_allowance").url, SIGNED_IN_RACES[name],
        report=tmp_path / "report.xml",
    )

    assert outcomes["passed"] == [name], outcomes["log"]
