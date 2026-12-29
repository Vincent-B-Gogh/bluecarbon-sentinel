"""Project and membership Pydantic schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

EcosystemLiteral = Literal["MANGROVE"]
ProjectStatusLiteral = Literal["DRAFT", "ACTIVE", "ARCHIVED"]
ProjectRoleLiteral = Literal["OWNER", "FIELD_RESEARCHER", "REVIEWER"]


def _clean_optional_str(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


class ProjectCreate(BaseModel):
    """Payload to create a mangrove MRV project."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=4000)
    ecosystem: EcosystemLiteral = "MANGROVE"
    country_code: str = Field(default="IN", min_length=2, max_length=2)
    state: str | None = Field(default=None, max_length=100)
    district: str | None = Field(default=None, max_length=100)
    site_name: str | None = Field(default=None, max_length=160)
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    area_ha: float | None = Field(default=None, gt=0.0, le=10_000_000.0)
    status: Literal["DRAFT", "ACTIVE"] = "DRAFT"

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Project name must be at least 2 characters.")
        return cleaned

    @field_validator("country_code")
    @classmethod
    def clean_country_code(cls, value: str) -> str:
        cleaned = value.strip().upper()
        if len(cleaned) != 2 or not cleaned.isalpha():
            raise ValueError("Country code must be a 2-letter ISO code (e.g. IN).")
        return cleaned

    @field_validator("description", "state", "district", "site_name", mode="before")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        return _clean_optional_str(value)

    @model_validator(mode="after")
    def validate_coordinate_pair(self) -> ProjectCreate:
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Latitude and longitude must either both be supplied or both be absent.")
        return self


class ProjectUpdate(BaseModel):
    """Payload to update project metadata or archive a project."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=4000)
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    state: str | None = Field(default=None, max_length=100)
    district: str | None = Field(default=None, max_length=100)
    site_name: str | None = Field(default=None, max_length=160)
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    area_ha: float | None = Field(default=None, gt=0.0, le=10_000_000.0)
    status: ProjectStatusLiteral | None = None

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Project name must be at least 2 characters.")
        return cleaned

    @field_validator("country_code")
    @classmethod
    def clean_country_code(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().upper()
        if len(cleaned) != 2 or not cleaned.isalpha():
            raise ValueError("Country code must be a 2-letter ISO code (e.g. IN).")
        return cleaned

    @field_validator("description", "state", "district", "site_name", mode="before")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        return _clean_optional_str(value)


class ProjectResponse(BaseModel):
    """Serialized project record with caller's effective role."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: str | None
    ecosystem: str
    country_code: str
    state: str | None
    district: str | None
    site_name: str | None
    latitude: float | None
    longitude: float | None
    area_ha: float | None
    status: str
    created_by: str
    my_role: str | None = None
    created_at: datetime
    updated_at: datetime


class ProjectListResponse(BaseModel):
    """Paginated list of accessible projects."""

    items: list[ProjectResponse]
    total: int
    limit: int
    offset: int


class MemberAddRequest(BaseModel):
    """Request to assign a user to a project."""

    model_config = ConfigDict(extra="forbid")

    email: EmailStr | None = None
    user_id: str | None = None
    role: ProjectRoleLiteral

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: str | None) -> str | None:
        return value.strip().lower() if isinstance(value, str) else value

    @model_validator(mode="after")
    def require_identifier(self) -> MemberAddRequest:
        if not self.email and not self.user_id:
            raise ValueError("Provide either email or user_id.")
        return self


class MemberResponse(BaseModel):
    """Project membership entry."""

    user_id: str
    email: str
    full_name: str
    role: str
    created_at: datetime
