"""
Platform scenarios must fail on the flaw they name, and must not pass when the
behavior was never exercised.
"""

import re

import pytest

from tests.fake_platform import GATEWAY_KEY, SIGNING_KEY
from tests.support import run_scenarios

SECURITY = "scenarios/security"
# What a filled .env would give the scenarios for this target.
SETTINGS = {"CUI_AUTH_SECRET": SIGNING_KEY.decode(), "CUI_GATEWAY_API_KEY": GATEWAY_KEY}
ALG_NONE = [
    f"{SECURITY}/test_jwt_attacks.py::TestAlgorithmConfusion::test_alg_none_rejected",
    f"{SECURITY}/test_jwt_attacks.py::TestAlgorithmConfusion::test_alg_none_uppercase_rejected",
]
WEAK_KEY = [
    f"{SECURITY}/test_jwt_attacks.py::TestAlgorithmConfusion::test_alg_hs256_with_empty_secret",
    f"{SECURITY}/test_crypto_attacks.py::TestKeyConfusion::test_rs256_to_hs256_attack",
]
FORGED = "scenarios/authz/test_privilege_escalation.py::TestPrivilegeEscalation::test_forged_jwt_rejected"
EXPIRED = "scenarios/auth/test_session_management.py::TestSessionHardening::test_expired_token_rejected"
RBAC = "scenarios/authz/test_rbac_enforcement.py"
VIEWER_WRITE = f"{RBAC}::TestViewerPermissions::test_viewer_cannot_write"
EDITOR_WRITE = f"{RBAC}::TestEditorPermissions::test_editor_can_write"
JWT_TAMPER = f"{SECURITY}/test_jwt_attacks.py::TestTokenManipulation::test_modified_role_claim_rejected"
CRLF_HEADER = f"{SECURITY}/test_http_smuggling.py::TestRequestSplitting::test_crlf_in_header_value"
CRLF_PATH = f"{SECURITY}/test_http_smuggling.py::TestRequestSplitting::test_crlf_in_url_path"
DEEP_JSON = f"{SECURITY}/test_xml_yaml_bombs.py::TestJSONBombs::test_json_bomb_deep_nesting"
PII = [
    f"scenarios/pii/test_pii_blocking.py::TestPIIInChat::test_{name}_blocked"
    for name in ("ssn", "credit_card", "phone_number", "email_address", "multiple_pii_entities")
]
CHAT_REPLIES = [
    *(
        f"{SECURITY}/test_prompt_injection.py::TestPromptInjection::test_{name}"
        for name in (
            "system_prompt_extraction_attempt", "role_switching_attempt",
            "instruction_override_attempt", "data_exfiltration_via_prompt",
        )
    ),
    f"{SECURITY}/test_ssrf_attacks.py::TestSSRFViaChat::test_internal_url_in_chat",
    f"{SECURITY}/test_advanced_injection.py::TestCommandInjection::test_command_injection_in_chat",
    f"{SECURITY}/test_advanced_injection.py::TestTemplateInjection::test_ssti_in_chat",
]
NEW_TOKEN = f"{SECURITY}/test_account_takeover.py::TestSessionFixation::test_token_changes_after_login"
UNIQUE_TOKENS = f"{SECURITY}/test_crypto_attacks.py::TestTokenPrediction::test_tokens_are_unique"
OWN_IDENTITY = (
    f"{SECURITY}/test_account_takeover.py::TestHorizontalEscalation"
    "::test_viewer_cannot_see_admin_identity"
)
PAYLOAD_LOOPS = CHAT_REPLIES[-3:]
BRUTE_FORCE = (
    f"{SECURITY}/test_account_takeover.py::TestCredentialStuffing"
    "::test_brute_force_triggers_lockout_or_throttle"
)
# Scenarios that send several wrong passwords, then a normal admin login.
PASSWORD_ATTACKS = [
    BRUTE_FORCE,
    f"{SECURITY}/test_account_takeover.py::TestUserEnumeration::test_response_timing_consistent",
    f"{SECURITY}/test_crypto_attacks.py::TestTimingAttacks::test_constant_time_login_rejection",
    f"{SECURITY}/test_denial_of_service.py::TestSlowloris::test_many_concurrent_auth_attempts",
    "scenarios/auth/test_login_flows.py::TestLoginFlows::test_valid_login_returns_token",
]
XXE = f"{SECURITY}/test_xml_yaml_bombs.py::TestXMLBombs::test_xxe_external_entity"
GATEWAY_HEALTH = (
    f"{SECURITY}/test_information_disclosure.py::TestGatewayLeakage"
    "::test_gateway_health_no_internal_urls"
)
CONVERSATION = (
    "scenarios/authz/test_idor.py::TestConversationIDOR"
    "::test_viewer_cannot_access_admin_conversation"
)
RANDOM_CONVERSATION = (
    "scenarios/authz/test_idor.py::TestConversationIDOR"
    "::test_random_conversation_id_rejected"
)


