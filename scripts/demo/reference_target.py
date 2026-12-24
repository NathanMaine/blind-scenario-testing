#!/usr/bin/env python3
"""
Serve the built-in reference target until interrupted.

    python scripts/demo/reference_target.py              # behaves correctly
    python scripts/demo/reference_target.py cors_reflect # with planted flaws

Prints the URL to point APP_URL and GATEWAY_URL at. Flaw names are the
`defects` checked in tests/fake_platform.py. It listens on 127.0.0.1 only.
"""

import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tests.fake_platform import FakePlatform  # noqa: E402


def main(args: list[str]) -> None:
    if args and args[0] in ("-h", "--help"):
        print(__doc__.strip())
        return
    print(FakePlatform(*args).url, flush=True)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main(sys.argv[1:])
