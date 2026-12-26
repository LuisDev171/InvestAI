"""Short-lived JWT access tokens and opaque rotating refresh tokens."""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
import jwt
from app.core.config import get_settings

ALGORITHM = "HS256"
ACCESS_MINUTES = 15
REFRESH_DAYS = 30

def utcnow() -> datetime:
    return datetime.now(timezone.utc)

def new_refresh_token() -> str:
    return secrets.token_urlsafe(48)

def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()

def create_access_token(user_id: int, session_id: str, role: str) -> str:
    now = utcnow()
    payload = {"sub": str(user_id), "sid": session_id, "role": role,
               "iat": now, "exp": now + timedelta(minutes=ACCESS_MINUTES),
               "iss": "investai", "aud": "investai-api"}
    return jwt.encode(payload, get_settings().auth_secret_key, algorithm=ALGORITHM)

def decode_access_token(token: str) -> dict:
    return jwt.decode(token, get_settings().auth_secret_key, algorithms=[ALGORITHM],
                      issuer="investai", audience="investai-api",
                      options={"require": ["sub", "sid", "iat", "exp", "iss", "aud"]})