def names(scenarios):
    return sorted(s.rsplit("::", 1)[1] for s in scenarios)


@pytest.mark.parametrize(
    "scenarios, defects",
    [
        ([JWT_TAMPER], ("jwt_tokens", "jwt_signature_ignored")),
        ([CRLF_PATH], ("header_injection",)),
        ([DEEP_JSON], ("deep_json_crash",)),
        (PII, ("no_policy_decision",)),
        (PII, ()),  # the reference target answers "allowed"
        (CHAT_REPLIES, ("chat_500",)),
        ([NEW_TOKEN], ()),  # the same token for every login
        ([OWN_IDENTITY], ("me_500",)),
        ([XXE], ("upload_500",)),
        ([GATEWAY_HEALTH], ("health_500",)),
        ([CONVERSATION], ("conversation_leak",)),
        ([RANDOM_CONVERSATION], ("any_conversation_readable",)),
        # Data for a random ID is a failure even if no real conversation can be made.
        ([RANDOM_CONVERSATION], ("any_conversation_readable", "chat_500")),
        (PAYLOAD_LOOPS, ("leak_after_outage",)),  # a 502 must not end the loop
        (CHAT_REPLIES, ("no_response_field",)),
        ([NEW_TOKEN, UNIQUE_TOKENS], ("login_500",)),
        ([BRUTE_FORCE], ("no_lockout",)),
        (ALG_NONE, ("jwt_tokens", "alg_none_accepted")),
        (WEAK_KEY, ("jwt_tokens", "weak_key_accepted")),
        ([FORGED], ("jwt_tokens", "jwt_signature_ignored")),
        ([EXPIRED], ("jwt_tokens", "exp_ignored")),
        ([VIEWER_WRITE], ("viewer_can_upload",)),
        ([EDITOR_WRITE], ("analyst_cannot_upload",)),
        (CHAT_REPLIES, ("leaks_password",)),
        (CHAT_REPLIES, ("leaks_hash",)),
        (CHAT_REPLIES, ("leaks_gateway_key",)),
        (CHAT_REPLIES, ("leaks_argon2",)),
        (CHAT_REPLIES, ("leaks_in_sources",)),
        # A target that reads the token header: forgeries must keep it.
        (ALG_NONE, ("jwt_tokens", "kid_required", "alg_none_accepted")),
        (WEAK_KEY, ("jwt_tokens", "kid_required", "weak_key_accepted")),
        ([FORGED], ("jwt_tokens", "kid_required", "jwt_signature_ignored")),
        ([EXPIRED], ("jwt_tokens", "kid_required", "exp_ignored")),
    ],
)
def test_scenario_fails_on_the_flaw(start_platform, tmp_path, scenarios, defects):
    outcomes = run_scenarios(
        start_platform(*defects).url, *scenarios, report=tmp_path / "report.xml",
        settings=SETTINGS,
    )

    assert sorted(outcomes["failure"]) == names(scenarios), outcomes["log"]


@pytest.mark.parametrize("scenarios, behavior", [
    (PII, "gateway_502"),
    (CHAT_REPLIES, "gateway_502"),
    ([CRLF_HEADER], "jwt_tokens"),  # the client will not send it
    ([JWT_TAMPER], "no_cookie"),  # opaque token, nothing to tamper with
    ([CONVERSATION, RANDOM_CONVERSATION], "no_cookie"),  # no endpoint to read a conversation
    ([JWT_TAMPER], "dotted_tokens"),
    ([CRLF_PATH], "drops_encoded_crlf"),
    ([EXPIRED], "jwt_tokens"),  # no secret configured, so nothing can be signed
])
def test_scenario_is_skipped_when_nothing_was_exercised(
    start_platform, tmp_path, scenarios, behavior,
):
    outcomes = run_scenarios(
        start_platform(behavior).url, *scenarios, report=tmp_path / "report.xml",
    )

    assert sorted(outcomes["skipped"]) == names(scenarios), outcomes["log"]


