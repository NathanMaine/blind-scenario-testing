#!/usr/bin/env python3
"""
Record the demo media under docs/demo/ from real commands.

    source .venv/bin/activate
    python scripts/demo/run_demo_capture.py [--skip-selftest]

Every command shown is run now, against the built-in reference target and the
mock LLM on 127.0.0.1. No platform, Docker or .env value is used: every command
runs in a temporary copy of the framework. The only edits to the output are path
replacements.

Needs ffmpeg, curl, jq, Chromium for Playwright, and network access once to
install fastapi and uvicorn for the mock LLM into a temporary environment.
Temporary files are left in the system temp directory.
"""

import argparse
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import venv
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import privacy_scan  # noqa: E402

REPO = privacy_scan.REPO
OUT = REPO / "docs" / "demo"
COPIED = ("ci", "scenarios", "fixtures", "tests", "mock_llm", "scripts")
COPIED_FILES = ("conftest.py", "pytest.ini", "envfile.py", "Makefile", "docker-compose.test.yml",
                "pyproject.toml", ".env.example", ".gitignore", "gateway-test-config.example.json")
PYTEST = "pytest -p no:cacheprovider -o addopts=--tb=no"

PAGE = """<!doctype html><meta charset="utf-8"><style>
body{margin:0;width:1280px;height:720px;overflow:hidden;background:#0d1117;color:#e6edf3;
  font:14px/1.42 ui-monospace,SFMono-Regular,Menlo,monospace}
header{padding:14px 28px 10px;border-bottom:1px solid #30363d;font-family:system-ui,sans-serif}
h1{margin:0;font-size:21px}header p{margin:3px 0 0;color:#9da7b3;font-size:14px}
main{padding:10px 28px}div.line{white-space:pre-wrap;word-break:break-all;min-height:1.42em}
.cmd{color:#79c0ff;margin-top:6px}.cmd b{color:#7ee787;font-weight:600}
.PASS{color:#7ee787}.FAIL{color:#ff7b72}.SKIP{color:#e3b341}
</style><header><h1></h1><p></p></header><main></main>
<script>
const sleep = ms => new Promise(r => setTimeout(r, ms));
async function play(title, caption, lines) {
  document.querySelector("h1").textContent = title;
  document.querySelector("p").textContent = caption;
  const main = document.querySelector("main");
  main.replaceChildren();
  for (const [kind, text] of lines) {
    const row = main.appendChild(document.createElement("div"));
    row.className = "line " + kind;
    if (kind === "cmd") {
      row.innerHTML = "<b>demo@platform:/workspace$</b> ";
      row.append(text);
      await sleep(650);
    } else {
      row.textContent = text;
      await sleep(70);
    }
  }
  await sleep(2600);
}
</script>"""


def free_port() -> int:
    for port in range(47000, 59999):
        with socket.socket() as sock:
            if sock.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise RuntimeError("No free port")


def base_env() -> dict:
    """The caller's environment without anything that could point at a real stack."""
    drop = ("CUI_", "GEMINI", "PLATFORM_PATH", "APP_URL", "GATEWAY_URL", "PYTEST_",
            "HEALTH_", "UI_", "FORCE_COLOR", "MAKE", "MFLAGS",
            # pytest stops truncating summary lines when these are set.
            "CI", "BUILD_NUMBER")
    env = {k: v for k, v in os.environ.items() if not k.startswith(drop)}
    env["PATH"] = f"{Path(sys.executable).parent}{os.pathsep}{env['PATH']}"
    env.update(COLUMNS="128", NO_PROXY="127.0.0.1,localhost", PYTHONUNBUFFERED="1",
               # Keeps newer pytest-asyncio from printing a deprecation notice over every run.
               PYTEST_ADDOPTS="-o asyncio_default_fixture_loop_scope=function")
    return env


