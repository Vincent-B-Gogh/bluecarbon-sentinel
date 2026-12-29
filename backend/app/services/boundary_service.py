"""GeoJSON boundary validation, geodesic measurement, and versioned persistence."""

from __future__ import annotations

import json
import math
from typing import Any

from fastapi import HTTPException, status
from pyproj import Geod
from shapely import is_valid, is_valid_reason
from shapely.geometry import MultiPolygon, Polygon, mapping, shape
from shapely.geometry.polygon import orient
from sqlalchemy import func, select
from sqlalchemy.orm import Session as DBSession

from app.core.config import Settings
from app.models.boundary import ProjectBoundary
from app.models.user import User
from app.schemas.boundary import (
    BoundaryHistoryResponse,
    BoundaryResponse,
    BoundarySummaryResponse,
)
from app.services.project_service import _get_project_and_role

SUPPORTED_GEOMETRY_TYPES = ("Polygon", "MultiPolygon")
SUPPORTED_CRS_NAMES = {
    "EPSG:4326",
    "urn:ogc:def:crs:EPSG::4326",
    "urn:ogc:def:crs:OGC:1.3:CRS84",
}
MEASUREMENT_METHOD = "WGS84 geodesic (pyproj.Geod)"
WGS84_GEOD = Geod(ellps="WGS84")


def _reject_non_finite_constant(token: str) -> Any:
    raise ValueError(f"Non-finite numeric constant '{token}' is not allowed in GeoJSON.")


def _validate_crs_member(obj: dict[str, Any]) -> None:
    if "crs" not in obj or obj["crs"] is None:
        return
    crs = obj["crs"]
    if isinstance(crs, str) and crs.strip() in SUPPORTED_CRS_NAMES:
        return
    if isinstance(crs, dict):
        props = crs.get("properties")
        name = props.get("name") if isinstance(props, dict) else None
        if isinstance(name, str) and name.strip() in SUPPORTED_CRS_NAMES:
            return
    raise HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        detail="Unsupported CRS declaration. Boundaries must use RFC 7946 WGS84 (EPSG:4326) coordinates.",
    )


def _validate_position(pos: Any) -> list[float]:
    if not isinstance(pos, (list, tuple)) or len(pos) not in (2, 3):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Each GeoJSON coordinate position must be [longitude, latitude] (or [lon, lat, elev]).",
        )
    lon, lat = pos[0], pos[1]
    if isinstance(lon, bool) or isinstance(lat, bool):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Coordinate values must be finite numbers, not booleans.",
        )
    if not isinstance(lon, (int, float)) or not isinstance(lat, (int, float)):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Coordinate values must be finite numbers.",
        )
    if not (math.isfinite(lon) and math.isfinite(lat)):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Coordinate values must be finite (NaN/Infinity are rejected).",
        )
    if len(pos) == 3:
        z = pos[2]
        if isinstance(z, bool) or not isinstance(z, (int, float)) or not math.isfinite(z):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Elevation coordinate must be a finite number.",
            )
    if lon < -180.0 or lon > 180.0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Longitude {lon} is outside [-180, 180]. Use RFC 7946 [longitude, latitude] ordering.",
        )
    if lat < -90.0 or lat > 90.0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Latitude {lat} is outside [-90, 90]. Use RFC 7946 [longitude, latitude] ordering.",
        )
    return [float(lon), float(lat)]


def _validate_polygon_coords(
    rings: Any,
    settings: Settings,
    coord_count: int,
    ring_count: int,
) -> tuple[list[list[list[float]]], int, int]:
    if not isinstance(rings, list) or len(rings) == 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Polygon coordinates must be a non-empty list of linear rings.",
        )

    normalized_rings: list[list[list[float]]] = []
    for ring in rings:
        ring_count += 1
        if ring_count > settings.bcs_max_geojson_rings:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=f"GeoJSON exceeds maximum ring limit ({settings.bcs_max_geojson_rings}).",
            )
        if not isinstance(ring, list) or len(ring) < 4:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Each linear ring must contain at least 4 coordinate positions.",
            )
        norm_ring: list[list[float]] = []
        for pos in ring:
            coord_count += 1
            if coord_count > settings.bcs_max_geojson_coordinates:
                raise HTTPException(
                    status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    detail=(
                        f"GeoJSON exceeds maximum coordinate limit "
                        f"({settings.bcs_max_geojson_coordinates})."
                    ),
                )
            norm_ring.append(_validate_position(pos))
        if norm_ring[0] != norm_ring[-1]:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Linear ring is not closed (first and last coordinates must match).",
            )
        normalized_rings.append(norm_ring)

    return normalized_rings, coord_count, ring_count


