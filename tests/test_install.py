"""The documented setup step must work on a clean environment."""

import subprocess
import venv

from tests.support import copy_repo


def test_documented_editable_install_succeeds(tmp_path):
    project = copy_repo(tmp_path / "project")
    venv.create(tmp_path / "venv", with_pip=True)
    python = tmp_path / "venv" / "bin" / "python"

    result = subprocess.run(
        [python, "-m", "pip", "install", "--no-deps", "-e", str(project)],
        check=False, capture_output=True, text=True, timeout=55,
    )

    assert result.returncode == 0, result.stdout + result.stderr