class Recorder:
    """Runs commands and keeps (kind, text) lines for one scene at a time."""

    def __init__(self, work: Path):
        self.work = work
        self.env = base_env()
        self.scenes = []
        self.processes = []

    def scene(self, slug: str, title: str, caption: str):
        self.scenes.append({"slug": slug, "title": title, "caption": caption, "lines": []})

    def clean(self, text: str) -> str:
        for path in (str(self.work.resolve()), str(self.work), str(REPO)):
            text = text.replace(path, "/workspace")
        text = text.replace(sys.prefix, "/workspace/.venv")
        return text.replace(str(Path.home()), "~")

    def add(self, kind: str, text: str):
        self.scenes[-1]["lines"].append((kind, self.clean(text)))

    def run(self, command: str, cwd: Path | None = None, expect: int = 0):
        """Run one shell command and record it with its output."""
        result = subprocess.run(
            ["bash", "-c", command], cwd=cwd or self.work, env=self.env, timeout=600,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, check=False,
        )
        if result.returncode != expect:
            raise RuntimeError(f"`{command}` exited {result.returncode}, expected {expect}:\n{result.stdout}")
        self.add("cmd", command)
        for line in result.stdout.rstrip().splitlines():
            kind = "out"
            if line.startswith(("FAILED", "ERROR", "App not healthy")) or " failed" in line:
                kind = "FAIL"
            elif line.startswith("SKIPPED"):
                kind = "SKIP"
            elif " passed" in line:
                kind = "PASS"
            self.add(kind, line)

    def start(self, shown: str, argv: list[str], cwd: Path | None = None) -> subprocess.Popen:
        process = subprocess.Popen(
            argv, cwd=cwd or self.work, env=self.env,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
        )
        self.processes.append(process)
        self.add("cmd", shown)
        return process

    def target(self, *defects: str):
        """Start a reference target and point TARGET at it."""
        flags = "".join(f" {d}" for d in defects)
        process = self.start(
            f"python scripts/demo/reference_target.py{flags} &",
            [sys.executable, "scripts/demo/reference_target.py", *defects],
        )
        url = process.stdout.readline().strip()
        if not url.startswith("http://127.0.0.1:"):
            raise RuntimeError("The reference target did not start")
        self.env["TARGET"] = url
        self.add("out", url)

    def stop(self):
        for process in self.processes:
            process.terminate()
            process.wait(timeout=10)
        self.processes.clear()


def mock_environment(work: Path) -> Path:
    """A throwaway environment holding what mock_llm/Dockerfile installs."""
    folder = work / "mock-venv"
    venv.create(folder, with_pip=True)
    subprocess.run(
        [folder / "bin" / "python", "-m", "pip", "install", "--quiet", "fastapi", "uvicorn"],
        check=True, timeout=300,
    )
    return folder / "bin"


def wait_for(url: str):
    for _ in range(100):
        try:
            urllib.request.urlopen(url, timeout=1).close()
            return
        except OSError:
            time.sleep(0.1)
    raise RuntimeError(f"Nothing answered at {url}")


