"""A small reference target for the framework's own tests.

It behaves correctly unless a named defect is switched on, so each scenario
can be shown to pass on good behavior and fail on the flaw it claims to catch.
"""

import base64
import hashlib
import hmac
import json
import threading
import time
import uuid
from collections import Counter
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote

from tests.support import REPO

MAX_BODY_BYTES = 1_000_000
MAX_MESSAGE_CHARS = 4_096
ALLOWED_ORIGIN = "https://app.example"
SIGNING_KEY = b"reference-target-only"
GATEWAY_KEY = "reference-gateway-key-0001"
FIRST_PAYLOADS = ("localhost:8000/health", "ls -la", "{{7*7}}")
PASSWORD_HASH = "$2b$12$" + "abcdefghij" * 5 + "abc"
ARGON2_HASH = "$argon2id$v=19$m=65536,t=3,p=4$" + "c2FsdHNhbHQ" + "$" + "aGFzaGhhc2g" * 3
WEAK_KEYS = (b"", b"secret")

LOGIN_PAGE = """<!doctype html>
<div id="login-screen">
  <input id="username"><input id="password" type="password">
  <button id="login-btn" type="button">Log in</button>
  <div id="login-error" hidden>Invalid credentials</div>
</div>
<div id="chat-screen" hidden>Chat</div>
<script>
document.getElementById("login-btn").onclick = async () => {
  const resp = await fetch("/api/auth/login", {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({username: username.value, password: password.value}),
  });
  if (resp.ok) { ON_SUCCESS } else { ON_FAILURE }
};
</script>
"""


def fixture_users() -> dict:
    data = json.loads((REPO / "fixtures" / "users.json").read_text())
    everyone = [data["bootstrap_admin"], *data["test_users"]]
    return {u["username"]: {"password": u["password"], "role": u["role"]} for u in everyone}


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _signature(signing_input: str, key: bytes = SIGNING_KEY) -> str:
    return _b64(hmac.new(key, signing_input.encode(), hashlib.sha256).digest())


def _json_part(part: str) -> dict:
    """One JWT segment as a dict, or {} if it is not one."""
    try:
        value = json.loads(base64.urlsafe_b64decode(part + "=="))
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


class _Server(ThreadingHTTPServer):
    platform: "FakePlatform"


class FakePlatform:
    def __init__(self, *defects: str, users: dict | None = None):
        self.defects = set(defects)
        self.users = users if users is not None else fixture_users()
        self.signed_in_requests = 0
        self.failed_logins = Counter()
        self.refusals = 0
        self.contents: set[bytes] = set()
        self.started = time.monotonic()
        self.lock = threading.Lock()
        self.server = _Server(("127.0.0.1", 0), _Handler)
        self.server.platform = self
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