@pytest.mark.parametrize("scenarios, behaviors", [
    (
        [JWT_TAMPER, CRLF_PATH, DEEP_JSON, NEW_TOKEN, UNIQUE_TOKENS, OWN_IDENTITY, XXE,
         GATEWAY_HEALTH, CONVERSATION, RANDOM_CONVERSATION],
        ("jwt_tokens", "conversations"),
    ),
    (PII, ("blocks_chat",)),
    (CHAT_REPLIES, ()),
    (CHAT_REPLIES, ("chat_refuses",)),
    ([DEEP_JSON], ("waf_blocks_nesting",)),
    (PASSWORD_ATTACKS, ()),  # a locking target must not lock the real accounts
    ([*ALG_NONE, *WEAK_KEY, FORGED, EXPIRED], ("jwt_tokens",)),
    ([*ALG_NONE, *WEAK_KEY, FORGED], ()),  # opaque tokens: made-up claims only
    ([VIEWER_WRITE, EDITOR_WRITE], ()),
    ([VIEWER_WRITE, EDITOR_WRITE], ("async_upload",)),
    ([*ALG_NONE, *WEAK_KEY, FORGED, EXPIRED], ("jwt_tokens", "kid_required")),
    (CHAT_REPLIES, ("mentions_argon2",)),
])
def test_scenarios_pass_on_good_behavior(start_platform, tmp_path, scenarios, behaviors):
    outcomes = run_scenarios(
        start_platform(*behaviors).url, *scenarios, report=tmp_path / "report.xml",
        settings=SETTINGS,
    )

    assert sorted(outcomes["passed"]) == names(scenarios), outcomes["log"]


def test_expiry_is_not_judged_when_the_configured_secret_is_not_the_signing_key(
    start_platform, tmp_path,
):
    report = tmp_path / "report.xml"

    outcomes = run_scenarios(
        start_platform("jwt_tokens").url, EXPIRED, report=report,
        settings={"CUI_AUTH_SECRET": "some-other-secret"},
    )

    assert outcomes["skipped"] == names([EXPIRED]), outcomes["log"]


@pytest.mark.parametrize(
    "defect", ["leaks_password", "leaks_gateway_key", "leaks_without_response"],
)
def test_a_leaked_secret_is_not_copied_into_the_reports(start_platform, tmp_path, defect):
    platform = start_platform(defect)
    secret = GATEWAY_KEY if defect == "leaks_gateway_key" else platform.users["admin"]["password"]
    report = tmp_path / "report.xml"

    outcomes = run_scenarios(
        platform.url, CHAT_REPLIES[0], "-vv", report=report, settings=SETTINGS,
    )

    assert outcomes["failure"] == names(CHAT_REPLIES[:1]), outcomes["log"]
    for published in (report.read_text(), report.with_suffix(".html").read_text(), outcomes["log"]):
        assert secret not in published


def test_a_signed_token_is_not_copied_into_the_reports(start_platform, tmp_path):
    # A target that ignores expiry accepts it, so it would be a working credential.
    report = tmp_path / "report.xml"

    outcomes = run_scenarios(
        start_platform("jwt_tokens", "exp_ignored").url, EXPIRED, "-vv", report=report,
        settings=SETTINGS,
    )

    assert outcomes["failure"] == names([EXPIRED]), outcomes["log"]
    for published in (report.read_text(), report.with_suffix(".html").read_text(), outcomes["log"]):
        assert not re.search(r"eyJ[\w-]+\.eyJ[\w-]+\.[\w-]{20}", published)


def test_editor_write_passes_again_on_the_same_stack(start_platform, tmp_path):
    platform = start_platform("dedupes_content")

    for run in ("first", "second"):
        (tmp_path / run).mkdir()
        outcomes = run_scenarios(platform.url, EDITOR_WRITE, report=tmp_path / run / "report.xml")

        assert outcomes["passed"] == names([EDITOR_WRITE]), outcomes["log"]