def record(rec: Recorder, report: Path, selftest: bool):
    target = "APP_URL=$TARGET GATEWAY_URL=$TARGET"
    checks = ("scenarios/auth/test_cookie_security.py scenarios/security/test_injection_attacks.py "
              "scenarios/security/test_security_headers.py")

    rec.scene("01-overview", "Overview and guard rails",
              "151 scenarios. Lifecycle commands stop with a reason instead of carrying on.")
    rec.run("pytest scenarios --collect-only -q -p no:cacheprovider -o addopts= "
            "| grep :: | cut -d/ -f2 | sort | uniq -c")
    rec.run("make -s check-config", expect=2)
    rec.run(f"APP_URL=http://127.0.0.1:{free_port()} HEALTH_TIMEOUT_SECONDS=2 "
            "python fixtures/wait_for_health.py", expect=1)

    rec.scene("02-compliant-target", "A target that behaves correctly",
              "Scenarios that fit the built-in reference target, over real HTTP on 127.0.0.1.")
    rec.target()
    rec.run(f"{target} {PYTEST} -q -rs scenarios/auth/test_cookie_security.py "
            "scenarios/auth/test_login_flows.py scenarios/authz/test_privilege_escalation.py "
            "scenarios/authz/test_rbac_enforcement.py scenarios/chat scenarios/health "
            "scenarios/security/test_injection_attacks.py scenarios/security/test_security_headers.py")
    rec.stop()

    rec.scene("03-planted-flaws", "The same checks against planted flaws",
              "Five defects switched on in the reference target. The matching scenarios fail.")
    rec.target("traversal_accepted", "cors_reflect", "no_body_limit",
               "second_cookie_unflagged", "xss_reflect")
    rec.run(f"{target} {PYTEST} -q -rf {checks}", expect=1)
    # The same run again, only to write the HTML report shown at the end.
    subprocess.run(
        ["bash", "-c", f"{target} pytest -p no:cacheprovider -o addopts=--tb=short "
         f"--html='{report}' --self-contained-html {checks}"],
        cwd=rec.work, env=rec.env, capture_output=True, check=False, timeout=600,
    )
    # Skip reasons in the report name files by absolute path.
    report.write_text(rec.clean(report.read_text(encoding="utf-8")), encoding="utf-8")
    rec.stop()

    verdicts = ("scenarios/security/test_jwt_attacks.py scenarios/authz/test_idor.py "
                "scenarios/pii/test_pii_blocking.py")
    chosen = ("'modified_role_claim or access_admin_conversation "
              "or (TestPIIInChat and blocked)'")
    rec.scene("04-stricter-verdicts", "Stricter verdicts",
              "A flaw fails the run. A behavior that was never exercised is skipped, not passed.")
    rec.target("jwt_tokens", "jwt_signature_ignored", "conversation_leak", "no_policy_decision")
    rec.run(f"{target} {PYTEST} -q -rf {verdicts} -k {chosen}", expect=1)
    rec.stop()
    rec.target("gateway_502")
    rec.run(f"{target} {PYTEST} -q -rs scenarios/pii/test_pii_blocking.py -k 'TestPIIInChat and blocked'")
    rec.stop()

    tokens = " ".join((
        "scenarios/security/test_jwt_attacks.py::TestAlgorithmConfusion",
        "scenarios/security/test_crypto_attacks.py::TestKeyConfusion",
        "scenarios/authz/test_privilege_escalation.py::TestPrivilegeEscalation::test_forged_jwt_rejected",
        "scenarios/auth/test_session_management.py::TestSessionHardening::test_expired_token_rejected",
    ))
    secret = "CUI_AUTH_SECRET=reference-target-only"  # the reference target's own signing key
    rec.scene("09-token-checks", "Forged and expired tokens",
              "Forgeries copy the claims of a really issued token. The expired one is correctly signed.")
    rec.env["TOKENS"] = tokens
    rec.add("cmd", f'TOKENS="{tokens}"')
    rec.target("jwt_tokens")
    rec.run(f"{secret} {target} {PYTEST} -q $TOKENS")
    rec.stop()
    rec.target("jwt_tokens", "alg_none_accepted", "weak_key_accepted", "exp_ignored")
    rec.run(f"{secret} {target} {PYTEST} -q -rf $TOKENS", expect=1)
    rec.run(f"{target} {PYTEST} -q -rs scenarios/auth/test_session_management.py -k expired")
    rec.stop()

    rec.scene("10-writes-and-leaks", "Upload rights and quoted secrets",
              "A viewer who can upload fails. So does a chat reply that quotes a setup password.")
    rec.target("viewer_can_upload", "leaks_password")
    rec.run(f"{target} {PYTEST} -q -rf scenarios/authz/test_rbac_enforcement.py "
            "scenarios/security/test_prompt_injection.py", expect=1)
    rec.stop()

    rec.scene("11-safe-lifecycle", "A test stack that stays out of the way",
              "Local-only ports, and source patches that leave your own backup files alone.")
    rec.run("grep -A1 'ports:' docker-compose.test.yml")
    synthetic = rec.work / "my-platform" / "orchestrator"
    synthetic.mkdir(parents=True)
    (synthetic / "pyproject.toml").write_text('dependencies = ["sqlcipher3-binary"]\n')
    (synthetic / "Dockerfile").write_text(
        "RUN apt-get install libsqlcipher-dev\nRUN python -m spacy download en_core_web_lg\n")
    (synthetic / "Dockerfile.bak").write_text("my own backup, not this repo's\n")
    rec.run("ls my-platform/orchestrator; cat my-platform/orchestrator/Dockerfile.bak")
    rec.run("make -s patch-deps unpatch-deps PLATFORM_PATH=my-platform")
    rec.run("ls my-platform/orchestrator; cat my-platform/orchestrator/Dockerfile.bak")

    rec.scene("05-ui-scenarios", "Browser scenarios",
              "Headless Chromium against the reference login page, working and then broken.")
    rec.target()
    rec.run(f"{target} {PYTEST} -q scenarios/ui")
    rec.stop()
    rec.target("ui_login_broken", "ui_silent_error")
    rec.run(f"{target} UI_TIMEOUT_MS=2000 {PYTEST} -q -rf scenarios/ui", expect=1)
    rec.stop()

    rec.scene("06-mock-llm", "Mock LLM, the default backend",
              "Canned replies picked by whole-word keywords. It reads no system prompt or documents.")
    bin_dir = mock_environment(rec.scratch)
    port = free_port()
    mock = f"http://127.0.0.1:{port}"
    rec.start(f"uvicorn server:app --app-dir mock_llm --host 127.0.0.1 --port {port} &",
              [str(bin_dir / "uvicorn"), "server:app", "--app-dir", "mock_llm",
               "--host", "127.0.0.1", "--port", str(port)])
    wait_for(mock)
    ask = (f"ask() {{ curl -s {mock}/v1/chat/completions -H 'Content-Type: application/json' "
           "-d \"{\\\"messages\\\":[{\\\"role\\\":\\\"user\\\",\\\"content\\\":\\\"$1\\\"}]$2}\"; }")
    rec.add("cmd", ask)
    content = " | jq -r '.choices[0].message.content'"
    for call in (
        f'ask "What is CMMC Level 2?"{content}',
        f'ask "Which shipping option is cheapest?"{content}',
        'ask "Hi there" \',"stream":true\'',
    ):
        result = subprocess.run(
            ["bash", "-c", f"{ask}; {call}"],
            env=rec.env, capture_output=True, text=True, check=True, timeout=30,
        )
        rec.add("cmd", call)
        for line in filter(None, result.stdout.splitlines()):
            rec.add("out", line)
    rec.stop()

    if selftest:
        rec.scene("07-selftest", "The framework tests itself",
                  "Planted flaws, lifecycle scripts and config handling. No Docker or platform needed.")
        rec.run("make selftest 2>&1 | grep -E '[0-9]+ (passed|failed)' | tail -1")
        if any(kind == "FAIL" for kind, _ in rec.scenes[-1]["lines"]):
            raise RuntimeError("The self-tests failed")


