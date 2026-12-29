"""Authentication, session lifecycle, and admin bootstrap services."""

from __future__ import annotations

from datetime import timedelta

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session as DBSession

from app.core.config import Settings
from app.core.security import (
    ensure_utc,
    generate_session_token,
    hash_password,
    hash_session_token,
    utc_now,
    validate_password_strength,
    verify_password,
)
from app.models.session import Session as AuthSession
from app.models.user import User


def normalize_email(email: str) -> str:
    """Normalize email address consistently before persistence or lookup."""
    return email.strip().lower()


def register_user(db: DBSession, email: str, full_name: str, password: str) -> User:
    """Create a standard USER account with Argon2id password hashing."""
    norm_email = normalize_email(email)
    existing = db.scalar(select(User).where(User.email == norm_email))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email address already exists.",
        )

    user = User(
        email=norm_email,
        full_name=full_name.strip(),
        password_hash=hash_password(password),
        system_role="USER",
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def authenticate_user(db: DBSession, email: str, password: str) -> User:
    """Verify user credentials and active status."""
    norm_email = normalize_email(email)
    user = db.scalar(select(User).where(User.email == norm_email))
    if user is None or not verify_password(password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is inactive.",
        )
    return user


def create_user_session(db: DBSession, user: User, settings: Settings) -> tuple[AuthSession, str]:
    """Create a persistent revocable session and return (session_row, raw_token)."""
    raw_token, token_hash = generate_session_token()
    now = utc_now()
    session_row = AuthSession(
        user_id=user.id,
        token_hash=token_hash,
        expires_at=now + timedelta(minutes=settings.bcs_session_expire_minutes),
        created_at=now,
    )
    db.add(session_row)
    db.commit()
    db.refresh(session_row)
    return session_row, raw_token


def resolve_session_user(db: DBSession, raw_token: str) -> tuple[AuthSession, User]:
    """Look up an active, non-expired, non-revoked session and its user."""
    token_hash = hash_session_token(raw_token)
    session_row = db.scalar(select(AuthSession).where(AuthSession.token_hash == token_hash))
    if session_row is None or session_row.revoked_at is not None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated.")

    if ensure_utc(session_row.expires_at) <= utc_now():
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session has expired.")

    user = db.get(User, session_row.user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated.")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This account is inactive.")
    return session_row, user


def revoke_session(db: DBSession, session_row: AuthSession) -> None:
    """Mark an existing session as revoked."""
    if session_row.revoked_at is None:
        session_row.revoked_at = utc_now()
        db.add(session_row)
        db.commit()


def create_admin_account(db: DBSession, email: str, full_name: str, password: str) -> User:
    """Create an ADMIN account via local operator bootstrap, refusing overwrites."""
    norm_email = normalize_email(email)
    if "@" not in norm_email or len(norm_email) < 5:
        raise ValueError("Provide a valid administrator email address.")
    if len(full_name.strip()) < 2:
        raise ValueError("Full name must be at least 2 characters.")
    pwd_error = validate_password_strength(password)
    if pwd_error:
        raise ValueError(pwd_error)

    existing = db.scalar(select(User).where(User.email == norm_email))
    if existing is not None:
        raise ValueError(f"Account '{norm_email}' already exists; refusing to overwrite.")

    admin = User(
        email=norm_email,
        full_name=full_name.strip(),
        password_hash=hash_password(password),
        system_role="ADMIN",
        is_active=True,
    )
    db.add(admin)
    db.commit()
    db.refresh(admin)
    return admin
