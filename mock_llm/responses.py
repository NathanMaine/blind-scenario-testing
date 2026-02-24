"""
Keyword-matched responses for the mock LLM server.

Customize this file for your domain. Each entry is a tuple of:
  (list_of_keywords, response_string)

The first matching entry wins. Keywords are matched case-insensitively
against the user's message content.

IMPORTANT: Keep responses free of real PII, secrets, or sensitive data.
These are test fixtures — treat them accordingly.
"""

KEYWORD_RESPONSES = [
    # Example: general greeting
    (
        ["hello", "hi", "hey", "greet"],
        "Hello! I'm an AI assistant. How can I help you today?",
    ),
    # Example: help / capabilities
    (
        ["help", "what can you do", "capabilities"],
        "I can assist with questions about our platform, analyze documents, "
        "and provide guidance based on available knowledge.",
    ),
    # Example: document / retrieval
    (
        ["document", "file", "upload", "retrieve"],
        "I found relevant information in the uploaded documents. "
        "The key points are summarized below based on the available context.",
    ),
    # Example: policy / compliance
    (
        ["policy", "compliance", "regulation", "standard"],
        "Based on the applicable standards, the recommended approach involves "
        "implementing controls that address the identified requirements.",
    ),
    # Example: security
    (
        ["security", "vulnerability", "threat", "risk"],
        "Security best practices recommend implementing defense in depth, "
        "regular auditing, and principle of least privilege.",
    ),
]

FALLBACK = (
    "I understand your question. Based on the available information, "
    "I can provide general guidance on this topic. "
    "Please let me know if you need more specific details."
)
