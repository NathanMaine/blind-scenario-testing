"""Configuration the docs ask the user to set must actually take effect."""

import json
import os
import re
import subprocess
import sys

import pytest

from envfile import load_env_file
from tests.fake_platform import fixture_users
from tests.support import REPO, make, run_scenarios, target_env

pytestmark = pytest.mark.timeout(150)

CLOSED_PORT_URL = "http://127.0.0.1:1"


def run_script(project, script, env):
    return subprocess.run(
        [sys.executable, script], cwd=project, env=env,
        check=False, capture_output=True, text=True, timeout=40,
    )


@pytest.mark.parametrize(
    "dotenv, shell_value, expected",
    [
        ('PLATFORM_PATH="/from/dotenv"\n', None, "/from/dotenv"),
        ("PLATFORM_PATH=/from/dotenv\n", "/from/shell", "/from/shell"),
        ("", None, "../cmmc-expert-platform-v3"),
    ],
)
def test_makefile_platform_path_precedence(project, docker_log, dotenv, shell_value, expected):
    (project / ".env").write_text(dotenv)
    extra = {"PLATFORM_PATH": shell_value} if shell_value else {}

    result = make(project, docker_log, "down", CLOSED_PORT_URL, **extra)

    assert result.returncode == 0, result.stderr
    assert f"PLATFORM_PATH={expected} " in docker_log.read_text()


@pytest.mark.parametrize("script", ["fixtures/seed.py", "fixtures/wait_for_health.py"])
def test_scripts_read_app_url_from_dotenv(project, start_platform, script):
    url = start_platform().url
    (project / ".env").write_text(f'# target\nexport APP_URL="{url}"\n')
    env = target_env(url, HEALTH_TIMEOUT_SECONDS="2")
    del env["APP_URL"]

    result = run_script(project, script, env)

    assert result.returncode == 0, result.stdout + result.stderr


def test_shell_environment_wins_over_dotenv(project, start_platform):
    (project / ".env").write_text(f"APP_URL={CLOSED_PORT_URL}\n")

    result = run_script(project, "fixtures/seed.py", target_env(start_platform().url))

    assert result.returncode == 0, result.stdout + result.stderr


def test_scenarios_read_urls_from_dotenv(project, start_platform, tmp_path):
    url = start_platform().url
    (project / ".env").write_text(f"APP_URL={url}  # inline comment\nGATEWAY_URL='{url}'\n")
    env = target_env(url)
    del env["APP_URL"], env["GATEWAY_URL"]

    result = subprocess.run(
        [sys.executable, "-m", "pytest", "scenarios/health", "-o", "addopts=", "-p",
         "no:cacheprovider"],
        cwd=project, env=env, check=False, capture_output=True, text=True, timeout=55,
    )

    assert result.returncode == 0, result.stdout + result.stderr


def test_scenarios_use_the_admin_credentials_in_users_json(project, start_platform, tmp_path):
    users_file = project / "fixtures" / "users.json"
    data = json.loads(users_file.read_text())
    data["bootstrap_admin"] = {"username": "root", "password": "ChangedPass14chars!", "role": "admin"}
    users_file.write_text(json.dumps(data))
    users = fixture_users()
    del users["admin"]
    users["root"] = {"password": "ChangedPass14chars!", "role": "admin"}

    outcomes = run_scenarios(
        start_platform(users=users).url,
        "scenarios/auth/test_login_flows.py", "scenarios/auth/test_cookie_security.py",
        report=tmp_path / "report.xml", project=project,
    )

    assert not outcomes["failure"] and not outcomes["error"], outcomes["log"]


def test_dotenv_matches_compose_on_duplicate_keys_and_bom(tmp_path, monkeypatch):
    for key in ("BST_FIRST", "BST_DUPLICATE", "BST_EMPTIED"):
        monkeypatch.setenv(key, "placeholder")
        monkeypatch.delenv(key)
    env_file = tmp_path / ".env"
    env_file.write_text(
        "BST_FIRST=bom\nBST_DUPLICATE=old\nBST_DUPLICATE=new\nBST_EMPTIED=x\nBST_EMPTIED=\n",
        encoding="utf-8-sig",
    )

    load_env_file(env_file)

    assert os.environ.get("BST_FIRST") == "bom"
    assert os.environ.get("BST_DUPLICATE") == "new"
    assert "BST_EMPTIED" not in os.environ


def test_admin_password_from_dotenv_reaches_seed_and_scenarios(project, start_platform, tmp_path):
    # docker-compose.test.yml gives the platform this password, so the tests must use it too.
    users = fixture_users()
    users["admin"]["password"] = "FromDotenv14chars!"
    url = start_platform(users=users).url
    (project / ".env").write_text("CUI_BOOTSTRAP_ADMIN_PASSWORD=FromDotenv14chars!\n")

    seeded = run_script(project, "fixtures/seed.py", target_env(url))
    outcomes = run_scenarios(
        url, "scenarios/auth/test_login_flows.py",
        report=tmp_path / "report.xml", project=project,
    )

    assert seeded.returncode == 0, seeded.stdout + seeded.stderr
    assert not outcomes["failure"] and not outcomes["error"], outcomes["log"]


