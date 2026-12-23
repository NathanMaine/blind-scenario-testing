"""
Wait until the app's /health answers, or exit non-zero with the reason.

Inputs (environment):
    APP_URL                 default http://localhost:18080
    HEALTH_TIMEOUT_SECONDS  default 180
"""

import os
import sys
import time

import httpx

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from envfile import load_env_file


def main() -> int:
    load_env_file()
    url = os.environ.get("APP_URL", "http://localhost:18080").rstrip("/") + "/health"
    raw_timeout = os.environ.get("HEALTH_TIMEOUT_SECONDS", "180")
    try:
        timeout = float(raw_timeout)
    except ValueError:
        print(f"HEALTH_TIMEOUT_SECONDS must be a number, got '{raw_timeout}'", file=sys.stderr)
        return 1

    deadline = time.monotonic() + timeout
    while True:
        try:
            status = httpx.get(url, timeout=5.0).status_code
            if status < 400:
                print("Services ready.")
                return 0
            last = f"HTTP {status}"
        except (httpx.HTTPError, httpx.InvalidURL) as e:
            last = f"{type(e).__name__}: {e}"
        if time.monotonic() >= deadline:
            break
        time.sleep(1)

    print(
        f"App not healthy after {timeout:g}s: {url} ({last}).\n"
        "Check that the orchestrator and gateway containers started.\n"
        "For logs, run 'make up' (it leaves containers running), then "
        "'docker compose -f docker-compose.test.yml logs'.",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
