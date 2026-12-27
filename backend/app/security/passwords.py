"""Argon2id password hashing helpers."""
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2, hash_len=32, salt_len=16)
_DUMMY_HASH = _hasher.hash("InvestAI dummy password used for timing equalization")

def hash_password(password: str) -> str:
    return _hasher.hash(password)

def verify_password(password: str, encoded: str | None) -> bool:
    candidate = encoded or _DUMMY_HASH
    try:
        return _hasher.verify(candidate, password) and encoded is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False

def password_needs_rehash(encoded: str) -> bool:
    try:
        return _hasher.check_needs_rehash(encoded)
    except (VerificationError, InvalidHashError):
        return True
