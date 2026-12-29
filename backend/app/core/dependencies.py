"""FastAPI dependencies for authentication, CSRF Origin protection, and RBAC."""

from __future__ import annotations

from urllib.parse import urlparse

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session as DBSession

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.models.session import Session as AuthSession
from app.models.user import User
from app.services.auth_service import resolve_session_user

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def verify_browser_origin(request: Request, settings: Settings = Depends(get_settings)) -> None:
    """Protect cookie-authenticated state-changing endpoints against cross-origin CSRF."""
    if request.method in SAFE_METHODS:
        return

    origin = request.headers.get("origin")
    if origin:
        if origin.rstrip("/") not in settings.trusted_browser_origins:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Untrusted request origin.")
        return

    referer = request.headers.get("referer")
    if referer:
        parsed = urlparse(referer)
        referer_origin = f"{parsed.scheme}://{parsed.netloc}".rstrip("/")
        if referer_origin not in settings.trusted_browser_origins:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Untrusted request referer.")


def get_current_session(
    request: Request,
    db: DBSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> tuple[AuthSession, User]:
    """Resolve current session and active user from the HttpOnly session cookie."""
    raw_token = request.cookies.get(settings.bcs_session_cookie_name)
    if not raw_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated.")
    return resolve_session_user(db, raw_token)


def get_current_user(
    session_and_user: tuple[AuthSession, User] = Depends(get_current_session),
) -> User:
    """Return the authenticated active User."""
    return session_and_user[1]


def require_admin(user: User = Depends(get_current_user)) -> User:
    """Require platform ADMIN system role."""
    if user.system_role != "ADMIN":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Administrator role required.")
    return user
