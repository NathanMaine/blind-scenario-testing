#!/usr/bin/env python3
"""
Look for local identifiers and secrets in the docs, demo media and diff.

    python scripts/demo/privacy_scan.py     # exit 1 on any hit

Local identifiers (user, home, host, git identity, .env values) are compared in
memory. Only the category and the file of a hit are printed, never the value.
"""

import getpass
import re
import shutil
import socket
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

PATTERNS = {
    "api key or token": r"\bsk-[A-Za-z0-9_-]{16,}|\bgh[pousr]_[A-Za-z0-9]{20,}|\bAKIA[0-9A-Z]{16}\b",
    "bearer or JWT token": r"Bearer [A-Za-z0-9._-]{24,}|eyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{20,}",
    "private key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "private IP address": r"(?<![\d.])(10\.\d{1,3}|192\.168|172\.(1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}(?![\d.])",
    "local home path": r"/(Users|home)/[A-Za-z][\w.-]+|[A-Z]:\\Users\\\w+",
    "local temp path": r"/private/(?:tmp|var)/\w|/var/folders/\w",
    "email outside RFC 2606": (
        r"\b[\w.+-]+@(?!(?:[\w-]+\.)*(?:example\.(?:com|org|net)|example|test|invalid)\b)"
        r"[A-Za-z][\w-]*(?:\.[\w-]+)*\.[A-Za-z]{2,}\b"
    ),
}
# Compressed media bytes match the looser patterns by chance, so binary files get
# only these (and the local identifiers). Their text is checked by OCR and, at
# recording time, against the page transcript.
BINARY = (".png", ".gif", ".mp4", ".webm")
BINARY_PATTERNS = ("api key or token", "bearer or JWT token", "private key")


def _env_values(path: Path) -> set[str]:
    if not path.is_file():
        return set()
    values = set()
    for line in path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            values.add(line.split("=", 1)[1].strip().strip("\"'"))
    return values


def _git(*args: str) -> str:
    return subprocess.run(
        ["git", "--no-pager", *args], cwd=REPO, capture_output=True, text=True, check=False,
    ).stdout


def blocklist() -> dict[str, list[re.Pattern]]:
    """Patterns for this machine's identifiers. Never written anywhere."""
    host = socket.gethostname()
    words = {
        "user name": {getpass.getuser()},
        "home directory": {str(Path.home())},
        "host name": {host, host.split(".")[0]},
        "parent directory": {str(REPO.parent)},
        "git identity": {_git("config", "user.name").strip(), _git("config", "user.email").strip()},
        # Values published in .env.example are not secrets.
        "local .env value": {
            v for v in _env_values(REPO / ".env") - _env_values(REPO / ".env.example") if len(v) >= 6
        },
    }
    return {
        label: [re.compile(rf"(?<!\w){re.escape(v)}(?!\w)", re.IGNORECASE) for v in values if v]
        for label, values in words.items()
    }


def scan_text(text: str, blocked: dict, patterns: tuple = tuple(PATTERNS)) -> list[str]:
    """Categories found in `text`."""
    hits = [label for label, found in blocked.items() if any(p.search(text) for p in found)]
    return hits + [label for label in patterns if re.search(PATTERNS[label], text)]


def targets() -> dict[str, str]:
    """Name -> text for everything that is published with the demo."""
    found = {"README.md": (REPO / "README.md").read_text(encoding="utf-8")}
    for folder in ("docs", "scripts/demo"):
        for path in sorted((REPO / folder).rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts:
                found[str(path.relative_to(REPO))] = path.read_bytes().decode("latin-1")
    added, name = {}, ""
    for line in _git("diff").splitlines():
        if line.startswith("+++ "):
            name = line[6:]
        elif line.startswith("+"):
            added.setdefault(name, []).append(line[1:])
    found.update({f"diff: {k}": "\n".join(v) for k, v in added.items()})
    if shutil.which("tesseract"):
        for path in sorted((REPO / "docs" / "demo" / "screenshots").glob("*.png")):
            found[f"OCR: {path.name}"] = subprocess.run(
                ["tesseract", str(path), "stdout"], capture_output=True, text=True, check=False,
            ).stdout
    return found


def main() -> int:
    blocked = blocklist()
    checked = targets()
    failures = {}
    for name, text in checked.items():
        binary = name.endswith(BINARY) and not name.startswith(("OCR:", "diff:"))
        if hits := scan_text(text, blocked, BINARY_PATTERNS if binary else tuple(PATTERNS)):
            failures[name] = hits
    for name, hits in failures.items():
        print(f"HIT  {name}: {', '.join(hits)}")
    ocr = "with" if shutil.which("tesseract") else "without"
    print(f"Scanned {len(checked)} items ({ocr} OCR): {len(failures)} with hits.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
