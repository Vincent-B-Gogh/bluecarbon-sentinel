"""Project CRUD, membership, and server-side RBAC service layer."""

from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session as DBSession

from app.models.membership import ProjectMembership
from app.models.project import Project
from app.models.user import User
from app.schemas.project import (
    MemberAddRequest,
    MemberResponse,
    ProjectCreate,
    ProjectResponse,
    ProjectUpdate,
)


def _to_project_response(project: Project, my_role: str | None) -> ProjectResponse:
    return ProjectResponse(
        id=project.id,
        name=project.name,
        description=project.description,
        ecosystem=project.ecosystem,
        country_code=project.country_code,
        state=project.state,
        district=project.district,
        site_name=project.site_name,
        latitude=project.latitude,
        longitude=project.longitude,
        area_ha=project.area_ha,
        status=project.status,
        created_by=project.created_by,
        my_role=my_role,
        created_at=project.created_at,
        updated_at=project.updated_at,
    )


def _effective_role(db: DBSession, project_id: str, user: User) -> str | None:
    if user.system_role == "ADMIN":
        return "ADMIN"
    membership = db.scalar(
        select(ProjectMembership).where(
            ProjectMembership.project_id == project_id,
            ProjectMembership.user_id == user.id,
        )
    )
    return membership.role if membership is not None else None


def _get_project_and_role(db: DBSession, project_id: str, user: User) -> tuple[Project, str]:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    role = _effective_role(db, project_id, user)
    if role is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this project.",
        )
    return project, role


def list_projects(
    db: DBSession,
    user: User,
    status_filter: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[ProjectResponse], int]:
    """List projects visible to the authenticated user with pagination."""
    if user.system_role == "ADMIN":
        count_stmt = select(func.count(Project.id))
        stmt = select(Project).order_by(Project.created_at.desc())
        if status_filter:
            count_stmt = count_stmt.where(Project.status == status_filter)
            stmt = stmt.where(Project.status == status_filter)
        total = int(db.scalar(count_stmt) or 0)
        rows = db.scalars(stmt.limit(limit).offset(offset)).all()
        return [_to_project_response(p, "ADMIN") for p in rows], total

    count_stmt = (
        select(func.count(Project.id))
        .join(ProjectMembership, ProjectMembership.project_id == Project.id)
        .where(ProjectMembership.user_id == user.id)
    )
    stmt = (
        select(Project, ProjectMembership.role)
        .join(ProjectMembership, ProjectMembership.project_id == Project.id)
        .where(ProjectMembership.user_id == user.id)
        .order_by(Project.created_at.desc())
    )
    if status_filter:
        count_stmt = count_stmt.where(Project.status == status_filter)
        stmt = stmt.where(Project.status == status_filter)

    total = int(db.scalar(count_stmt) or 0)
    rows = db.execute(stmt.limit(limit).offset(offset)).all()
    return [_to_project_response(project, role) for project, role in rows], total


def create_project(db: DBSession, user: User, payload: ProjectCreate) -> ProjectResponse:
    """Create a project and assign OWNER membership to the creator."""
    project = Project(
        name=payload.name,
        description=payload.description,
        ecosystem=payload.ecosystem,
        country_code=payload.country_code,
        state=payload.state,
        district=payload.district,
        site_name=payload.site_name,
        latitude=payload.latitude,
        longitude=payload.longitude,
        area_ha=payload.area_ha,
        status=payload.status,
        created_by=user.id,
    )
    db.add(project)
    db.flush()

    membership = ProjectMembership(
        project_id=project.id,
        user_id=user.id,
        role="OWNER",
    )
    db.add(membership)
    db.commit()
    db.refresh(project)
    effective = "ADMIN" if user.system_role == "ADMIN" else "OWNER"
    return _to_project_response(project, effective)


def get_project(db: DBSession, project_id: str, user: User) -> ProjectResponse:
    """Return a single project if user is ADMIN or project member."""
    project, role = _get_project_and_role(db, project_id, user)
    return _to_project_response(project, role)