def test_no_scenario_hardcodes_a_fixture_login_password():
    users = fixture_users()
    passwords = [users["admin"]["password"], users["test_viewer"]["password"]]

    offenders = [
        f"{path.relative_to(REPO)}"
        for path in (REPO / "scenarios").rglob("*.py")
        if any(password in path.read_text() for password in passwords)
    ]

    assert not offenders


@pytest.mark.parametrize("value", ["Abc$Secret14chars", '"Abc$Secret14chars"'])
def test_password_that_compose_would_rewrite_is_rejected(tmp_path, monkeypatch, value):
    monkeypatch.setenv("CUI_BOOTSTRAP_ADMIN_PASSWORD", "restored-after-test")
    monkeypatch.delenv("CUI_BOOTSTRAP_ADMIN_PASSWORD")
    dotenv = tmp_path / ".env"
    dotenv.write_text(f"CUI_BOOTSTRAP_ADMIN_PASSWORD={value}\n")

    with pytest.raises(SystemExit, match="single quotes"):
        load_env_file(dotenv)


@pytest.mark.parametrize(
    "line, shell_value, expected",
    [
        ("'Abc$Secret14chars'", None, "Abc$Secret14chars"),
        ("Abc$Secret14chars", "FromTheShell14chars", "FromTheShell14chars"),
    ],
)
def test_password_with_a_dollar_sign_is_accepted_when_compose_agrees(
    tmp_path, monkeypatch, line, shell_value, expected,
):
    monkeypatch.setenv("CUI_BOOTSTRAP_ADMIN_PASSWORD", shell_value or "restored-after-test")
    if not shell_value:
        monkeypatch.delenv("CUI_BOOTSTRAP_ADMIN_PASSWORD")
    dotenv = tmp_path / ".env"
    dotenv.write_text(f"CUI_BOOTSTRAP_ADMIN_PASSWORD={line}\n")

    load_env_file(dotenv)

    assert os.environ["CUI_BOOTSTRAP_ADMIN_PASSWORD"] == expected


def test_make_up_stops_before_docker_on_a_password_compose_would_rewrite(project, docker_log):
    (project / ".env").write_text("CUI_BOOTSTRAP_ADMIN_PASSWORD=Abc$Secret14chars\n")

    result = make(project, docker_log, "up", CLOSED_PORT_URL)

    assert result.returncode != 0
    assert "single quotes" in result.stderr
    assert docker_log.read_text() == ""


def test_compose_stack_runs_the_platforms_own_code():
    # A file mounted over the app would hide changes made to the platform.
    compose = (REPO / "docker-compose.test.yml").read_text()

    assert ":/app/app" not in compose


def test_gateway_config_placeholder_holds_no_key_hash():
    example = (REPO / "gateway-test-config.example.json").read_text()

    assert json.loads(example)["auth"]["api_keys"]["orchestrator"].startswith("REPLACE_WITH")
    assert not re.search(r"[0-9a-fA-F]{64}", example)


def test_filled_gateway_config_cannot_be_committed_by_accident():
    assert "gateway-test-config.json" in (REPO / ".gitignore").read_text().splitlines()


def test_default_gateway_config_sends_chat_to_the_mock_llm():
    config = json.loads((REPO / "gateway-test-config.example.json").read_text())
    compose = (REPO / "docker-compose.test.yml").read_text()
    gateway = re.search(r"^  gateway:\n(.*?)(?=^  [a-z])", compose, re.M | re.S)[1]

    for name, alias in config["aliases"].items():
        provider = config["providers"][alias["provider"]]
        assert provider["base_url"] == "http://mock-llm:11434/v1", name
        # The gateway answers with a fixed stub when this variable is empty.
        assert re.search(rf"^\s*- {provider['api_key_env']}=[^$\s]+$", gateway, re.M), name


def test_published_ports_are_reachable_from_this_machine_only():
    # The stack's default admin password is public, so nobody else may reach it.
    compose = (REPO / "docker-compose.test.yml").read_text()
    blocks = re.findall(r"^ +ports:\n((?: +[-#].*\n)+)", compose, re.M)
    published = [port for block in blocks for port in re.findall(r'^ +- "?([^"\n]+)', block, re.M)]

    # One-line port lists and host networking would slip past the check below.
    assert not re.search(r"^ +(ports:[ \t]*\S|network_mode:)", compose, re.M)
    assert published
    assert all(port.startswith("127.0.0.1:") for port in published), published


def test_mock_llm_claims_no_host_port():
    # 11434 is Ollama's port. Publishing it sends the host's localhost:11434 to the mock.
    compose = (REPO / "docker-compose.test.yml").read_text()
    mock = re.search(r"^  mock-llm:\n(.*?)(?=^  [a-z])", compose, re.M | re.S)[1]

    assert "ports:" not in mock