def _extract_and_normalize_geometry(
    payload: Any,
    settings: Settings,
) -> tuple[Polygon | MultiPolygon, dict[str, Any]]:
    if not isinstance(payload, dict):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="GeoJSON payload must be a JSON object.",
        )

    _validate_crs_member(payload)
    obj_type = payload.get("type")

    if obj_type == "Feature":
        geom_obj = payload.get("geometry")
        if not isinstance(geom_obj, dict):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="GeoJSON Feature must include a non-null geometry object.",
            )
        _validate_crs_member(geom_obj)
    else:
        geom_obj = payload

    geom_type = geom_obj.get("type")
    if geom_type not in SUPPORTED_GEOMETRY_TYPES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                f"Unsupported GeoJSON type '{geom_type}'. "
                "Only Polygon, MultiPolygon, or a Feature wrapping either is accepted."
            ),
        )

    raw_coords = geom_obj.get("coordinates")
    if not isinstance(raw_coords, list) or len(raw_coords) == 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="GeoJSON geometry must contain non-empty coordinates.",
        )

    coord_count = 0
    ring_count = 0
    if geom_type == "Polygon":
        norm_coords, coord_count, ring_count = _validate_polygon_coords(
            raw_coords, settings, coord_count, ring_count
        )
        candidate = {"type": "Polygon", "coordinates": norm_coords}
    else:
        if len(raw_coords) > settings.bcs_max_geojson_polygons:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=f"MultiPolygon exceeds maximum polygon limit ({settings.bcs_max_geojson_polygons}).",
            )
        norm_polys: list[list[list[list[float]]]] = []
        for poly_coords in raw_coords:
            norm_poly, coord_count, ring_count = _validate_polygon_coords(
                poly_coords, settings, coord_count, ring_count
            )
            norm_polys.append(norm_poly)
        candidate = {"type": "MultiPolygon", "coordinates": norm_polys}

    try:
        geom = shape(candidate)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Malformed GeoJSON geometry: {exc}",
        ) from exc

    if geom.is_empty or geom.geom_type not in SUPPORTED_GEOMETRY_TYPES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Geometry must be a non-empty Polygon or MultiPolygon.",
        )

    if not is_valid(geom):
        reason = is_valid_reason(geom)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Invalid geometry: {reason}. Please correct the boundary topology before uploading.",
        )

    if isinstance(geom, Polygon):
        oriented: Polygon | MultiPolygon = orient(geom, sign=1.0)
    else:
        oriented = MultiPolygon([orient(part, sign=1.0) for part in geom.geoms])

    normalized_dict = json.loads(json.dumps(mapping(oriented)))
    return oriented, normalized_dict


def _measure_geodesic(geom: Polygon | MultiPolygon) -> tuple[float, float]:
    area_m2, perimeter_m = WGS84_GEOD.geometry_area_perimeter(geom)
    area_m2 = abs(float(area_m2))
    perimeter_m = abs(float(perimeter_m))
    if not (math.isfinite(area_m2) and area_m2 > 0.0):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Boundary geometry has zero or non-positive geodesic area.",
        )
    if not (math.isfinite(perimeter_m) and perimeter_m > 0.0):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Boundary geometry has zero or non-positive perimeter.",
        )
    area_ha = round(area_m2 / 10_000.0, 4)
    perimeter_rounded = round(perimeter_m, 2)
    if area_ha <= 0.0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Boundary area is too small to measure positively in hectares.",
        )
    return area_ha, perimeter_rounded


def parse_geojson_bytes(raw_bytes: bytes, settings: Settings) -> dict[str, Any]:
    """Decode and parse raw GeoJSON bytes while enforcing byte limit and finite JSON numbers."""
    if len(raw_bytes) == 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Uploaded GeoJSON payload is empty.",
        )
    if len(raw_bytes) > settings.bcs_max_geojson_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"GeoJSON payload exceeds maximum allowed size ({settings.bcs_max_geojson_bytes} bytes).",
        )
    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Uploaded file must be valid UTF-8 encoded JSON/GeoJSON.",
        ) from exc

    try:
        parsed = json.loads(text, parse_constant=_reject_non_finite_constant)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Invalid JSON/GeoJSON: {exc}",
        ) from exc

    if not isinstance(parsed, dict):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="GeoJSON root must be a JSON object.",
        )
    return parsed


