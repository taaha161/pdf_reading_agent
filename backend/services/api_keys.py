"""API keys for agent / programmatic access.

Format: bsk_live_<32 url-safe chars>. Only the SHA-256 hash is stored; the
plaintext is returned once at creation. prefix (first 13 chars) is kept so users
can tell keys apart in the UI.
"""
import hashlib
import secrets

KEY_PREFIX = "bsk_live_"
DISPLAY_PREFIX_LEN = len(KEY_PREFIX) + 4
MAX_ACTIVE_KEYS = 5


def generate_key() -> str:
    return KEY_PREFIX + secrets.token_urlsafe(24)


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def display_prefix(key: str) -> str:
    return key[:DISPLAY_PREFIX_LEN]


def is_api_key(token: str | None) -> bool:
    return bool(token) and token.startswith(KEY_PREFIX)
