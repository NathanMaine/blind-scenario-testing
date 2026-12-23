"""
Load KEY=VALUE pairs from the repo's .env file.

Variables already set in the shell win. Empty values are ignored. `$VAR`
references are not expanded. Docker Compose does expand them unless the value is
single-quoted, so such an admin password is rejected here.
"""

import os
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parent / ".env"
PASSWORD = "CUI_BOOTSTRAP_ADMIN_PASSWORD"


def load_env_file(path: Path = ENV_FILE) -> None:
    if not path.is_file():
        return
    values = {}
    literal = set()  # keys whose value Compose takes as written
    # Like Docker Compose: a byte-order mark is skipped and the last assignment wins.
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip().removeprefix("export ").strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip()
        literal.discard(key)
        if value[:1] == "'" and value.count("'") >= 2:
            literal.add(key)
        if value[:1] in ('"', "'") and value.count(value[0]) >= 2:
            value = value[1 : value.index(value[0], 1)]
        else:
            value = value.split(" #", 1)[0].rstrip()
        values[key] = value
    if (
        PASSWORD not in os.environ
        and PASSWORD not in literal
        and "$" in values.get(PASSWORD, "")
    ):
        raise SystemExit(
            f"ERROR: {PASSWORD} in {path} contains '$'. Docker Compose would change it. "
            "Wrap the value in single quotes."
        )
    for key, value in values.items():
        if value:
            os.environ.setdefault(key, value)
