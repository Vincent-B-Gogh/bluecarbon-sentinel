"""Service layer for importing, creating, reviewing, and evaluating field-reference observations."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import re
from collections import Counter
from datetime import date
from typing import Any

import rasterio
from fastapi import HTTPException, status
from pyproj import Geod, Transformer
from shapely.geometry import Point, shape
from sqlalchemy import select
from sqlalchemy.orm import Session as DBSession

from app.core.config import Settings
from app.core.security import utc_now
from app.models.boundary import ProjectBoundary
from app.models.field_reference import (
    FIELD_OBSERVATION_METHODS,
    HABITAT_CLASSES,
    FieldReferenceObservation,
)
from app.models.monitoring_run import MonitoringRun
from app.models.user import User
from app.schemas.field_reference import (
    FieldReferenceCreateRequest,
    FieldReferenceEvaluationResult,
    FieldReferenceImportSummary,
    FieldReferenceRecord,
    FieldReferenceReviewRequest,
    FieldValidationEligibilitySummary,
)
from app.services.project_service import _get_project_and_role
from bluecarbon.schema import CLASSES, IGNORE_INDEX

MAX_IMPORT_BYTES = 2 * 1024 * 1024  # 2 MiB
MAX_IMPORT_RECORDS = 500
FIELD_VISIT_METHODS = {"FIELD_VISIT", "FIELD_VISIT_GROUND", "FIELD_VISIT_BOAT", "FIELD_VISIT_DRONE"}
DESK_METHODS = {"DESK_INTERPRETATION", "DESK_INTERPRETATION_HIGH_RES"}
ACCEPTED_STATUSES = {"ACCEPTED", "REVIEWED_ELIGIBLE"}
REJECTED_STATUSES = {"REJECTED", "REVIEWED_EXCLUDED"}
FILENAME_SAFE_RE = re.compile(r"[^A-Za-z0-9._-]+")
ID_TO_KEY: dict[int, str] = {c.id: c.key for c in CLASSES}
WGS84_GEOD = Geod(ellps="WGS84")


def _sanitize_filename(name: str | None) -> str | None:
    if not name:
        return None
    base = name.replace("\\", "/").split("/")[-1]
    cleaned = FILENAME_SAFE_RE.sub("_", base).strip("._")
    return cleaned[:120] if cleaned else None


def _to_record(row: FieldReferenceObservation) -> FieldReferenceRecord:
    return FieldReferenceRecord(
        id=row.id,
        project_id=row.project_id,
        observation_id=row.observation_id,
        observation_date=row.observation_date,
        latitude=row.latitude,
        longitude=row.longitude,
        observed_habitat_class=row.observed_habitat_class,
        observation_method=row.observation_method,
        observer_or_source=row.observer_or_source,
        positional_accuracy_m=row.positional_accuracy_m,
        notes=row.notes,
        evidence_identifier=row.evidence_identifier,
        sample_id=row.sample_id,
        monitoring_run_id=row.monitoring_run_id,
        provenance_class=row.provenance_class,
        review_status=row.review_status,
        review_notes=row.review_notes,
        source_format=row.source_format,
        source_filename=row.source_filename,
        source_sha256=row.source_sha256,
        imported_by=row.imported_by,
        reviewed_by=row.reviewed_by,
        reviewed_at=row.reviewed_at,
        created_at=row.created_at,
    )


def _validate_single_row(raw: dict[str, Any], index: int) -> tuple[dict[str, Any] | None, str | None]:
    obs_id = str(raw.get("observation_id") or "").strip()
    if not obs_id or len(obs_id) > 96:
        return None, f"Row {index}: missing or invalid observation_id."

    # Reject SAMPLE_TARGET records explicitly so proposed targets never sneak into field references
    if str(raw.get("classification") or "").strip().upper() == "SAMPLE_TARGET":
        return None, f"Row {index} ({obs_id}): SAMPLE_TARGET records are not observed field references."

    obs_date_raw = str(raw.get("observation_date") or "").strip()
    try:
        obs_date = date.fromisoformat(obs_date_raw[:10])
    except ValueError:
        return None, f"Row {index} ({obs_id}): observation_date must be ISO YYYY-MM-DD."

    try:
        lat = float(raw.get("latitude"))
        lon = float(raw.get("longitude"))
    except (TypeError, ValueError):
        return None, f"Row {index} ({obs_id}): latitude and longitude must be numeric."
    if not (math.isfinite(lat) and math.isfinite(lon) and -90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
        return None, f"Row {index} ({obs_id}): coordinates out of WGS84 bounds."

    hab_cls = str(raw.get("observed_habitat_class") or "").strip().lower()
    if hab_cls not in HABITAT_CLASSES:
        return (
            None,
            f"Row {index} ({obs_id}): observed_habitat_class '{hab_cls}' must be one of {list(HABITAT_CLASSES)}.",
        )

    method = str(raw.get("observation_method") or "").strip().upper()
    if method not in FIELD_OBSERVATION_METHODS:
        return (
            None,
            f"Row {index} ({obs_id}): observation_method '{method}' must be one of {list(FIELD_OBSERVATION_METHODS)}.",
        )

    observer = str(raw.get("observer_or_source") or "").strip()
    if not observer or len(observer) > 160:
        return None, f"Row {index} ({obs_id}): observer_or_source is required (never silently defaulted)."

    acc_raw = raw.get("positional_accuracy_m")
    acc_val: float | None = None
    if acc_raw is not None and str(acc_raw).strip() != "":
        try:
            acc_val = float(acc_raw)
        except (TypeError, ValueError):
            return None, f"Row {index} ({obs_id}): positional_accuracy_m must be numeric when provided."
        if not math.isfinite(acc_val) or acc_val < 0.0 or acc_val > 5000.0:
            return None, f"Row {index} ({obs_id}): positional_accuracy_m out of range [0, 5000]."

    notes = str(raw.get("notes")).strip() if raw.get("notes") is not None and str(raw.get("notes")).strip() else None
    ev_id = (
        str(raw.get("evidence_identifier")).strip()[:160]
        if raw.get("evidence_identifier") is not None and str(raw.get("evidence_identifier")).strip()
        else None
    )
    sample_id = (
        str(raw.get("sample_id")).strip()[:96]
        if raw.get("sample_id") is not None and str(raw.get("sample_id")).strip()
        else None
    )
    monitoring_run_id = (
        str(raw.get("monitoring_run_id")).strip()[:36]
        if raw.get("monitoring_run_id") is not None and str(raw.get("monitoring_run_id")).strip()
        else None
    )

    return {
        "observation_id": obs_id,
        "observation_date": obs_date,
        "latitude": lat,
        "longitude": lon,
        "observed_habitat_class": hab_cls,
        "observation_method": method,
        "observer_or_source": observer,
        "positional_accuracy_m": acc_val,
        "notes": notes,
        "evidence_identifier": ev_id,
        "sample_id": sample_id,
        "monitoring_run_id": monitoring_run_id,
    }, None


def _parse_payload_rows(raw_bytes: bytes, source_format: str) -> list[dict[str, Any]]:
    if len(raw_bytes) > MAX_IMPORT_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"Import file exceeds {MAX_IMPORT_BYTES // (1024 * 1024)} MiB limit.",
        )
    text = raw_bytes.decode("utf-8-sig")

    if source_format == "csv":
        reader = csv.DictReader(io.StringIO(text))
        if not reader.fieldnames:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="CSV file has no header row.")
        rows = [dict(r) for r in reader]
    elif source_format == "geojson":
        try:
            payload = json.loads(text)
        except json.JSONDecodeError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Invalid GeoJSON JSON: {exc}",
            ) from exc
        if payload.get("type") != "FeatureCollection" or not isinstance(payload.get("features"), list):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="GeoJSON import must be a FeatureCollection of Point features.",
            )
        rows = []
        for idx, feat in enumerate(payload["features"], start=1):
            geom = feat.get("geometry") or {}
            if geom.get("type") != "Point" or not isinstance(geom.get("coordinates"), list) or len(geom["coordinates"]) < 2:
                rows.append({"__invalid__": f"Feature {idx}: geometry must be a valid GeoJSON Point."})
                continue
            props = dict(feat.get("properties") or {})
            props.setdefault("longitude", geom["coordinates"][0])
            props.setdefault("latitude", geom["coordinates"][1])
            rows.append(props)
    else:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Supported import formats are 'csv' and 'geojson'.",
        )

    if len(rows) > MAX_IMPORT_RECORDS:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"Import batch exceeds maximum {MAX_IMPORT_RECORDS} records.",
        )
    return rows


def create_field_reference(
    db: DBSession,
    *,
    project_id: str,
    user: User,
    payload: FieldReferenceCreateRequest,
) -> FieldReferenceRecord:
    """Create a single field-reference observation record (always starts as UNREVIEWED)."""
    _, role = _get_project_and_role(db, project_id, user)
    if role not in ("ADMIN", "OWNER", "FIELD_RESEARCHER"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only project owners, field researchers, or administrators may create field observations.",
        )

    oid = payload.observation_id.strip()
    dup = db.scalar(
        select(FieldReferenceObservation).where(
            FieldReferenceObservation.project_id == project_id,
            FieldReferenceObservation.observation_id == oid,
        )
    )
    if dup is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Observation ID '{oid}' already exists in this project.",
        )

    canonical_json = json.dumps(payload.model_dump(mode="json"), sort_keys=True, separators=(",", ":")).encode("utf-8")
    row = FieldReferenceObservation(
        project_id=project_id,
        observation_id=oid,
        observation_date=payload.observation_date,
        latitude=payload.latitude,
        longitude=payload.longitude,
        observed_habitat_class=payload.observed_habitat_class,
        observation_method=payload.observation_method,
        observer_or_source=payload.observer_or_source.strip(),
        positional_accuracy_m=payload.positional_accuracy_m,
        notes=payload.notes.strip() if payload.notes and payload.notes.strip() else None,
        evidence_identifier=(
            payload.evidence_identifier.strip()
            if payload.evidence_identifier and payload.evidence_identifier.strip()
            else None
        ),
        sample_id=payload.sample_id.strip() if payload.sample_id and payload.sample_id.strip() else None,
        monitoring_run_id=(
            payload.monitoring_run_id.strip()
            if payload.monitoring_run_id and payload.monitoring_run_id.strip()
            else None
        ),
        provenance_class="FIELD_REFERENCE",
        review_status="UNREVIEWED",
        source_format="manual",
        source_sha256=hashlib.sha256(canonical_json).hexdigest(),
        imported_by=user.id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _to_record(row)


def import_field_references(
    db: DBSession,
    *,
    project_id: str,
    user: User,
    raw_bytes: bytes,
    source_format: str,
    filename: str | None = None,
) -> FieldReferenceImportSummary:
    """Import CSV or GeoJSON field-reference point observations into UNREVIEWED state."""
    _, role = _get_project_and_role(db, project_id, user)
    if role not in ("ADMIN", "OWNER", "FIELD_RESEARCHER"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only project owners, field researchers, or administrators may import field references.",
        )

    fmt = source_format.strip().lower()
    src_sha = hashlib.sha256(raw_bytes).hexdigest()
    safe_name = _sanitize_filename(filename)
    parsed_rows = _parse_payload_rows(raw_bytes, fmt)

    existing_ids = set(
        db.scalars(
            select(FieldReferenceObservation.observation_id).where(
                FieldReferenceObservation.project_id == project_id
            )
        ).all()
    )

    created_rows: list[FieldReferenceObservation] = []
    rejected_reasons: list[str] = []
    seen_batch: set[str] = set()

    for idx, raw in enumerate(parsed_rows, start=1):
        if "__invalid__" in raw:
            rejected_reasons.append(raw["__invalid__"])
            continue
        cleaned, err = _validate_single_row(raw, idx)
        if err or cleaned is None:
            rejected_reasons.append(err or f"Row {idx}: invalid record.")
            continue
        oid = cleaned["observation_id"]
        if oid in existing_ids or oid in seen_batch:
            rejected_reasons.append(f"Row {idx} ({oid}): duplicate observation_id for project.")
            continue
        seen_batch.add(oid)

        row = FieldReferenceObservation(
            project_id=project_id,
            observation_id=oid,
            observation_date=cleaned["observation_date"],
            latitude=cleaned["latitude"],
            longitude=cleaned["longitude"],
            observed_habitat_class=cleaned["observed_habitat_class"],
            observation_method=cleaned["observation_method"],
            observer_or_source=cleaned["observer_or_source"],
            positional_accuracy_m=cleaned["positional_accuracy_m"],
            notes=cleaned["notes"],
            evidence_identifier=cleaned["evidence_identifier"],
            sample_id=cleaned["sample_id"],
            monitoring_run_id=cleaned["monitoring_run_id"],
            provenance_class="FIELD_REFERENCE",
            review_status="UNREVIEWED",
            source_format=fmt,
            source_filename=safe_name,
            source_sha256=src_sha,
            imported_by=user.id,
        )
        db.add(row)
        created_rows.append(row)

    if created_rows:
        db.commit()
        for r in created_rows:
            db.refresh(r)

    return FieldReferenceImportSummary(
        project_id=project_id,
        source_format=fmt,
        source_sha256=src_sha,
        imported_count=len(created_rows),
        rejected_count=len(rejected_reasons),
        rejected_reasons=rejected_reasons[:25],
        observations=[_to_record(r) for r in created_rows],
        validation_notice=(
            "Imported records carry provenance_class='FIELD_REFERENCE' and start as UNREVIEWED. "
            "Upload alone does NOT constitute independent verification or accuracy validation."
        ),
    )


def list_field_references(
    db: DBSession,
    *,
    project_id: str,
    user: User,
    review_status: str | None = None,
    observation_method: str | None = None,
) -> list[FieldReferenceRecord]:
    """List private field-reference observations for an authorized project member or ADMIN."""
    _get_project_and_role(db, project_id, user)
    stmt = select(FieldReferenceObservation).where(FieldReferenceObservation.project_id == project_id)
    if review_status:
        stmt = stmt.where(FieldReferenceObservation.review_status == review_status.upper())
    if observation_method:
        stmt = stmt.where(FieldReferenceObservation.observation_method == observation_method.upper())
    rows = db.scalars(stmt.order_by(FieldReferenceObservation.created_at.desc())).all()
    return [_to_record(r) for r in rows]


def review_field_reference(
    db: DBSession,
    *,
    project_id: str,
    reference_id: str,
    payload: FieldReferenceReviewRequest,
    user: User,
) -> FieldReferenceRecord:
    """Record an explicit review decision with self-approval prevention (except explicit ADMIN override)."""
    _, role = _get_project_and_role(db, project_id, user)
    if role not in ("ADMIN", "OWNER", "REVIEWER"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only reviewers, project owners, or administrators may review field references.",
        )
    row = db.scalar(
        select(FieldReferenceObservation).where(
            FieldReferenceObservation.id == reference_id,
            FieldReferenceObservation.project_id == project_id,
        )
    )
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Field reference observation not found.")

    # Prevent non-ADMIN users from approving their own submitted observations
    is_self_review = row.imported_by == user.id
    if is_self_review and payload.review_status in ACCEPTED_STATUSES and user.system_role != "ADMIN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Self-approval is not permitted; another reviewer or project owner must accept this observation.",
        )

    notes = payload.review_notes.strip() if payload.review_notes and payload.review_notes.strip() else None
    if is_self_review and user.system_role == "ADMIN":
        prefix = "[ADMIN_SELF_REVIEW_OVERRIDE]"
        notes = f"{prefix} {notes}" if notes else prefix

    row.review_status = payload.review_status
    row.review_notes = notes
    row.reviewed_by = user.id
    row.reviewed_at = utc_now()
    db.add(row)
    db.commit()
    db.refresh(row)
    return _to_record(row)


def summarize_field_validation_eligibility(
    db: DBSession,
    *,
    project_id: str,
    user: User,
    satellite_acquired_date: date | None = None,
    max_temporal_mismatch_days: int = 180,
) -> FieldValidationEligibilitySummary:
    """Summarize whether reviewed field references exist for future local validation."""
    _get_project_and_role(db, project_id, user)
    rows = list(
        db.scalars(
            select(FieldReferenceObservation).where(
                FieldReferenceObservation.project_id == project_id
            )
        ).all()
    )
    if not rows:
        return FieldValidationEligibilitySummary(
            project_id=project_id,
            status="LOCAL_FIELD_VALIDATION_UNAVAILABLE",
            total_records=0,
            unreviewed_count=0,
            reviewed_eligible_count=0,
            reviewed_excluded_count=0,
            field_visit_count=0,
            desk_interpretation_count=0,
            eligible_for_formal_validation=False,
            exclusion_reasons={},
            note="No field-reference observations imported. Formal local accuracy validation is unavailable.",
        )

    boundary = db.scalar(
        select(ProjectBoundary)
        .where(ProjectBoundary.project_id == project_id)
        .order_by(ProjectBoundary.version.desc())
        .limit(1)
    )
    aoi_geom = shape(json.loads(boundary.geometry_geojson)) if boundary else None

    unrev = sum(1 for r in rows if r.review_status == "UNREVIEWED")
    rev_excl = sum(1 for r in rows if r.review_status in REJECTED_STATUSES)
    field_visits = sum(1 for r in rows if r.observation_method in FIELD_VISIT_METHODS)
    desk_interp = sum(1 for r in rows if r.observation_method in DESK_METHODS)

    reasons: Counter[str] = Counter()
    eligible_cnt = 0
    for r in rows:
        if r.review_status == "UNREVIEWED":
            reasons["UNREVIEWED"] += 1
            continue
        if r.review_status in REJECTED_STATUSES:
            reasons["REVIEW_REJECTED"] += 1
            continue
        if aoi_geom is not None and not aoi_geom.covers(Point(r.longitude, r.latitude)):
            reasons["OUTSIDE_BOUNDARY"] += 1
            continue
        if satellite_acquired_date is not None:
            if abs((r.observation_date - satellite_acquired_date).days) > max_temporal_mismatch_days:
                reasons["TEMPORAL_MISMATCH"] += 1
                continue
        eligible_cnt += 1

    if eligible_cnt == 0:
        stat = "FIELD_REFERENCES_PENDING_REVIEW" if unrev > 0 else "LOCAL_FIELD_VALIDATION_UNAVAILABLE"
        note = (
            f"{len(rows)} field-reference record(s) stored ({unrev} unreviewed), "
            "but 0 meet reviewed spatial/temporal eligibility criteria for local validation."
        )
    else:
        stat = "EXPLORATORY_FIELD_REFERENCES_AVAILABLE"
        note = (
            f"{eligible_cnt} reviewed field-reference observation(s) pass spatial/temporal checks. "
            "Confirm statistical independence and sample size before claiming formal accuracy."
        )

    return FieldValidationEligibilitySummary(
        project_id=project_id,
        status=stat,
        total_records=len(rows),
        unreviewed_count=unrev,
        reviewed_eligible_count=eligible_cnt,
        reviewed_excluded_count=rev_excl,
        field_visit_count=field_visits,
        desk_interpretation_count=desk_interp,
        eligible_for_formal_validation=False,
        exclusion_reasons=dict(reasons),
        note=note,
    )


def _compute_point_confusion(pairs: list[tuple[str, str]]) -> dict[str, Any]:
    """Binary mangrove vs non-mangrove confusion matrix from (observed_class, predicted_class) pairs."""
    tp = fp = fn = tn = 0
    for obs_cls, pred_cls in pairs:
        o_m = obs_cls == "mangrove"
        p_m = pred_cls == "mangrove"
        if p_m and o_m:
            tp += 1
        elif p_m and not o_m:
            fp += 1
        elif not p_m and o_m:
            fn += 1
        else:
            tn += 1
    total = tp + fp + fn + tn
    union = tp + fp + fn
    return {
        "n_samples": total,
        "true_positive": tp,
        "false_positive": fp,
        "false_negative": fn,
        "true_negative": tn,
        "iou": round(tp / union, 4) if union > 0 else None,
        "dice_f1": round((2 * tp) / (2 * tp + fp + fn), 4) if (2 * tp + fp + fn) > 0 else None,
        "precision": round(tp / (tp + fp), 4) if (tp + fp) > 0 else None,
        "recall": round(tp / (tp + fn), 4) if (tp + fn) > 0 else None,
        "overall_agreement": round((tp + tn) / total, 4) if total > 0 else None,
        "sufficient_for_formal_accuracy": total >= 30,
    }


def evaluate_field_references_against_run(
    db: DBSession,
    *,
    project_id: str,
    run_id: str,
    user: User,
    settings: Settings,
    max_temporal_mismatch_days: int = 180,
    max_sample_distance_m: float = 100.0,
) -> FieldReferenceEvaluationResult:
    """Compare eligible accepted field references against a completed run's 10 m U-Net raster."""
    _get_project_and_role(db, project_id, user)
    run = db.scalar(
        select(MonitoringRun).where(MonitoringRun.id == run_id, MonitoringRun.project_id == project_id)
    )
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Monitoring run not found.")
    if run.status != "COMPLETED" or not run.run_relpath:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Monitoring run has no completed outputs.")

    run_dir = (settings.storage_root / run.run_relpath).resolve()
    class_tif = run_dir / "derived" / "model_habitat_class.tif"
    if not class_tif.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No model_habitat_class.tif raster is available for this monitoring run.",
        )

    rows = list(
        db.scalars(
            select(FieldReferenceObservation)
            .where(FieldReferenceObservation.project_id == project_id)
            .order_by(FieldReferenceObservation.created_at.asc())
        ).all()
    )
    if not rows:
        return FieldReferenceEvaluationResult(
            project_id=project_id,
            monitoring_run_id=run_id,
            status="LOCAL_FIELD_VALIDATION_UNAVAILABLE",
            max_temporal_mismatch_days=max_temporal_mismatch_days,
            max_sample_distance_m=max_sample_distance_m,
            total_observations=0,
            eligible_field_visit_count=0,
            eligible_desk_interpretation_count=0,
            excluded_count=0,
            exclusion_reasons={},
            warnings=["No field-reference observations exist for this project."],
            note="LOCAL_FIELD_VALIDATION_UNAVAILABLE: Import and review genuine field visits before evaluating.",
        )

    boundary = db.scalar(
        select(ProjectBoundary)
        .where(ProjectBoundary.project_id == project_id)
        .order_by(ProjectBoundary.version.desc())
        .limit(1)
    )
    aoi_geom = shape(json.loads(boundary.geometry_geojson)) if boundary else None
    sat_date = run.t2_acquired_at.date() if run.t2_acquired_at else None

    # Load optional sample_plan.geojson for distance check on linked sample_id
    sample_coords: dict[str, tuple[float, float]] = {}
    sample_plan_path = run_dir / "derived" / "sample_plan.geojson"
    if sample_plan_path.exists():
        try:
            sp = json.loads(sample_plan_path.read_text(encoding="utf-8"))
            for feat in sp.get("features", []):
                sid = (feat.get("properties") or {}).get("sample_id")
                coords = (feat.get("geometry") or {}).get("coordinates")
                if sid and isinstance(coords, list) and len(coords) >= 2:
                    sample_coords[str(sid)] = (float(coords[0]), float(coords[1]))
        except Exception:
            pass

    reasons: Counter[str] = Counter()
    class_counts: Counter[str] = Counter()
    field_pairs: list[tuple[str, str]] = []
    desk_pairs: list[tuple[str, str]] = []
    sampled_records: list[dict[str, Any]] = []
    excluded_count = 0

    with rasterio.open(class_tif) as src:
        raster_crs_str = str(src.crs)
        res_m = int(round(abs(src.transform.a)))
        arr = src.read(1)
        to_raster = Transformer.from_crs("EPSG:4326", src.crs, always_xy=True)

        for obs in rows:
            excl_reason: str | None = None
            sample_dist_m: float | None = None
            temporal_delta_days: int | None = (
                abs((obs.observation_date - sat_date).days) if sat_date is not None else None
            )

            if obs.review_status == "UNREVIEWED":
                excl_reason = "UNREVIEWED"
            elif obs.review_status in REJECTED_STATUSES:
                excl_reason = "REVIEW_REJECTED"
            elif obs.monitoring_run_id and obs.monitoring_run_id != run_id:
                excl_reason = "INCOMPATIBLE_MONITORING_RUN"
            elif aoi_geom is not None and not aoi_geom.covers(Point(obs.longitude, obs.latitude)):
                excl_reason = "OUTSIDE_BOUNDARY"
            elif temporal_delta_days is not None and temporal_delta_days > max_temporal_mismatch_days:
                excl_reason = "TEMPORAL_MISMATCH"
            elif obs.sample_id and obs.sample_id in sample_coords:
                slon, slat = sample_coords[obs.sample_id]
                _, _, dist_m = WGS84_GEOD.inv(obs.longitude, obs.latitude, slon, slat)
                sample_dist_m = round(float(dist_m), 2)
                if sample_dist_m > max_sample_distance_m:
                    excl_reason = "EXCEEDS_SAMPLE_TARGET_DISTANCE"

            pred_key: str | None = None
            pred_id: int | None = None
            if excl_reason is None:
                rx, ry = to_raster.transform(obs.longitude, obs.latitude)
                r_idx, c_idx = src.index(rx, ry)
                if not (0 <= r_idx < arr.shape[0] and 0 <= c_idx < arr.shape[1]):
                    excl_reason = "OUTSIDE_RASTER_EXTENT"
                else:
                    val = int(arr[r_idx, c_idx])
                    if val == IGNORE_INDEX:
                        excl_reason = "RASTER_NODATA"
                    else:
                        pred_id = val
                        pred_key = ID_TO_KEY.get(val, f"class_{val}")

            if excl_reason is not None:
                excluded_count += 1
                reasons[excl_reason] += 1
                sampled_records.append(
                    {
                        "observation_id": obs.observation_id,
                        "observation_method": obs.observation_method,
                        "review_status": obs.review_status,
                        "observed_habitat_class": obs.observed_habitat_class,
                        "predicted_habitat_class": None,
                        "positional_accuracy_m": obs.positional_accuracy_m,
                        "temporal_mismatch_days": temporal_delta_days,
                        "distance_to_sample_m": sample_dist_m,
                        "eligible": False,
                        "exclusion_reason": excl_reason,
                    }
                )
                continue

            assert pred_key is not None
            class_counts[obs.observed_habitat_class] += 1
            if obs.observation_method in FIELD_VISIT_METHODS:
                field_pairs.append((obs.observed_habitat_class, pred_key))
            else:
                desk_pairs.append((obs.observed_habitat_class, pred_key))

            sampled_records.append(
                {
                    "observation_id": obs.observation_id,
                    "observation_method": obs.observation_method,
                    "review_status": obs.review_status,
                    "observed_habitat_class": obs.observed_habitat_class,
                    "predicted_habitat_class": pred_key,
                    "predicted_class_id": pred_id,
                    "positional_accuracy_m": obs.positional_accuracy_m,
                    "temporal_mismatch_days": temporal_delta_days,
                    "distance_to_sample_m": sample_dist_m,
                    "eligible": True,
                    "exclusion_reason": None,
                }
            )

    warnings: list[str] = []
    if len(field_pairs) == 0:
        eval_status = "LOCAL_FIELD_VALIDATION_UNAVAILABLE"
        note = (
            "No accepted physical field-visit observations passed eligibility checks. "
            "Desk interpretations are reported separately and never presented as ground-truth field accuracy."
        )
        warnings.append("Zero eligible FIELD_VISIT observations available for local validation.")
    else:
        eval_status = "EXPLORATORY_FIELD_EVALUATION_COMPLETED"
        note = (
            f"Evaluated {len(field_pairs)} accepted field-visit record(s) against 10 m U-Net predictions. "
            "Field-visit metrics are kept strictly separate from GMW agreement and desk interpretations."
        )
        if len(field_pairs) < 30:
            warnings.append(
                f"Small sample size (n={len(field_pairs)} < 30): do not report formal statistical accuracy."
            )

    if any(r.positional_accuracy_m is None for r in rows):
        warnings.append(
            "One or more observations have unknown positional_accuracy_m (preserved as null, never invented)."
        )

    return FieldReferenceEvaluationResult(
        project_id=project_id,
        monitoring_run_id=run_id,
        status=eval_status,
        raster_crs=raster_crs_str,
        raster_resolution_m=res_m,
        max_temporal_mismatch_days=max_temporal_mismatch_days,
        max_sample_distance_m=max_sample_distance_m,
        total_observations=len(rows),
        eligible_field_visit_count=len(field_pairs),
        eligible_desk_interpretation_count=len(desk_pairs),
        excluded_count=excluded_count,
        exclusion_reasons=dict(reasons),
        class_sample_counts=dict(class_counts),
        field_visit_confusion_matrix=_compute_point_confusion(field_pairs) if field_pairs else None,
        desk_interpretation_confusion_matrix=_compute_point_confusion(desk_pairs) if desk_pairs else None,
        sampled_records=sampled_records,
        warnings=warnings,
        note=note,
    )