def _to_boundary_response(row: ProjectBoundary) -> BoundaryResponse:
    return BoundaryResponse(
        id=row.id,
        project_id=row.project_id,
        version=row.version,
        geometry_type=row.geometry_type,
        geometry=json.loads(row.geometry_geojson),
        crs=row.crs,
        calculated_area_ha=row.calculated_area_ha,
        perimeter_m=row.perimeter_m,
        measurement_method=row.measurement_method,
        source=row.source,
        created_by=row.created_by,
        created_at=row.created_at,
    )


def create_boundary_version(
    db: DBSession,
    project_id: str,
    user: User,
    payload: Any,
    settings: Settings,
    source: str = "geojson_upload",
) -> BoundaryResponse:
    """Validate, measure, and persist a new immutable ProjectBoundary version."""
    _, role = _get_project_and_role(db, project_id, user)
    if role not in ("ADMIN", "OWNER"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only project owners or administrators can upload project boundaries.",
        )

    geom, normalized_dict = _extract_and_normalize_geometry(payload, settings)
    area_ha, perimeter_m = _measure_geodesic(geom)

    current_max = db.scalar(
        select(func.max(ProjectBoundary.version)).where(ProjectBoundary.project_id == project_id)
    )
    next_version = int(current_max or 0) + 1
    clean_source = (source or "geojson_upload").strip()[:64] or "geojson_upload"

    boundary = ProjectBoundary(
        project_id=project_id,
        version=next_version,
        geometry_type=geom.geom_type,
        geometry_geojson=json.dumps(normalized_dict, sort_keys=True, separators=(",", ":")),
        crs="EPSG:4326",
        calculated_area_ha=area_ha,
        perimeter_m=perimeter_m,
        measurement_method=MEASUREMENT_METHOD,
        source=clean_source,
        created_by=user.id,
    )
    db.add(boundary)
    db.commit()
    db.refresh(boundary)
    return _to_boundary_response(boundary)


def get_current_boundary(db: DBSession, project_id: str, user: User) -> BoundaryResponse:
    """Return the latest boundary version for an authorized project member or ADMIN."""
    _get_project_and_role(db, project_id, user)
    row = db.scalar(
        select(ProjectBoundary)
        .where(ProjectBoundary.project_id == project_id)
        .order_by(ProjectBoundary.version.desc())
        .limit(1)
    )
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No geographic boundary has been uploaded for this project yet.",
        )
    return _to_boundary_response(row)


def get_boundary_history(db: DBSession, project_id: str, user: User) -> BoundaryHistoryResponse:
    """Return boundary versions ordered newest-first (version_desc)."""
    _get_project_and_role(db, project_id, user)
    rows = db.scalars(
        select(ProjectBoundary)
        .where(ProjectBoundary.project_id == project_id)
        .order_by(ProjectBoundary.version.desc())
    ).all()
    current_version = rows[0].version if rows else None
    return BoundaryHistoryResponse(
        project_id=project_id,
        current_version=current_version,
        items=[
            BoundarySummaryResponse(
                id=row.id,
                project_id=row.project_id,
                version=row.version,
                geometry_type=row.geometry_type,
                crs=row.crs,
                calculated_area_ha=row.calculated_area_ha,
                perimeter_m=row.perimeter_m,
                measurement_method=row.measurement_method,
                source=row.source,
                created_by=row.created_by,
                created_at=row.created_at,
                is_current=(row.version == current_version),
            )
            for row in rows
        ],
    )


def get_boundary_version(db: DBSession, project_id: str, version: int, user: User) -> BoundaryResponse:
    """Return a specific immutable historical boundary version."""
    _get_project_and_role(db, project_id, user)
    row = db.scalar(
        select(ProjectBoundary).where(
            ProjectBoundary.project_id == project_id,
            ProjectBoundary.version == version,
        )
    )
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Boundary version {version} not found for this project.",
        )
    return _to_boundary_response(row)


def build_geojson_feature(boundary: BoundaryResponse) -> dict[str, Any]:
    """Wrap a stored boundary version as an RFC 7946 GeoJSON Feature for download."""
    return {
        "type": "Feature",
        "properties": {
            "project_id": boundary.project_id,
            "boundary_id": boundary.id,
            "version": boundary.version,
            "crs": boundary.crs,
            "calculated_area_ha": boundary.calculated_area_ha,
            "perimeter_m": boundary.perimeter_m,
            "measurement_method": boundary.measurement_method,
            "area_basis": boundary.area_basis,
            "source": boundary.source,
            "created_at": boundary.created_at.isoformat(),
        },
        "geometry": boundary.geometry,
    }
