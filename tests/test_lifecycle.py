"""A failed lifecycle stage must fail the command and still tear down."""

import os
import shutil
import signal
import subprocess
import sys
import time

import pytest

from tests.fake_platform import fixture_users
from tests.support import configure_gateway, copy_repo, make, target_env

pytestmark = pytest.mark.timeout(150)

CLOSED_PORT_URL = "http://127.0.0.1:1"
PLATFORM_FILES = {
    "orchestrator/pyproject.toml": 'dependencies = ["sqlcipher3-binary"]\n',
    "orchestrator/Dockerfile": (
        "RUN apt-get install libsqlcipher-dev\nRUN python -m spacy download en_core_web_lg\n"
    ),
}


@pytest.fixture
def platform_source(tmp_path):
    root = tmp_path / "platform"
    (root / "orchestrator").mkdir(parents=True)
    for name, text in PLATFORM_FILES.items():
        (root / name).write_text(text)
    return root


def assert_unpatched(root):
    for name, text in PLATFORM_FILES.items():
        assert (root / name).read_text() == text, f"{name} left patched"


def test_up_fails_when_the_app_never_becomes_healthy(project, docker_log, platform_source):
    result = make(project, docker_log, "up", CLOSED_PORT_URL, PLATFORM_PATH=str(platform_source))
    assert_unpatched(platform_source)

    assert result.returncode != 0, result.stdout + result.stderr
    assert "not healthy" in result.stderr
    assert "'make up'" in result.stderr  # a failed sweep removes the containers


def test_up_succeeds_when_the_app_is_healthy(
    project, docker_log, start_platform, platform_source,
):
    result = make(
        project, docker_log, "up", start_platform().url, PLATFORM_PATH=str(platform_source),
    )
    assert_unpatched(platform_source)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Services ready." in result.stdout


@pytest.mark.parametrize("already_compatible", [False, True])
def test_up_leaves_the_platforms_own_backup_files_alone(
    project, docker_log, start_platform, platform_source, already_compatible,
):
    orchestrator = platform_source / "orchestrator"
    if already_compatible:  # nothing to patch
        (orchestrator / "pyproject.toml").write_text('dependencies = ["sqlcipher3"]\n')
        (orchestrator / "Dockerfile").write_text("RUN apt-get install gcc\nRUN pip install bcrypt\n")
    originals = {path.name: path.read_text() for path in orchestrator.iterdir()}
    own = {f"{name}.{kind}": f"my {kind} of {name}\n" for name in originals for kind in ("bak", "tmp")}
    for name, text in own.items():
        (orchestrator / name).write_text(text)

    result = make(
        project, docker_log, "up", start_platform().url, PLATFORM_PATH=str(platform_source),
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert {path.name: path.read_text() for path in orchestrator.iterdir()} == originals | own


@pytest.mark.parametrize("interrupt", [signal.SIGINT, signal.SIGTERM])
def test_interrupting_the_build_restores_the_platform_source(
    project, docker_log, platform_source, interrupt,
):
    started = docker_log.parent / "building"
    stub = docker_log.parent / "stubs" / "docker"
    stub.write_text(f'#!/bin/sh\ntouch "{started}"\nexec sleep 30\n')
    env = target_env(CLOSED_PORT_URL, PLATFORM_PATH=str(platform_source))
    env["PATH"] = f"{stub.parent}{os.pathsep}{env['PATH']}"

    # Its own process group, signalled as a whole, as Ctrl-C does.
    with subprocess.Popen(
        ["make", "up"], cwd=project, env=env, start_new_session=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL),
    ) as process:
        deadline = time.monotonic() + 30
        while not started.exists():
            assert time.monotonic() < deadline, "the build never started"
            time.sleep(0.1)
        os.killpg(process.pid, interrupt)
        stdout, stderr = process.communicate(timeout=30)

    assert_unpatched(platform_source)
    assert process.returncode != 0, stdout + stderr