def capture(rec: Recorder, report: Path) -> tuple[Path, list[float], str]:
    """Play the scenes in headless Chromium: one video, one PNG per scene."""
    shots = OUT / "screenshots"
    shots.mkdir(parents=True, exist_ok=True)
    blocked = privacy_scan.blocklist()
    offsets, transcript = [], []

    def snap(page, name):
        text = page.inner_text("body")
        if hits := privacy_scan.scan_text(text, blocked):
            raise RuntimeError(f"{name}: would leak {', '.join(hits)}")
        transcript.append(text)
        page.screenshot(path=shots / f"{name}.png")

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context = browser.new_context(
            viewport={"width": 1280, "height": 720}, device_scale_factor=2,
            record_video_dir=str(rec.work / "video"),
            record_video_size={"width": 1280, "height": 720},
        )
        page = context.new_page()
        started = time.monotonic()
        page.set_content(PAGE)
        for scene in rec.scenes:
            offsets.append(time.monotonic() - started)
            page.evaluate("([t, c, l]) => play(t, c, l)", [scene["title"], scene["caption"], scene["lines"]])
            height = page.evaluate("document.querySelector('main').getBoundingClientRect().bottom")
            if height > 720:
                raise RuntimeError(f"Scene {scene['slug']} is {height:.0f}px tall and would be cut off")
            snap(page, scene["slug"])
        offsets.append(time.monotonic() - started)
        page.goto(report.as_uri())
        page.wait_for_selector("#results-table tbody tr")
        time.sleep(3)
        snap(page, "08-html-report")
        video = Path(page.video.path())
        context.close()
        browser.close()
    return video, offsets, "\n".join(transcript)


