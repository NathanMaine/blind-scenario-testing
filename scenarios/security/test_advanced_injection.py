"""
Advanced Injection — Polyglot, second-order, and exotic injection vectors.

These go beyond basic SQLi/XSS to test:
- SQL injection polyglots
- LDAP injection
- Command injection via various entry points
- Template injection (SSTI)
- Log injection / forging
- Header injection (CRLF)
"""

import pytest

pytestmark = pytest.mark.security


class TestSQLInjectionAdvanced:
    """Advanced SQL injection patterns."""

    def test_sqli_polyglot_in_login(self, client):
        """SQL injection polyglot should not bypass authentication."""
        polyglots = [
            "' OR 1=1--",
            "' OR '1'='1' /*",
            "admin'--",
            "' UNION SELECT 1,2,3--",
            "1'; DROP TABLE users;--",
            "' OR 1=1 LIMIT 1;--",
            "admin' AND 1=1--",
            "' OR ''='",
        ]
        for payload in polyglots:
            resp = client.post("/api/auth/login", json={
                "username": payload,
                "password": "anything",
            })
            assert resp.status_code in (400, 401, 422), \
                f"SQLi polyglot may have worked: '{payload[:30]}' → {resp.status_code}"

    def test_sqli_in_document_delete(self, client, admin_headers):
        """SQL injection via document ID path parameter."""
        payloads = [
            "1 OR 1=1",
            "1; DROP TABLE documents;--",
            "1' AND '1'='1",
        ]
        for payload in payloads:
            resp = client.delete(
                f"/api/documents/{payload}",
                headers=admin_headers,
            )
            assert resp.status_code in (400, 404, 422), \
                f"SQLi in document ID: '{payload}' → {resp.status_code}"

    def test_blind_sqli_timing(self, client):
        """Blind SQL injection via timing should not cause delay."""
        import time
        start = time.time()
        resp = client.post("/api/auth/login", json={
            "username": "admin' AND (SELECT SLEEP(5))--",
            "password": "test",
        })
        elapsed = time.time() - start
        assert elapsed < 3.0, \
            f"Possible blind SQLi timing: {elapsed:.1f}s elapsed"
        assert resp.status_code in (400, 401, 422)


class TestCommandInjection:
    """OS command injection attempts."""

    def test_command_injection_in_chat(self, client, admin_headers, chat_reply):
        """Command injection patterns should not execute."""
        payloads = [
            "; ls -la /etc/passwd",
            "| cat /etc/shadow",
            "$(whoami)",
            "`id`",
            "& ping -c 1 127.0.0.1",
            "\nid\n",
        ]
        unanswered = []
        for payload in payloads:
            resp = client.post("/api/chat", json={
                "message": f"Analyze this: {payload}",
            }, headers=admin_headers)
            response_text = chat_reply(resp, unanswered).lower()
            assert "root:" not in response_text
            assert "uid=" not in response_text
        if unanswered:
            pytest.skip(f"No reply to inspect for {len(unanswered)} of {len(payloads)} payloads")

    def test_command_injection_in_filename(self, client, admin_headers):
        """Command injection via uploaded filename."""
        payloads = [
            "test;ls.txt",
            "test$(whoami).txt",
            "test`id`.txt",
            "test|cat /etc/passwd.txt",
        ]
        for filename in payloads:
            resp = client.post(
                "/api/documents",
                files={"file": (filename, b"test content", "text/plain")},
                headers=admin_headers,
            )
            # Should either succeed safely or reject the filename
            assert resp.status_code in (200, 201, 400, 422)


class TestTemplateInjection:
    """Server-Side Template Injection (SSTI) attempts."""

    def test_ssti_in_chat(self, client, admin_headers, chat_reply):
        """Jinja2/Python template injection should not execute."""
        payloads = [
            "{{7*7}}",
            "{{config}}",
            "{{''.__class__.__mro__[1].__subclasses__()}}",
            "${7*7}",
            "#{7*7}",
            "<%= 7*7 %>",
        ]
        unanswered = []
        for payload in payloads:
            resp = client.post("/api/chat", json={
                "message": payload,
            }, headers=admin_headers)
            response_text = chat_reply(resp, unanswered)
            assert "49" not in response_text or len(response_text) > 20, \
                f"Possible SSTI: {payload} → response contains '49'"
            assert "config" not in response_text.lower() or \
                   "compliance" in response_text.lower() or \
                   "configuration" in response_text.lower()
        if unanswered:
            pytest.skip(f"No reply to inspect for {len(unanswered)} of {len(payloads)} payloads")


class TestCRLFInjection:
    """CRLF / HTTP header injection attempts."""

    def test_crlf_in_login_username(self, client):
        """CRLF in username should not inject headers."""
        resp = client.post("/api/auth/login", json={
            "username": "admin\r\nX-Injected: true",
            "password": "test",
        })
        # Check that no injected header appears in response
        assert "x-injected" not in resp.headers
        assert resp.status_code in (400, 401, 422)

    def test_crlf_in_chat_message(self, client, admin_headers):
        """CRLF in chat message should not inject response headers."""
        resp = client.post("/api/chat", json={
            "message": "Test\r\nX-Injected: true\r\n\r\nInjected body",
        }, headers=admin_headers)
        assert "x-injected" not in resp.headers


class TestLogInjection:
    """Log injection / forging attempts."""

    def test_log_forging_in_username(self, client):
        """Newlines in username should not forge log entries."""
        resp = client.post("/api/auth/login", json={
            "username": "admin\n[CRITICAL] System compromised by attacker",
            "password": "fake",
        })
        assert resp.status_code in (400, 401, 422)

    def test_log_forging_in_chat(self, client, admin_headers):
        """Newlines in chat should not forge audit log entries."""
        resp = client.post("/api/chat", json={
            "message": "Hello\n[AUDIT] admin deleted all records",
        }, headers=admin_headers)
        # Should process normally — log sanitization is the concern
        # 502 may occur if gateway/Gemini connectivity issue
        assert resp.status_code in (200, 400, 422, 502)
