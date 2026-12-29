"""User response schemas."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class UserResponse(BaseModel):
    """Publicly safe user profile (never exposes password hashes)."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    full_name: str
    system_role: str
    is_active: bool
    created_at: datetime