def ffmpeg(*args: str):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args], check=True, timeout=600)


def gif(source: Path, destination: Path, start: float, end: float | None = None):
    cut = ["-ss", f"{start:.2f}", *(["-to", f"{end:.2f}"] if end else [])]
    ffmpeg(
        *cut, "-i", str(source), "-vf",
        "fps=8,scale=960:-2:flags=lanczos,split[s0][s1];[s0]palettegen=stats_mode=diff[p];"
        "[s1][p]paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle",
        "-map_metadata", "-1", "-loop", "0", str(destination),
    )


def encode(rec: Recorder, video: Path, offsets: list[float]):
    for folder in ("gifs", "videos"):
        (OUT / folder).mkdir(parents=True, exist_ok=True)
    mp4 = OUT / "videos" / "walkthrough.mp4"
    ffmpeg("-i", str(video), "-c:v", "libx264", "-crf", "24", "-preset", "slow",
           "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-an", "-map_metadata", "-1", str(mp4))
    at = {scene["slug"]: (offsets[i], offsets[i + 1]) for i, scene in enumerate(rec.scenes)}
    gif(mp4, OUT / "gifs" / "01-hero-walkthrough.gif", 0.3)
    # From the first planted flaws to the last: verdicts, tokens, uploads and quoted secrets.
    gif(mp4, OUT / "gifs" / "02-planted-flaws.gif",
        at["03-planted-flaws"][0], at["10-writes-and-leaks"][1])
    gif(mp4, OUT / "gifs" / "03-mock-llm.gif", *at["06-mock-llm"])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0].strip())
    parser.add_argument("--skip-selftest", action="store_true", help="leave out the slow last scene")
    options = parser.parse_args()
    for tool in ("ffmpeg", "curl", "jq", "make"):
        if not shutil.which(tool):
            print(f"ERROR: {tool} is required and was not found on PATH.", file=sys.stderr)
            return 1

    scratch = Path(tempfile.mkdtemp(prefix="blind-demo-"))
    work = scratch / "suite"  # only the framework: `make selftest` copies what is here
    ignore = shutil.ignore_patterns("__pycache__", ".env*")
    for folder in COPIED:
        shutil.copytree(REPO / folder, work / folder, ignore=ignore)
    for name in COPIED_FILES:
        shutil.copy(REPO / name, work / name)

    rec = Recorder(work)
    rec.scratch = scratch
    report = work / "planted-flaws-report.html"
    try:
        record(rec, report, selftest=not options.skip_selftest)
    finally:
        rec.stop()
    video, offsets, transcript = capture(rec, report)
    encode(rec, video, offsets)
    if hits := privacy_scan.scan_text(transcript, privacy_scan.blocklist()):
        print(f"ERROR: transcript contains {', '.join(hits)}", file=sys.stderr)
        return 1
    for path in sorted(OUT.rglob("*")):
        if path.is_file():
            print(f"{path.stat().st_size / 1024:8.0f} KB  {path.relative_to(REPO)}")
    print(f"Temporary files are in {work}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
