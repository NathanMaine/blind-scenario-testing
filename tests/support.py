"""Helpers for the framework's own tests (not scenarios against a target)."""

import os
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]

# Scenario files the reference target implements. The platform-specific v2 files
# need endpoints (logout, conversations, rate limits) it does not have.
CORE_SCENARIOS = [
    "scenarios/auth/test_cookie_security.py",
    "scenarios/auth/test_login_flows.py",
    "scenarios/authz/test_privilege_escalation.py",
    "scenarios/authz/test_rbac_enforcement.py",
    "scenarios/chat",
    "scenarios/health",
    "scenarios/security/test_injection_attacks.py",
    "scenarios/security/test_security_headers.py",
]

# Settings a developer's shell or .env may carry; tests set what they need.
CONFIG_VARIABLES = (
    "PLATFORM_PATH", "CUI_BOOTSTRAP_ADMIN_PASSWORD", "HEALTH_TIMEOUT_SECONDS",
    "UI_TIMEOUT_MS", "PYTEST_ADDOPTS", "CUI_AUTH_SECRET", "CUI_GATEWAY_API_KEY",
    "GEMINI_API_KEY",
)


def copy_repo(destination: Path, core_only: bool = False) -> Path:
    """Copy the framework without VCS data, secrets, environments or outputs."""
    skip = shutil.ignore_patterns(
        ".git", ".venv", ".env*", "reports", "build", "dist", "node_modules",
        "__pycache__", ".pytest_cache", "*.egg-info", "gateway-test-config.json",
        "RELEASE-PREP.md",  # local release notes that hold secrets
    )
    core = [REPO / path for path in [*CORE_SCENARIOS, "scenarios/ui"]]

    def ignore(folder: str, names: list[str]) -> set[str]:
        ignored = set(skip(folder, names))
        for name in names:
            path = Path(folder, name)
            nested_clone = (path / ".git").exists()
            platform_specific = (
                core_only
                and name.startswith("test_")
                and "scenarios" in path.parts
                and not any(path == c or c in path.parents for c in core)
            )
            if nested_clone or platform_specific:
                ignored.add(name)
        return ignored

    shutil.copytree(REPO, destination, ignore=ignore)
    return destination


def configure_gateway(project: Path) -> Path:
    """Stand in for the filled-in gateway config that `make up` requires."""
    (project / "gateway-test-config.json").write_text("{}\n")
    return project


def target_env(url: str, **extra: str) -> dict:
    """Process environment that points the framework at one target."""
    venv_bin = str(Path(sys.executable).parent)
    env = {
        **{k: v for k, v in os.environ.items() if k not in CONFIG_VARIABLES},
        "APP_URL": url,
        "GATEWAY_URL": url,
        "NO_PROXY": "127.0.0.1,localhost",
        "PATH": f"{venv_bin}{os.pathsep}{os.environ['PATH']}",
    }
    env.update(extra)
    return env


def run_scenarios(
    url: str, *targets: str, report: Path, project: Path | None = None,
    settings: dict | None = None,
) -> dict:
    """Run scenarios in a subprocess and return test names grouped by outcome."""
    project = project or copy_repo(report.parent / "project-copy")
    # The real pytest.ini options apply; only the report locations are redirected.
    result = subprocess.run(
        [
            sys.executable, "-m", "pytest", *targets, "-p", "no:cacheprovider",
            f"--junitxml={report}", f"--html={report.with_suffix('.html')}",
        ],
        cwd=project, env=target_env(url, **(settings or {})), check=False,
        capture_output=True, text=True, timeout=55,
    )
    assert report.exists(), result.stdout + result.stderr
    outcomes: dict[str, Any] = {"passed": [], "failure": [], "error": [], "skipped": [], "log": result.stdout}
    for case in ET.parse(report).iter("testcase"):
        tags = [c.tag for c in case if c.tag in ("failure", "error", "skipped")]
        outcomes[tags[0] if tags else "passed"].append(case.get("name"))
    return outcomes


def make(project: Path, docker_log: Path, goal: str, url: str, **extra: str):
    """Run a Makefile goal with `docker` stubbed out."""
    env = target_env(url, DOCKER_LOG=str(docker_log), **{"HEALTH_TIMEOUT_SECONDS": "2", **extra})
    env["PATH"] = f"{docker_log.parent / 'stubs'}{os.pathsep}{env['PATH']}"
    return subprocess.run(
        ["make", goal], cwd=project, env=env, check=False, capture_output=True, text=True, timeout=120,
    )
