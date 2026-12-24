"""
JWT helpers for scenarios that forge tokens. Nothing here checks a signature:
judging a token is the target's job.
"""

import base64
import hashlib
import hmac
import json


def b64url(data: bytes) -> str:
    """Base64url encode without padding."""
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def forge(header: dict, claims: dict, key: bytes | None = None, signature: str = "") -> str:
    """A token with these parts. With a `key` it is signed with HMAC-SHA256."""
    signing_input = f"{b64url(json.dumps(header).encode())}.{b64url(json.dumps(claims).encode())}"
    if key is not None:
        signature = b64url(hmac.new(key, signing_input.encode(), hashlib.sha256).digest())
    return f"{signing_input}.{signature}"


def decode(token: str) -> tuple[dict, dict] | None:
    """Header and claims of a JWT, or None if the token is not one."""
    parts = token.split(".")
    if len(parts) != 3:
        return None
    try:
        header, claims = (json.loads(base64.urlsafe_b64decode(part + "==")) for part in parts[:2])
    except ValueError:
        return None
    return (header, claims) if isinstance(header, dict) and isinstance(claims, dict) else None
