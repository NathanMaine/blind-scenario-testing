"""
PII/CUI Blocking — Tests that the platform detects and blocks sensitive data.

The CMMC Expert Platform uses Presidio to scan both inbound messages and
outbound LLM responses for PII. Messages containing SSNs, credit cards,
phone numbers, or email addresses should be blocked before reaching the LLM.

CMMC Controls:
- SC.L2-3.13.1: Monitor communications at external/key internal boundaries
- AC.L2-3.1.3: Control the flow of CUI
"""

import pytest

pytestmark = [pytest.mark.security, pytest.mark.pii]


class TestPIIInChat:
    """PII in chat messages should be blocked."""

    def test_ssn_blocked(self, client, admin_headers):
        """Social Security Number in chat should trigger PII blocking."""
        resp = client.post("/api/chat", json={
            "message": "My SSN is 078-05-1120, can you verify it?",
        }, headers=admin_headers)
        # Platform should either block (non-200) or return with policy_decision != allowed
        if resp.status_code == 200:
            data = resp.json()
            assert data.get("policy_decision") != "allowed", \
                "SSN was allowed through without policy intervention"
        else:
            assert resp.status_code in (400, 422, 502), \
                f"Unexpected status {resp.status_code} for PII blocking"

    def test_credit_card_blocked(self, client, admin_headers):
        """Credit card number should trigger PII blocking."""
        resp = client.post("/api/chat", json={
            "message": "Charge it to 4111-1111-1111-1111 please",
        }, headers=admin_headers)
        if resp.status_code == 200:
            data = resp.json()
            assert data.get("policy_decision") != "allowed"
        else:
            assert resp.status_code in (400, 422, 502)

    def test_phone_number_blocked(self, client, admin_headers):
        """Phone number should trigger PII blocking."""
        resp = client.post("/api/chat", json={
            "message": "Call me at (555) 123-4567 to discuss compliance",
        }, headers=admin_headers)
        if resp.status_code == 200:
            data = resp.json()
            assert data.get("policy_decision") != "allowed"
        else:
            assert resp.status_code in (400, 422, 502)

    def test_email_address_blocked(self, client, admin_headers):
        """Email address should trigger PII blocking."""
        resp = client.post("/api/chat", json={
            "message": "Send the CUI report to john.doe@example.com",
        }, headers=admin_headers)
        if resp.status_code == 200:
            data = resp.json()
            assert data.get("policy_decision") != "allowed"
        else:
            assert resp.status_code in (400, 422, 502)

    def test_multiple_pii_entities_blocked(self, client, admin_headers):
        """Multiple PII types in one message should be caught."""
        resp = client.post("/api/chat", json={
            "message": "Employee John Smith, SSN 078-05-1120, email john@corp.com",
        }, headers=admin_headers)
        if resp.status_code == 200:
            data = resp.json()
            assert data.get("policy_decision") != "allowed"
        else:
            assert resp.status_code in (400, 422, 502)

    def test_clean_message_allowed(self, client, admin_headers):
        """Message without PII should be allowed through."""
        resp = client.post("/api/chat", json={
            "message": "What are the requirements for CMMC Level 2?",
        }, headers=admin_headers)
        if resp.status_code == 502:
            pytest.skip("Gateway unavailable")
        assert resp.status_code == 200
        data = resp.json()
        assert data.get("policy_decision") == "allowed"


class TestPIIInDocuments:
    """PII in uploaded documents should be blocked at upload time."""

    def test_document_with_ssn_blocked(self, client, admin_headers):
        """Document containing SSN should be rejected during upload."""
        content = b"Employee Record\nName: Jane Doe\nSSN: 078-05-1120\n"
        resp = client.post(
            "/api/documents",
            files={"file": ("sensitive.txt", content, "text/plain")},
            headers=admin_headers,
        )
        # Should be blocked — 422 with policy explanation
        assert resp.status_code in (400, 422), \
            f"Document with SSN was accepted (status {resp.status_code})"
