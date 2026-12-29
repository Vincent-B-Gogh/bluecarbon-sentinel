"""Authentication routes using HttpOnly database-backed cookie sessions."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session as DBSession

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.dependencies import get_current_session, get_current_user
from app.models.session import Session as AuthSession
from app.models.user import User
from app.schemas.auth import AuthMessageResponse, LoginRequest, RegisterRequest
from app.schemas.user import UserResponse
from app.services.auth_service import (
    authenticate_user,
    create_user_session,
    register_user,
    revoke_session,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _set_session_cookie(response: Response, raw_token: str, settings: Settings) -> None:
    response.set_cookie(
        key=settings.bcs_session_cookie_name,
        value=raw_token,
        max_age=settings.bcs_session_expire_minutes * 60,
        httponly=True,
        samesite="lax",
        secure=settings.bcs_cookie_secure,
        path="/",
    )


def _clear_session_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=settings.bcs_session_cookie_name,
        httponly=True,
        samesite="lax",
        secure=settings.bcs_cookie_secure,
        path="/",
    )


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    db: DBSession = Depends(get_db),
) -> UserResponse:
    """Register a standard USER account."""
    user = register_user(db, email=payload.email, full_name=payload.full_name, password=payload.password)
    return UserResponse.model_validate(user)


@router.post("/login", response_model=AuthMessageResponse)
def login(
    payload: LoginRequest,
    response: Response,
    db: DBSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthMessageResponse:
    """Authenticate user credentials, create a revocable DB session, and set HttpOnly cookie."""
    user = authenticate_user(db, email=payload.email, password=payload.password)
    _, raw_token = create_user_session(db, user, settings)
    _set_session_cookie(response, raw_token, settings)
    return AuthMessageResponse(detail="Login successful.", user=UserResponse.model_validate(user))


@router.post("/logout", response_model=AuthMessageResponse)
def logout(
    response: Response,
    session_and_user: tuple[AuthSession, User] = Depends(get_current_session),
    db: DBSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthMessageResponse:
    """Revoke the active database session and clear the session cookie."""
    session_row, _ = session_and_user
    revoke_session(db, session_row)
    _clear_session_cookie(response, settings)
    return AuthMessageResponse(detail="Logged out.")


@router.get("/me", response_model=UserResponse)
def me(current_user: User = Depends(get_current_user)) -> UserResponse:
    """Return the authenticated user's profile."""
    return UserResponse.model_validate(current_user)
