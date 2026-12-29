"""Project management and membership routes."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session as DBSession

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.user import User
from app.schemas.boundary import BoundaryHistoryResponse, BoundaryResponse
from app.schemas.project import (
    MemberAddRequest,
    MemberResponse,
    ProjectCreate,
    ProjectListResponse,
    ProjectResponse,
    ProjectStatusLiteral,
    ProjectUpdate,
)
from app.services import boundary_service, project_service

router = APIRouter(prefix="/projects", tags=["projects"])


@router.get("", response_model=ProjectListResponse)
def list_projects(
    status_filter: ProjectStatusLiteral | None = Query(default=None, alias="status"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ProjectListResponse:
    """List projects accessible to the authenticated user."""
    items, total = project_service.list_projects(
        db,
        user=current_user,
        status_filter=status_filter,
        limit=limit,
        offset=offset,
    )
    return ProjectListResponse(items=items, total=total, limit=limit, offset=offset)


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreate,
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ProjectResponse:
    """Create a new mangrove project and assign OWNER role to creator."""
    return project_service.create_project(db, user=current_user, payload=payload)


@router.get("/{project_id}", response_model=ProjectResponse)
def get_project(
    project_id: str,
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ProjectResponse:
    """Retrieve project metadata for an authorized member or ADMIN."""
    return project_service.get_project(db, project_id=project_id, user=current_user)


@router.patch("/{project_id}", response_model=ProjectResponse)
def update_project(
    project_id: str,
    payload: ProjectUpdate,
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ProjectResponse:
    """Update project metadata or archive status (OWNER or ADMIN only)."""
    return project_service.update_project(db, project_id=project_id, user=current_user, payload=payload)


@router.get("/{project_id}/members", response_model=list[MemberResponse])
def list_project_members(
    project_id: str,
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[MemberResponse]:
    """List project members (any project member or ADMIN)."""
    return project_service.list_members(db, project_id=project_id, user=current_user)


@router.post("/{project_id}/members", response_model=MemberResponse, status_code=status.HTTP_201_CREATED)
def add_project_member(
    project_id: str,
    payload: MemberAddRequest,
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MemberResponse:
    """Assign a user to a project (OWNER or ADMIN)."""
    return project_service.add_member(db, project_id=project_id, actor=current_user, payload=payload)


@router.delete("/{project_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_project_member(
    project_id: str,
    user_id: str,
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    """Remove a project member while preventing removal of the sole OWNER."""
    project_service.remove_member(db, project_id=project_id, target_user_id=user_id, actor=current_user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{project_id}/boundary", response_model=BoundaryResponse, status_code=status.HTTP_201_CREATED)
async def upload_project_boundary(
    project_id: str,
    request: Request,
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> BoundaryResponse:
    """Upload a GeoJSON Polygon/MultiPolygon/Feature and persist a new immutable boundary version."""
    content_length = request.headers.get("content-length")
    if content_length and content_length.isdigit():
        if int(content_length) > settings.bcs_max_geojson_bytes + 65_536:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail="Request exceeds maximum allowed GeoJSON upload size.",
            )

    content_type = (request.headers.get("content-type") or "").lower()
    source = "geojson_upload"
    if "multipart/form-data" in content_type:
        form = await request.form()
        upload = form.get("file")
        if upload is None or not hasattr(upload, "read"):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Multipart upload must include a 'file' field.",
            )
        filename = getattr(upload, "filename", "") or ""
        if Path(filename).suffix.lower() not in {".geojson", ".json"}:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Uploaded boundary file must have a .geojson or .json extension.",
            )
        raw_bytes = await upload.read(settings.bcs_max_geojson_bytes + 1)
        payload = boundary_service.parse_geojson_bytes(raw_bytes, settings)
        form_source = form.get("source")
        if isinstance(form_source, str) and form_source.strip():
            source = form_source.strip()
    else:
        raw_bytes = await request.body()
        parsed = boundary_service.parse_geojson_bytes(raw_bytes, settings)
        if "geojson" in parsed and isinstance(parsed["geojson"], dict):
            payload = parsed["geojson"]
            if isinstance(parsed.get("source"), str) and parsed["source"].strip():
                source = parsed["source"].strip()
        else:
            payload = parsed
            source = "api_json"

    return boundary_service.create_boundary_version(
        db,
        project_id=project_id,
        user=current_user,
        payload=payload,
        settings=settings,
        source=source,
    )


@router.get("/{project_id}/boundary", response_model=BoundaryResponse)
def get_current_project_boundary(
    project_id: str,
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> BoundaryResponse:
    """Return the latest boundary version for this project."""
    return boundary_service.get_current_boundary(db, project_id=project_id, user=current_user)


@router.get("/{project_id}/boundary/history", response_model=BoundaryHistoryResponse)
def get_project_boundary_history(
    project_id: str,
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> BoundaryHistoryResponse:
    """Return all boundary versions ordered newest-first (version_desc)."""
    return boundary_service.get_boundary_history(db, project_id=project_id, user=current_user)


@router.get("/{project_id}/boundary/history/{version}", response_model=BoundaryResponse)
def get_project_boundary_version(
    project_id: str,
    version: int,
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> BoundaryResponse:
    """Retrieve a specific immutable historical boundary version."""
    return boundary_service.get_boundary_version(
        db,
        project_id=project_id,
        version=version,
        user=current_user,
    )


@router.get("/{project_id}/boundary.geojson")
def download_project_boundary_geojson(
    project_id: str,
    version: int | None = Query(default=None, ge=1),
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    """Download the current (or requested) boundary version as RFC 7946 GeoJSON."""
    boundary = (
        boundary_service.get_boundary_version(db, project_id=project_id, version=version, user=current_user)
        if version is not None
        else boundary_service.get_current_boundary(db, project_id=project_id, user=current_user)
    )
    feature = boundary_service.build_geojson_feature(boundary)
    return JSONResponse(
        content=json.loads(json.dumps(feature)),
        media_type="application/geo+json",
        headers={
            "Content-Disposition": f'attachment; filename="project-{project_id}-v{boundary.version}.geojson"'
        },
    )