def update_project(db: DBSession, project_id: str, user: User, payload: ProjectUpdate) -> ProjectResponse:
    """Update project metadata or status; permitted for OWNER or ADMIN only."""
    project, role = _get_project_and_role(db, project_id, user)
    if role not in ("ADMIN", "OWNER"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only project owners or administrators can modify project metadata.",
        )

    updates = payload.model_dump(exclude_unset=True)
    next_lat = updates.get("latitude", project.latitude) if "latitude" in updates else project.latitude
    next_lon = updates.get("longitude", project.longitude) if "longitude" in updates else project.longitude
    if (next_lat is None) != (next_lon is None):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Latitude and longitude must either both be supplied or both be absent.",
        )

    for field, value in updates.items():
        setattr(project, field, value)

    db.add(project)
    db.commit()
    db.refresh(project)
    return _to_project_response(project, role)


def list_members(db: DBSession, project_id: str, user: User) -> list[MemberResponse]:
    """List members for a project; permitted for ADMIN or any project member."""
    _get_project_and_role(db, project_id, user)
    rows = db.execute(
        select(ProjectMembership, User)
        .join(User, User.id == ProjectMembership.user_id)
        .where(ProjectMembership.project_id == project_id)
        .order_by(ProjectMembership.created_at.asc())
    ).all()
    return [
        MemberResponse(
            user_id=member_user.id,
            email=member_user.email,
            full_name=member_user.full_name,
            role=membership.role,
            created_at=membership.created_at,
        )
        for membership, member_user in rows
    ]


def add_member(db: DBSession, project_id: str, actor: User, payload: MemberAddRequest) -> MemberResponse:
    """Add a member to a project; enforces role assignment rules."""
    _, actor_role = _get_project_and_role(db, project_id, actor)
    if actor_role not in ("ADMIN", "OWNER"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only project owners or administrators can manage project members.",
        )
    if actor_role != "ADMIN" and payload.role == "OWNER":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Project owners can assign FIELD_RESEARCHER or REVIEWER roles only.",
        )

    target_user: User | None = None
    if payload.user_id:
        target_user = db.get(User, payload.user_id)
    elif payload.email:
        target_user = db.scalar(select(User).where(User.email == payload.email.strip().lower()))

    if target_user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target user not found.")
    if not target_user.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot add an inactive user.")

    existing = db.scalar(
        select(ProjectMembership).where(
            ProjectMembership.project_id == project_id,
            ProjectMembership.user_id == target_user.id,
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User is already a member of this project.",
        )

    membership = ProjectMembership(
        project_id=project_id,
        user_id=target_user.id,
        role=payload.role,
    )
    db.add(membership)
    db.commit()
    db.refresh(membership)
    return MemberResponse(
        user_id=target_user.id,
        email=target_user.email,
        full_name=target_user.full_name,
        role=membership.role,
        created_at=membership.created_at,
    )


def remove_member(db: DBSession, project_id: str, target_user_id: str, actor: User) -> None:
    """Remove a member from a project while protecting the last remaining OWNER."""
    _, actor_role = _get_project_and_role(db, project_id, actor)
    if actor_role not in ("ADMIN", "OWNER"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only project owners or administrators can remove project members.",
        )

    membership = db.scalar(
        select(ProjectMembership).where(
            ProjectMembership.project_id == project_id,
            ProjectMembership.user_id == target_user_id,
        )
    )
    if membership is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Membership not found.")

    if membership.role == "OWNER":
        owner_count = int(
            db.scalar(
                select(func.count(ProjectMembership.id)).where(
                    ProjectMembership.project_id == project_id,
                    ProjectMembership.role == "OWNER",
                )
            )
            or 0
        )
        if owner_count <= 1:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot remove the only remaining project OWNER.",
            )

    db.delete(membership)
    db.commit()
