"""Fixtures for the framework's own tests."""

import pytest

from tests.fake_platform import FakePlatform
from tests.support import configure_gateway, copy_repo


@pytest.fixture
def start_platform():
    """Start a reference target with the given defects; closed after the test."""
    started = []

    def start(*defects, **kwargs):
        started.append(FakePlatform(*defects, **kwargs))
        return started[-1]

    yield start
    for platform in started:
        platform.close()


@pytest.fixture
def project(tmp_path):
    return configure_gateway(copy_repo(tmp_path / "project"))


@pytest.fixture
def docker_log(tmp_path):
    """Replace `docker` with a recorder so no containers are touched."""
    bin_dir = tmp_path / "stubs"
    bin_dir.mkdir()
    stub = bin_dir / "docker"
    stub.write_text('#!/bin/sh\necho "PLATFORM_PATH=${PLATFORM_PATH-unset} $*" >> "$DOCKER_LOG"\n')
    stub.chmod(0o755)
    log = tmp_path / "docker.log"
    log.touch()
    return log
