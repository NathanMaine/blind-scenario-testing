"""
Platform scenarios must fail on the flaw they name, and must not pass when the
behavior was never exercised.
"""

import pytest

from tests.support import run_scenarios

SECURITY = "scenarios/security"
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
        (PAYLOAD_LOOPS, ("leak_after_outage",)),  # a 502 must not end the loop
        (CHAT_REPLIES, ("no_response_field",)),
        ([NEW_TOKEN, UNIQUE_TOKENS], ("login_500",)),
        ([BRUTE_FORCE], ("no_lockout",)),
    ],
)
def test_scenario_fails_on_the_flaw(start_platform, tmp_path, scenarios, defects):
    outcomes = run_scenarios(
        start_platform(*defects).url, *scenarios, report=tmp_path / "report.xml",
    )

    assert sorted(outcomes["failure"]) == names(scenarios), outcomes["log"]


@pytest.mark.parametrize("scenarios, behavior", [
    (PII, "gateway_502"),
    (CHAT_REPLIES, "gateway_502"),
    ([CRLF_HEADER], "jwt_tokens"),  # the client will not send it
    ([JWT_TAMPER], "no_cookie"),  # opaque token, nothing to tamper with
    ([CONVERSATION], "no_cookie"),  # no endpoint to read a conversation
    ([JWT_TAMPER], "dotted_tokens"),
    ([CRLF_PATH], "drops_encoded_crlf"),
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
         GATEWAY_HEALTH, CONVERSATION],
        ("jwt_tokens", "conversations"),
    ),
    (PII, ("blocks_chat",)),
    (CHAT_REPLIES, ()),
    (CHAT_REPLIES, ("chat_refuses",)),
    ([DEEP_JSON], ("waf_blocks_nesting",)),
    (PASSWORD_ATTACKS, ()),  # a locking target must not lock the real accounts
])
def test_scenarios_pass_on_good_behavior(start_platform, tmp_path, scenarios, behaviors):
    outcomes = run_scenarios(
        start_platform(*behaviors).url, *scenarios, report=tmp_path / "report.xml",
    )

    assert sorted(outcomes["passed"]) == names(scenarios), outcomes["log"]
