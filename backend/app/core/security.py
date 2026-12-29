"""Password hashing, high-entropy session tokens, and UTC helpers."""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timezone

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

_password_hasher = PasswordHasher()


def utc_now() -> datetime:
    """Return current timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def ensure_utc(dt: datetime) -> datetime:
    """Normalize naive datetimes loaded from SQLite to UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored Argon2id hash."""
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def validate_password_strength(password: str) -> str | None:
    """Return a human-readable error if password is too weak, else None."""
    if len(password) < 10:
        return "Password must be at least 10 characters long."
    if not any(ch.islower() for ch in password):
        return "Password must include at least one lowercase letter."
    if not any(ch.isupper() for ch in password):
        return "Password must include at least one uppercase letter."
    if not any(ch.isdigit() for ch in password):
        return "Password must include at least one digit."
    return None


def generate_session_token() -> tuple[str, str]:
    """Generate a (raw_token, sha256_hex_hash) pair for cookie sessions."""
    raw = secrets.token_urlsafe(32)
    return raw, hash_session_token(raw)


def hash_session_token(raw_token: str) -> str:
    """Return the deterministic SHA-256 hex digest of a session token."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