def test_sweep_tears_down_when_a_stage_fails(
    project, docker_log, start_platform, platform_source,
):
    users = fixture_users()
    users["admin"]["password"] = "not-the-fixture-password"

    result = make(
        project, docker_log, "sweep", start_platform(users=users).url,
        PLATFORM_PATH=str(platform_source),
    )

    assert result.returncode != 0, result.stdout + result.stderr
    assert " down -v" in docker_log.read_text()


@pytest.mark.parametrize("defects, expected_exit", [((), 0), (("upload_500",), 1)])
def test_seed_exit_code_reflects_upload_outcome(start_platform, project, defects, expected_exit):
    url = start_platform(*defects).url

    result = subprocess.run(
        [sys.executable, "fixtures/seed.py"], check=False, cwd=project, env=target_env(url),
        capture_output=True, text=True, timeout=30,
    )

    assert result.returncode == expected_exit, result.stdout + result.stderr


def test_sweep_passes_end_to_end_against_a_compliant_target(
    tmp_path, docker_log, start_platform, platform_source,
):
    project = configure_gateway(copy_repo(tmp_path / "core", core_only=True))

    result = make(
        project, docker_log, "sweep", start_platform().url, PLATFORM_PATH=str(platform_source),
    )
    assert_unpatched(platform_source)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "33 passed, 1 skipped" in result.stdout
    assert (project / "reports" / "results.xml").exists()
    assert " down -v" in docker_log.read_text()


def test_seed_ignores_hidden_files_in_the_documents_folder(start_platform, project):
    (project / "fixtures" / "documents" / ".DS_Store").write_bytes(b"finder metadata")

    result = subprocess.run(
        [sys.executable, "fixtures/seed.py"], check=False, cwd=project,
        env=target_env(start_platform("reject_hidden_files").url),
        capture_output=True, text=True, timeout=30,
    )

    assert result.returncode == 0, result.stdout + result.stderr


def test_up_patches_and_restores_a_platform_path_containing_spaces(
    tmp_path, project, docker_log, start_platform, platform_source,
):
    spaced = tmp_path / "cmmc project" / "platform"
    spaced.parent.mkdir()
    platform_source.rename(spaced)
    (project / ".env").write_text(f'PLATFORM_PATH="{spaced}"\n')
    # Record what the image build would see.
    stub = docker_log.parent / "stubs" / "docker"
    stub.write_text(
        '#!/bin/sh\ncat "$PLATFORM_PATH/orchestrator/pyproject.toml" >> "$DOCKER_LOG"\n'
    )

    result = make(project, docker_log, "up", start_platform().url)

    assert result.returncode == 0, result.stdout + result.stderr
    assert '"sqlcipher3"' in docker_log.read_text(), "build saw the unpatched file"
    assert_unpatched(spaced)


def test_up_fails_early_when_platform_path_is_wrong(tmp_path, project, docker_log, start_platform):
    result = make(
        project, docker_log, "up", start_platform().url,
        PLATFORM_PATH=str(tmp_path / "nowhere"),
    )

    assert result.returncode != 0, result.stdout + result.stderr
    assert "PLATFORM_PATH" in result.stderr
    assert " up " not in docker_log.read_text()


@pytest.mark.parametrize(
    "copy_the_example, message",
    [(False, "is missing"), (True, "still holds the placeholder")],
)
def test_make_up_stops_before_docker_without_a_filled_gateway_config(
    tmp_path, docker_log, platform_source, copy_the_example, message,
):
    # Without the file, Docker would mount a new empty folder and the gateway would crash.
    clone = copy_repo(tmp_path / "clone")
    if copy_the_example:
        shutil.copy(clone / "gateway-test-config.example.json", clone / "gateway-test-config.json")

    result = make(clone, docker_log, "up", CLOSED_PORT_URL, PLATFORM_PATH=str(platform_source))

    assert result.returncode != 0
    assert message in result.stderr
    assert docker_log.read_text() == ""
    assert_unpatched(platform_source)
