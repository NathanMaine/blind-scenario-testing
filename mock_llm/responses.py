"""
Keyword-matched responses for the mock LLM server.

Adapted for CMMC Expert Platform v3 — includes compliance, security, and
CUI-specific response patterns. The gateway routes here by default.

Each entry is a tuple of (list_of_keywords, response_string).
First matching entry wins. Keywords match case-insensitively as whole words;
those over three letters also match common endings ("files", "uploaded").
"""

import re

KEYWORD_RESPONSES = [
    # CMMC / NIST compliance
    (
        ["cmmc", "level 2", "level 1", "maturity"],
        "CMMC Level 2 requires implementation of 110 security practices derived from "
        "NIST SP 800-171. Organizations handling CUI must demonstrate compliance across "
        "14 domains including Access Control, Audit and Accountability, and System and "
        "Communications Protection.",
    ),
    (
        ["nist", "800-171", "sp 800", "nist 800"],
        "NIST SP 800-171 defines 110 security requirements for protecting CUI in "
        "nonfederal systems. Key families include Access Control (AC), Audit and "
        "Accountability (AU), Identification and Authentication (IA), and System and "
        "Communications Protection (SC).",
    ),
    # CUI handling
    (
        ["cui", "controlled unclassified", "marking", "handling"],
        "Controlled Unclassified Information (CUI) must be marked, handled, and "
        "stored according to 32 CFR Part 2002. All CUI must be encrypted at rest "
        "and in transit, with access limited to authorized personnel only.",
    ),
    # Access Control
    (
        ["access control", "rbac", "role-based", "least privilege", "ac.l2"],
        "Access Control requirements under CMMC include limiting access to authorized "
        "users (AC.L2-3.1.1), controlling information flow (AC.L2-3.1.3), and "
        "implementing session lock after inactivity (AC.L2-3.1.10).",
    ),
    # Audit
    (
        ["audit", "logging", "trail", "au.l2"],
        "Audit requirements mandate creating and retaining system audit logs "
        "(AU.L2-3.3.1), ensuring individual accountability (AU.L2-3.3.2), and "
        "protecting audit information from unauthorized access.",
    ),
    # Authentication / MFA
    (
        ["authentication", "mfa", "multi-factor", "password", "ia.l2"],
        "CMMC requires multi-factor authentication for network access (IA.L2-3.5.3), "
        "minimum 14-character passwords (IA.L2-3.5.7), and prohibition of password "
        "reuse for the last 12 passwords (IA.L2-3.5.8).",
    ),
    # Security
    (
        ["security", "vulnerability", "threat", "risk", "sc.l2"],
        "System and Communications Protection controls require monitoring communications "
        "(SC.L2-3.13.1), implementing architectural security (SC.L2-3.13.2), and "
        "protecting CUI at rest with encryption (SC.L2-3.13.16).",
    ),
    # Policy / compliance general
    (
        ["policy", "compliance", "regulation", "standard", "framework"],
        "Based on the applicable compliance framework, the recommended approach "
        "involves implementing controls that address the identified requirements "
        "with documented evidence of compliance.",
    ),
    # Documents
    (
        ["document", "file", "upload", "retrieve", "rag"],
        "I found relevant information in the uploaded documents. The key points "
        "are summarized below based on the available context from the indexed "
        "document collection.",
    ),
    # General greeting
    (
        ["hello", "hi", "hey", "greet"],
        "Hello! I'm the CMMC Expert AI assistant. I can help with CMMC Level 2 "
        "compliance, NIST SP 800-171 requirements, CUI handling, and security "
        "assessment guidance. How can I help you today?",
    ),
    # Help
    (
        ["help", "what can you do", "capabilities"],
        "I can assist with CMMC compliance questions, NIST 800-171 requirements, "
        "gap assessments, CUI handling procedures, and security control implementation "
        "guidance based on available knowledge and uploaded documents.",
    ),
]

FALLBACK = (
    "Based on the available information, I can provide guidance on this topic. "
    "For CMMC compliance questions, I recommend reviewing the relevant NIST SP "
    "800-171 control families and ensuring all 110 security requirements are "
    "addressed in your System Security Plan (SSP)."
)


def _mentions(keyword: str, text: str) -> bool:
    ending = "(?:s|es|d|ed|ings?)?" if len(keyword) > 3 else ""
    return re.search(rf"\b{re.escape(keyword)}{ending}\b", text) is not None


def match_response(text: str) -> str:
    """Match user input against keyword rules, return first match or fallback."""
    lower = text.lower()
    for keywords, response in KEYWORD_RESPONSES:
        if any(_mentions(kw, lower) for kw in keywords):
            return response
    return FALLBACK
