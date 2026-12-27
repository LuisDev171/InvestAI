"""Refresh-token-bound signed double-submit CSRF tokens."""
import hashlib
import hmac
import secrets

from app.core.config import get_settings


def _csrf_key() -> bytes:
    secret = get_settings().auth_secret_key.encode("utf-8")
    return hmac.new(secret, b"investai:csrf:v1:derived-key", hashlib.sha256).digest()


def _refresh_binding(refresh_token: str) -> str:
    return hashlib.sha256(refresh_token.encode("utf-8")).hexdigest()


def issue_csrf_token(session_id: str, refresh_token: str) -> str:
    nonce = secrets.token_urlsafe(32)
    binding = _refresh_binding(refresh_token)
    message = f"investai:csrf:v1:{session_id}:{binding}:{nonce}".encode("utf-8")
    signature = hmac.new(_csrf_key(), message, hashlib.sha256).hexdigest()
    return f"{nonce}.{signature}"


def verify_csrf_token(token: str, session_id: str, refresh_token: str) -> bool:
    try:
        nonce, supplied = token.split(".", 1)
    except (AttributeError, ValueError):
        return False
    if not nonce or len(nonce) > 128 or len(supplied) != 64:
        return False
    binding = _refresh_binding(refresh_token)
    message = f"investai:csrf:v1:{session_id}:{binding}:{nonce}".encode("utf-8")
    expected = hmac.new(_csrf_key(), message, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, supplied)