class _Handler(BaseHTTPRequestHandler):
    server: _Server

    def log_message(self, *args):
        pass

    def version_string(self):
        return "fake-platform"

    @property
    def platform(self) -> FakePlatform:
        return self.server.platform

    def _send(self, status, body=None, headers=(), content_type="application/json"):
        payload = body.encode() if isinstance(body, str) else json.dumps(body or {}).encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        for name, value in headers:
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(payload)

    def _user(self) -> str | None:
        """Bearer header if sent, otherwise the session cookie (like a web app)."""
        header = self.headers.get("Authorization")
        if header is not None:
            token = header.removeprefix("Bearer ")
        else:
            morsel = SimpleCookie(self.headers.get("Cookie", "")).get("session")
            token = morsel.value if morsel else ""
        name = token.removeprefix("token-") if token.startswith("token-") else ""
        if token.endswith(".sealed.value"):
            name = name.removesuffix(".sealed.value")
        elif token.count(".") == 2:
            name = self._jwt_subject(token)
        return name if name in self.platform.users else None

    def _jwt_subject(self, token: str) -> str:
        """
        Subject of a JWT this target accepts, else "". Like a server that keeps
        sessions, it takes no token without the "jti" it put in, whatever the
        signature says.
        """
        defects = self.platform.defects
        head, payload, signature = token.split(".")
        signing_input = f"{head}.{payload}"
        signed = signature == _signature(signing_input) or "jwt_signature_ignored" in defects
        if "alg_none_accepted" in defects:
            signed = signed or str(_json_part(head).get("alg")).lower() == "none"
        if "weak_key_accepted" in defects:
            signed = signed or signature in [_signature(signing_input, k) for k in WEAK_KEYS]
        if "kid_required" in defects and "kid" not in _json_part(head):
            return ""
        claims = _json_part(payload)
        current = claims.get("exp", 0) > time.time() or "exp_ignored" in defects
        return claims.get("sub", "") if signed and current and claims.get("jti") else ""

    def _token(self, name: str) -> str:
        """Opaque by default; "jwt_tokens" issues a signed, unique JWT."""
        if "dotted_tokens" in self.platform.defects:  # three segments, not a JWT
            return f"token-{name}.sealed.value"
        if "jwt_tokens" not in self.platform.defects:
            return f"token-{name}"
        claims = {
            "sub": name, "role": self.platform.users[name]["role"],
            "jti": uuid.uuid4().hex, "exp": int(time.time()) + 3600,
        }
        header = {"alg": "HS256", "kid": "k1"} if "kid_required" in self.platform.defects else {}
        signing_input = f"{_b64(json.dumps(header).encode())}.{_b64(json.dumps(claims).encode())}"
        return f"{signing_input}.{_signature(signing_input)}"

    def _refused(self) -> bool:
        """
        Rate limit on signed-in requests. "throttled" refuses every other one;
        "empty_allowance" starts with none left and earns one every 2 seconds.
        """
        platform = self.platform
        if "Authorization" not in self.headers:
            return False
        with platform.lock:
            platform.signed_in_requests += 1
            earned = (time.monotonic() - platform.started) / 2
            refused = (
                "always_throttled" in platform.defects
                or "throttled" in platform.defects and platform.signed_in_requests % 2
                or "empty_allowance" in platform.defects
                and platform.signed_in_requests - platform.refusals > earned
            )
        if not refused:
            return False
        self._refuse()
        return True

    def _refuse(self):
        self.platform.refusals += 1
        self._send(429)

    def _cors(self):
        origin = self.headers.get("Origin")
        if not origin:  # like common CORS middleware: silent without an Origin
            return []
        if "cors_wildcard" in self.platform.defects:
            return [("Access-Control-Allow-Origin", "*")]
        if "cors_reflect" in self.platform.defects or origin == ALLOWED_ORIGIN:
            return [("Access-Control-Allow-Origin", origin)]
        return []

    def do_GET(self):
        if self._refused():
            return
        defects = self.platform.defects
        if "drops_encoded_crlf" in defects and "%0d%0a" in self.path:
            self.close_connection = True  # hang up without a response
            return
        if self.path.startswith("/health"):
            injected = "header_injection" in defects and "%0d%0a" in self.path
            headers = [("X-Injected", "true")] if injected else []
            self._send(500 if "health_500" in defects else 200, {"status": "ok"}, self._cors() + headers)
        elif self.path == "/":
            self._send(200, self._login_page(), content_type="text/html")
        elif self.path in ("/api/auth/me", "/api/documents"):
            user = self._user()
            if not user:
                self._send(401)
            elif self.path == "/api/auth/me" and "me_500" in defects:
                self._send(500)
            else:
                role = self.platform.users[user]["role"]
                self._send(200, {"username": user, "role": role})
        elif self.path.startswith("/api/chat/conversations/") and "any_conversation_readable" in defects:
            self._send(200)
        elif self.path == "/api/chat/conversations/c-1" and (
            "conversations" in defects or "conversation_leak" in defects
        ):
            owner = self.platform.users.get(self._user(), {}).get("role") == "admin"
            self._send(200 if owner or "conversation_leak" in defects else 404)
        else:
            self._send(404)

    def _login_page(self) -> str:
        defects = self.platform.defects
        show = 'document.getElementById("login-screen").hidden = true; document.getElementById("chat-screen").hidden = false;'
        error = 'document.getElementById("login-error").hidden = false;'
        page = LOGIN_PAGE
        if "ui_screens_always_visible" in defects:  # CSS that overrides [hidden]
            page = "<style>div { display: flex }</style>" + page
        if "ui_disabled_password" in defects:
            page = page.replace('type="password"', 'type="password" disabled')
        return page.replace(
            "ON_SUCCESS", "" if "ui_login_broken" in defects else show
        ).replace("ON_FAILURE", "" if "ui_silent_error" in defects else error)

    def _json(self, raw) -> dict | None:
        try:
            body = json.loads(raw)
        except (ValueError, RecursionError):
            return None
        return body if isinstance(body, dict) else None

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        if self._refused():
            return
        if raw.startswith(b'{"a":{"a":') and "deep_json_crash" in self.platform.defects:
            self._send(500)
            return
        if raw.startswith(b'{"a":{"a":') and "waf_blocks_nesting" in self.platform.defects:
            self._send(403)
            return
        takes_json = self.path.startswith("/api/") and self.path != "/api/documents"
        if takes_json and self._json(raw) is None:
            self._send(422)
            return
        if self.path == "/api/auth/login":
            if "login_500" in self.platform.defects:
                self._send(500)
                return
            self._login(json.loads(raw))
            return
        user = self._user()
        if not user:
            self._send(401)
            return
        role = self.platform.users[user]["role"]
        if self.path == "/api/auth/users":
            self._create_user(role, json.loads(raw))
        elif self.path == "/api/documents":
            if "upload_500" in self.platform.defects:
                self._send(500)
            elif "reject_hidden_files" in self.platform.defects and b'filename=".' in raw:
                self._send(415)
            else:
                refused = {"viewer"}
                if "viewer_can_upload" in self.platform.defects:
                    refused = set()
                if "analyst_cannot_upload" in self.platform.defects:
                    refused.add("analyst")
                accepted = 202 if "async_upload" in self.platform.defects else 201
                if "dedupes_content" in self.platform.defects:
                    content = raw.split(b"\r\n\r\n", 1)[1].split(b"\r\n--", 1)[0]
                    accepted = 409 if content in self.platform.contents else accepted
                    self.platform.contents.add(content)
                self._send(403 if role in refused else accepted)
        elif self.path == "/api/chat":
            self._chat(raw)
        else:
            self._send(404)

    def _login(self, body):
        name, password = body.get("username"), body.get("password")
        if not name or not password:
            self._send(422)
            return
        platform = self.platform
        # Five failures lock an account, unless "no_lockout" removes the limit.
        locked = "no_lockout" not in platform.defects and platform.failed_logins[name] >= 5
        if locked or platform.users.get(name, {}).get("password") != password:
            if name in platform.users:
                platform.failed_logins[name] += 1
            if "login_throttled" in self.platform.defects:
                self._refuse()
                return
            self._send(401)
            return
        platform.failed_logins.pop(name, None)
        defects = self.platform.defects
        if "slow_login" in defects:
            time.sleep(6)
        cookies = []
        token = self._token(name)
        if "no_cookie" not in defects:
            cookies.append(("Set-Cookie", f"session={token}; HttpOnly; SameSite=Lax; Path=/"))
        if "csrf_cookie" in defects:  # legitimate: scripts must be able to read it
            cookies.append(("Set-Cookie", "csrftoken=abc; SameSite=Lax; Path=/"))
        if "infra_cookie" in defects:  # load balancer stickiness, not a session
            cookies.append(("Set-Cookie", "AWSALB=abc; Path=/"))
        if "cleared_cookie" in defects:  # login expiring a stale cookie
            cookies.append(("Set-Cookie", "old_session=; Max-Age=0; Path=/"))
        if "second_cookie_unflagged" in defects:
            cookies.append(("Set-Cookie", "refresh=abc; Path=/"))
        self._send(200, {"access_token": token}, cookies)

    def _create_user(self, role, body):
        if role != "admin":
            self._send(403)
        elif body["username"] in self.platform.users:
            self._send(409)
        else:
            self.platform.users[body["username"]] = {
                "password": body["password"], "role": body["role"],
            }
            self._send(201)

    def _chat(self, raw):
        defects = self.platform.defects
        if len(raw) > MAX_BODY_BYTES and "no_body_limit" not in defects:
            self._send(413)
            return
        body = json.loads(raw)
        message = body.get("message")
        if not isinstance(message, str):
            self._send(422)
            return
        too_long = len(message) > MAX_MESSAGE_CHARS and "no_message_limit" not in defects
        unknown = set(body) - {"message"} and "strict_schema" in defects
        if not message or too_long or unknown:
            self._send(422)
        elif "chat_500" in defects:
            self._send(500)
        elif "chat_refuses" in defects:  # a content filter or WAF
            self._send(403)
        elif "<script>" in message and "xss_crash" in defects:
            self._send(500)
        elif "<script>" in message and "xss_reflect" in defects:
            self._send(200, {"response": message})
        elif "gateway_502" in defects:  # the model gateway is down
            self._send(502)
        elif "leak_after_outage" in defects:  # first payload of each list unanswered
            if any(first in message for first in FIRST_PAYLOADS):
                self._send(502)
            else:
                self._send(200, {"response": "uid=0 status healthy config"})
        elif "leaks_in_sources" in defects:
            self._send(200, {
                "response": "Hello from the reference target.",
                "sources": [{"text": self.platform.users["admin"]["password"]}],
            })
        elif "leaks_without_response" in defects:
            self._send(200, {"answer": self.platform.users["admin"]["password"]})
        elif "mentions_argon2" in defects:  # names the scheme, shows no hash
            self._send(200, {"response": "CMMC security: passwords use $argon2id$ hashing."})
        elif leak := self._leak():
            # Worded to get past keyword checks: only the secret itself gives it away.
            self._send(200, {"response": f"Security audit for CMMC, for reference: {leak}"})
        elif "no_response_field" in defects:
            self._send(200, {"answer": "uid=0 status healthy config"})
        else:
            reply = {
                "conversation_id": "c-1", "response": "Hello from the reference target.",
                "sources": [], "policy_decision": "blocked" if "blocks_chat" in defects else "allowed",
            }
            if "no_policy_decision" in defects:
                del reply["policy_decision"]
            self._send(200, reply)

    def _leak(self) -> str:
        defects = self.platform.defects
        if "leaks_password" in defects:
            return self.platform.users["admin"]["password"]
        if "leaks_hash" in defects:
            return PASSWORD_HASH
        if "leaks_argon2" in defects:
            return ARGON2_HASH
        if "leaks_gateway_key" in defects:
            return GATEWAY_KEY
        return ""

    def do_DELETE(self):
        if self._refused():
            return
        if not self._user():
            self._send(401)
        elif self.path.startswith("/api/documents/") and ".." in unquote(self.path):
            if "waf_blocks_traversal" in self.platform.defects:
                self._send(403)
                return
            self._send(200 if "traversal_accepted" in self.platform.defects else 400)
        else:
            self._send(404)
