"""Orchestration service for EcoWatch STAC discovery, processing runs, layers, and integrity checks."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session as DBSession

from app.core.config import Settings
from app.core.security import utc_now
from app.models.boundary import ProjectBoundary
from app.models.monitoring_run import MonitoringRun
from app.models.reference_layer import ReferenceLayer
from app.models.user import User
from app.schemas.ecowatch import (
    ManifestVerificationResponse,
    MonitoringRunCreateRequest,
    MonitoringRunDetail,
    MonitoringRunSummary,
    ReferenceLayerRecord,
    StacAcquisition,
    StacSearchRequest,
    StacSearchResponse,
)
from app.services.ecowatch.acquisition_service import acquire_clipped_bands
from app.services.ecowatch.change_service import compute_temporal_change
from app.services.ecowatch.indices_service import compute_epoch_indicators
from app.services.ecowatch.inference_service import (
    evaluate_model_feasibility,
    run_real_site_unet_inference,
)
from app.services.ecowatch.manifest_service import (
    build_and_write_manifest,
    collect_software_versions,
    verify_run_manifest,
)
from app.services.ecowatch.model_input_service import (
    DefaultModelInputProvider,
    ModelInputProvider,
)
from app.services.ecowatch.preprocessing_service import (
    SCL_MASK_DESCRIPTION,
    build_common_analysis_grid,
    preprocess_epoch,
)
from app.services.ecowatch.reference_service import (
    GMW_DATASET_NAME,
    GMW_DOI,
    GMW_LICENSE,
    GMW_PUBLISHER,
    GMW_RELEASE,
    GMW_SOURCE_CRS,
    GMW_SOURCE_RESOLUTION_M,
    GMW_SOURCE_URL,
    GmwReferenceProvider,
    ZenodoGmwProvider,
    align_and_compare_gmw_years,
)
from app.services.ecowatch.report_service import build_ecowatch_pdf_report
from app.services.ecowatch.stac_service import (
    StacProvider,
    get_stac_provider,
    parse_boundary_geometry,
)
from app.services.ecowatch.stratification_service import compute_mangrove_stratified_analysis
from app.services.project_service import _get_project_and_role

ALLOWED_LAYER_FILES: dict[str, dict[str, str]] = {
    "t1_truecolor": {"filename": "derived/t1_truecolor.png", "tif": "", "label": "t1 True Color", "provenance": "OBSERVED", "grid": "20m"},
    "t2_truecolor": {"filename": "derived/t2_truecolor.png", "tif": "", "label": "t2 True Color", "provenance": "OBSERVED", "grid": "20m"},
    "t1_valid_mask": {"filename": "derived/t1_valid_mask.png", "tif": "derived/t1_valid_mask.tif", "label": "t1 Valid Mask", "provenance": "DERIVED", "grid": "20m"},
    "t2_valid_mask": {"filename": "derived/t2_valid_mask.png", "tif": "derived/t2_valid_mask.tif", "label": "t2 Valid Mask", "provenance": "DERIVED", "grid": "20m"},
    "t1_ndvi": {"filename": "derived/t1_ndvi.png", "tif": "derived/t1_ndvi.tif", "label": "t1 NDVI", "provenance": "DERIVED", "grid": "20m"},
    "t2_ndvi": {"filename": "derived/t2_ndvi.png", "tif": "derived/t2_ndvi.tif", "label": "t2 NDVI", "provenance": "DERIVED", "grid": "20m"},
    "t1_ndmi": {"filename": "derived/t1_ndmi.png", "tif": "derived/t1_ndmi.tif", "label": "t1 NDMI", "provenance": "DERIVED", "grid": "20m"},
    "t2_ndmi": {"filename": "derived/t2_ndmi.png", "tif": "derived/t2_ndmi.tif", "label": "t2 NDMI", "provenance": "DERIVED", "grid": "20m"},
    "change_ndvi": {"filename": "derived/change_ndvi.png", "tif": "derived/change_ndvi.tif", "label": "ΔNDVI (t2 - t1)", "provenance": "DERIVED", "grid": "20m"},
    "change_ndmi": {"filename": "derived/change_ndmi.png", "tif": "derived/change_ndmi.tif", "label": "ΔNDMI (t2 - t1)", "provenance": "DERIVED", "grid": "20m"},
    "reference_gmw_2023": {"filename": "reference/derived/gmw_2023.png", "tif": "reference/derived/gmw_2023_30m.tif", "label": "GMW 2023 Extent (30m)", "provenance": "REFERENCE_PRODUCT", "grid": "30m"},
    "reference_gmw_2025": {"filename": "reference/derived/gmw_2025.png", "tif": "reference/derived/gmw_2025_30m.tif", "label": "GMW 2025 Extent (30m)", "provenance": "REFERENCE_PRODUCT", "grid": "30m"},
    "reference_gmw_persistent": {"filename": "reference/derived/gmw_persistent.png", "tif": "reference/derived/gmw_transition_30m.tif", "label": "Persistent Mangrove (2023∩2025)", "provenance": "REFERENCE_PRODUCT", "grid": "30m"},
    "reference_gmw_gain": {"filename": "reference/derived/gmw_gain.png", "tif": "reference/derived/gmw_transition_30m.tif", "label": "GMW Mapped Gain (2025 only)", "provenance": "REFERENCE_PRODUCT", "grid": "30m"},
    "reference_gmw_loss": {"filename": "reference/derived/gmw_loss.png", "tif": "reference/derived/gmw_transition_30m.tif", "label": "GMW Mapped Loss (2023 only)", "provenance": "REFERENCE_PRODUCT", "grid": "30m"},
    "mangrove_t1_ndvi": {"filename": "derived/mangrove_t1_ndvi.png", "tif": "derived/mangrove_t1_ndvi_30m.tif", "label": "Mangrove t1 NDVI (30m)", "provenance": "DERIVED", "grid": "30m"},
    "mangrove_t2_ndvi": {"filename": "derived/mangrove_t2_ndvi.png", "tif": "derived/mangrove_t2_ndvi_30m.tif", "label": "Mangrove t2 NDVI (30m)", "provenance": "DERIVED", "grid": "30m"},
    "mangrove_t1_ndmi": {"filename": "derived/mangrove_t1_ndmi.png", "tif": "derived/mangrove_t1_ndmi_30m.tif", "label": "Mangrove t1 NDMI (30m)", "provenance": "DERIVED", "grid": "30m"},
    "mangrove_t2_ndmi": {"filename": "derived/mangrove_t2_ndmi.png", "tif": "derived/mangrove_t2_ndmi_30m.tif", "label": "Mangrove t2 NDMI (30m)", "provenance": "DERIVED", "grid": "30m"},
    "model_habitat_class": {"filename": "derived/model_habitat_class.png", "tif": "derived/model_habitat_class.tif", "label": "Exploratory U-Net Habitat (10m)", "provenance": "MODEL_DERIVED", "grid": "10m"},
    "model_confidence": {"filename": "derived/model_confidence.png", "tif": "derived/model_confidence.tif", "label": "U-Net Top-Class Confidence (10m)", "provenance": "MODEL_DERIVED", "grid": "10m"},
    "model_disagreement": {"filename": "derived/model_disagreement.png", "tif": "derived/model_disagreement_30m.tif", "label": "U-Net vs GMW Disagreement (30m)", "provenance": "MODEL_DERIVED", "grid": "30m"},
}


def get_gmw_provider(settings: Settings) -> GmwReferenceProvider:
    """Default GMW v4.1.12 reference provider factory."""
    return ZenodoGmwProvider(settings.gmw_reference_root, record_url=settings.bcs_gmw_record_url)


def get_model_input_provider(settings: Settings) -> ModelInputProvider:
    """Default 25-feature U-Net input acquisition provider factory."""
    return DefaultModelInputProvider(settings)

DEFAULT_WARNINGS = [
    "Tidal stage at satellite overpass (~05:44 UTC) can alter apparent vegetation/mudflat water exposure along intertidal fringes.",
    "Analysis uses a common 20 m grid matching Sentinel-2 SWIR B11 and SCL resolution; narrow creek fringes <20 m exhibit mixed pixels.",
    "Accepted observations use Sentinel-2 SCL classes {4 Vegetation, 5 Non-vegetated, 6 Water}; this is SCL-valid coverage, not guaranteed cloud-free proof.",
    "Spectral indices (NDVI/NDMI) and temporal deltas reflect spectral condition only — not verified mangrove extent, restoration, or carbon stock.",
    "Seasonal and atmospheric differences between acquisition dates may confound small index deltas even when scene cloud cover is low.",
]


def _get_current_boundary_row(db: DBSession, project_id: str) -> ProjectBoundary:
    row = db.scalar(
        select(ProjectBoundary)
        .where(ProjectBoundary.project_id == project_id)
        .order_by(ProjectBoundary.version.desc())
        .limit(1)
    )
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Upload a project GeoJSON boundary before running EcoWatch acquisition or analysis.",
        )
    return row


def _resolve_safe_storage_path(storage_root: Path, relpath: str) -> Path:
    root = storage_root.resolve()
    candidate = (root / relpath).resolve()
    if root not in candidate.parents and candidate != root:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid artifact reference.")
    return candidate


def _to_run_summary(row: MonitoringRun) -> MonitoringRunSummary:
    return MonitoringRunSummary(
        id=row.id,
        project_id=row.project_id,
        boundary_version=row.boundary_version,
        status=row.status,
        provider=row.provider,
        stac_collection=row.stac_collection,
        t1_item_id=row.t1_item_id,
        t2_item_id=row.t2_item_id,
        t1_acquired_at=row.t1_acquired_at,
        t2_acquired_at=row.t2_acquired_at,
        analysis_crs=row.analysis_crs,
        output_resolution_m=row.output_resolution_m,
        model_status=row.model_status,
        manifest_sha256=row.manifest_sha256,
        created_at=row.created_at,
        completed_at=row.completed_at,
    )


def _to_run_detail(
    row: MonitoringRun,
    settings: Settings,
    ref_rows: list[ReferenceLayer] | None = None,
) -> MonitoringRunDetail:
    results = json.loads(row.results_json) if row.results_json else None
    available_layers: list[dict[str, Any]] = []
    if row.run_relpath and row.status == "COMPLETED":
        run_dir = _resolve_safe_storage_path(settings.storage_root, row.run_relpath)
        for key, meta in ALLOWED_LAYER_FILES.items():
            png_path = run_dir / meta["filename"]
            if png_path.exists():
                available_layers.append(
                    {
                        "key": key,
                        "label": meta["label"],
                        "provenance_class": meta["provenance"],
                        "grid_resolution": meta.get("grid", "20m"),
                        "has_geotiff": bool(meta["tif"] and (run_dir / meta["tif"]).exists()),
                    }
                )

    reference_layers = [
        ReferenceLayerRecord(
            id=ref.id,
            provenance_class="REFERENCE_PRODUCT",
            dataset_name=ref.dataset_name,
            dataset_release=ref.dataset_release,
            publisher=ref.publisher,
            doi=ref.doi,
            source_url=ref.source_url,
            reference_year=ref.reference_year,
            original_resolution_m=ref.original_resolution_m,
            original_crs=ref.original_crs,
            local_analysis_crs=ref.local_analysis_crs,
            local_resolution_m=ref.local_resolution_m,
            source_file_identifier=ref.source_file_identifier,
            checksum_sha256=ref.checksum_sha256,
            license=ref.license,
            status=ref.status,
            processing_operations=json.loads(ref.processing_operations_json)
            if ref.processing_operations_json
            else [],
            warnings=json.loads(ref.warnings_json) if ref.warnings_json else [],
            spatial_summary=json.loads(ref.spatial_summary_json)
            if ref.spatial_summary_json
            else {},
            retrieved_at=ref.retrieved_at,
        )
        for ref in (ref_rows or [])
    ]

    return MonitoringRunDetail(
        **_to_run_summary(row).model_dump(),
        boundary_id=row.boundary_id,
        created_by=row.created_by,
        max_cloud_cover=row.max_cloud_cover,
        cloud_mask_method=row.cloud_mask_method,
        t1_metadata=json.loads(row.t1_metadata_json) if row.t1_metadata_json else None,
        t2_metadata=json.loads(row.t2_metadata_json) if row.t2_metadata_json else None,
        results=results,
        model_info=json.loads(row.model_info_json) if row.model_info_json else None,
        warnings=json.loads(row.warnings_json) if row.warnings_json else [],
        software_versions=json.loads(row.software_versions_json) if row.software_versions_json else {},
        available_layers=available_layers,
        reference_layers=reference_layers,
        report_available=bool(row.report_relpath and _resolve_safe_storage_path(settings.storage_root, row.report_relpath).exists()),
        manifest_available=bool(row.manifest_relpath and _resolve_safe_storage_path(settings.storage_root, row.manifest_relpath).exists()),
        error_message=row.error_message,
        started_at=row.started_at,
    )


def search_project_acquisitions(
    db: DBSession,
    project_id: str,
    user: User,
    payload: StacSearchRequest,
    settings: Settings,
    provider: StacProvider | None = None,
) -> StacSearchResponse:
    """Search Sentinel-2 L2A scenes intersecting the project's current boundary."""
    _get_project_and_role(db, project_id, user)
    boundary = _get_current_boundary_row(db, project_id)
    boundary_geom = parse_boundary_geometry(boundary.geometry_geojson)

    active_provider = provider or get_stac_provider(settings)
    items = active_provider.search_acquisitions(
        boundary_geojson=boundary_geom,
        start_date=payload.start_date,
        end_date=payload.end_date,
        max_cloud_cover=payload.max_cloud_cover,
        collection=payload.collection,
        limit=payload.limit,
    )
    return StacSearchResponse(
        project_id=project_id,
        boundary_version=boundary.version,
        provider=active_provider.provider_name,
        collection=payload.collection,
        total_found=len(items),
        items=[it.sanitized for it in items],
    )


def get_project_acquisition_detail(
    db: DBSession,
    project_id: str,
    item_id: str,
    collection: str,
    user: User,
    settings: Settings,
    provider: StacProvider | None = None,
) -> StacAcquisition:
    """Retrieve sanitized metadata for a single STAC acquisition."""
    _get_project_and_role(db, project_id, user)
    boundary = _get_current_boundary_row(db, project_id)
    boundary_geom = parse_boundary_geometry(boundary.geometry_geojson)

    active_provider = provider or get_stac_provider(settings)
    item = active_provider.get_acquisition_by_id(item_id, boundary_geom, collection)
    return item.sanitized


def start_and_execute_run(
    db: DBSession,
    project_id: str,
    user: User,
    payload: MonitoringRunCreateRequest,
    settings: Settings,
    provider: StacProvider | None = None,
    gmw_provider: GmwReferenceProvider | None = None,
    model_input_provider: ModelInputProvider | None = None,
) -> MonitoringRunDetail:
    """Create a persistent MonitoringRun and execute bounded two-date Sentinel-2 processing."""
    project, role = _get_project_and_role(db, project_id, user)
    if role not in ("ADMIN", "OWNER", "FIELD_RESEARCHER"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only project owners, field researchers, or administrators can initiate monitoring runs.",
        )

    boundary = _get_current_boundary_row(db, project_id)
    if boundary.calculated_area_ha > settings.bcs_max_ecowatch_aoi_ha:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=(
                f"Project boundary ({boundary.calculated_area_ha:,.1f} ha) exceeds the EcoWatch V1 "
                f"processing limit ({settings.bcs_max_ecowatch_aoi_ha:,.0f} ha)."
            ),
        )

    active_dup = db.scalar(
        select(MonitoringRun).where(
            MonitoringRun.project_id == project_id,
            MonitoringRun.boundary_version == boundary.version,
            MonitoringRun.t1_item_id == payload.t1_item_id.strip(),
            MonitoringRun.t2_item_id == payload.t2_item_id.strip(),
            MonitoringRun.status.in_(("PENDING", "RUNNING")),
        )
    )
    if active_dup is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An identical EcoWatch monitoring run is already in progress.",
        )

    active_provider = provider or get_stac_provider(settings)
    boundary_geom = parse_boundary_geometry(boundary.geometry_geojson)

    # Validate both STAC acquisitions before creating run artifacts
    acq_t1 = active_provider.get_acquisition_by_id(payload.t1_item_id.strip(), boundary_geom, payload.collection)
    acq_t2 = active_provider.get_acquisition_by_id(payload.t2_item_id.strip(), boundary_geom, payload.collection)

    for label, acq in (("t1", acq_t1), ("t2", acq_t2)):
        if not acq.sanitized.usable_for_ecowatch:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=(
                    f"Acquisition {label} ({acq.sanitized.item_id}) is not usable: "
                    f"overlap={acq.sanitized.aoi_overlap_pct}%, missing={acq.sanitized.missing_required_bands}."
                ),
            )

    if acq_t1.sanitized.acquired_at and acq_t2.sanitized.acquired_at:
        if acq_t2.sanitized.acquired_at < acq_t1.sanitized.acquired_at:
            acq_t1, acq_t2 = acq_t2, acq_t1

    software_versions = collect_software_versions()
    run = MonitoringRun(
        project_id=project_id,
        boundary_id=boundary.id,
        boundary_version=boundary.version,
        created_by=user.id,
        status="RUNNING",
        provider=active_provider.provider_name,
        stac_collection=payload.collection,
        t1_item_id=acq_t1.sanitized.item_id,
        t2_item_id=acq_t2.sanitized.item_id,
        t1_acquired_at=acq_t1.sanitized.acquired_at,
        t2_acquired_at=acq_t2.sanitized.acquired_at,
        max_cloud_cover=payload.max_cloud_cover,
        output_resolution_m=settings.bcs_ecowatch_resolution_m,
        cloud_mask_method=SCL_MASK_DESCRIPTION,
        t1_metadata_json=acq_t1.sanitized.model_dump_json(),
        t2_metadata_json=acq_t2.sanitized.model_dump_json(),
        software_versions_json=json.dumps(software_versions, sort_keys=True),
        started_at=utc_now(),
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    run_relpath = f"ecowatch/{project_id}/{run.id}"
    run_dir = _resolve_safe_storage_path(settings.storage_root, run_relpath)
    raw_dir = run_dir / "raw"
    derived_dir = run_dir / "derived"
    run_dir.mkdir(parents=True, exist_ok=True)
    run.run_relpath = run_relpath

    try:
        t1_bands = acquire_clipped_bands(acq_t1, boundary_geom, raw_dir, settings.storage_root, "t1")
        t2_bands = acquire_clipped_bands(acq_t2, boundary_geom, raw_dir, settings.storage_root, "t2")

        grid = build_common_analysis_grid(boundary_geom, resolution_m=settings.bcs_ecowatch_resolution_m)
        epoch_t1 = preprocess_epoch("t1", t1_bands, grid, derived_dir)
        epoch_t2 = preprocess_epoch("t2", t2_bands, grid, derived_dir)

        ind_t1 = compute_epoch_indicators(epoch_t1, grid, derived_dir)
        ind_t2 = compute_epoch_indicators(epoch_t2, grid, derived_dir)
        change_res = compute_temporal_change(epoch_t1, epoch_t2, ind_t1, ind_t2, grid, derived_dir)

        if epoch_t1.aoi_valid_fraction == 0.0 or epoch_t2.aoi_valid_fraction == 0.0:
            raise ValueError("Zero SCL-valid pixels ({4, 5, 6}) remain inside the AOI after masking.")

        # Compute WGS84 bounds for MapLibre image overlay alignment
        from rasterio.transform import array_bounds
        from rasterio.warp import transform_bounds

        west, south, east, north = transform_bounds(
            f"EPSG:{grid.crs_epsg}",
            "EPSG:4326",
            *array_bounds(grid.height, grid.width, grid.transform),
        )
        overlay_coordinates = [
            [round(float(west), 6), round(float(north), 6)],
            [round(float(east), 6), round(float(north), 6)],
            [round(float(east), 6), round(float(south), 6)],
            [round(float(west), 6), round(float(south), 6)],
        ]

        warnings = list(DEFAULT_WARNINGS)
        if change_res.summary["compared_aoi_fraction"] < 0.7:
            warnings.append(
                f"Low temporal intersection coverage ({change_res.summary['compared_aoi_fraction'] * 100:.1f}% of AOI)."
            )

        results_summary: dict[str, Any] = {
            "analysis_crs": grid.crs_str,
            "output_resolution_m": grid.resolution_m,
            "grid_dimensions": {"width": grid.width, "height": grid.height},
            "overlay_coordinates": overlay_coordinates,
            "t1": ind_t1.summary,
            "t2": ind_t2.summary,
            "change": change_res.summary,
        }

        layer_paths: dict[str, Path] = {
            "t1_ndvi": ind_t1.ndvi_png_path,
            "t2_ndvi": ind_t2.ndvi_png_path,
            "change_ndvi": change_res.d_ndvi_png_path,
        }
        if epoch_t1.truecolor_png_path:
            layer_paths["t1_truecolor"] = epoch_t1.truecolor_png_path
        if epoch_t2.truecolor_png_path:
            layer_paths["t2_truecolor"] = epoch_t2.truecolor_png_path

        derived_files: list[tuple[Path, str, str]] = [
            (ind_t1.ndvi_tif_path, "DERIVED", "t1 NDVI float32 GeoTIFF"),
            (ind_t1.ndmi_tif_path, "DERIVED", "t1 NDMI float32 GeoTIFF"),
            (ind_t2.ndvi_tif_path, "DERIVED", "t2 NDVI float32 GeoTIFF"),
            (ind_t2.ndmi_tif_path, "DERIVED", "t2 NDMI float32 GeoTIFF"),
            (change_res.d_ndvi_tif_path, "DERIVED", "Temporal ΔNDVI float32 GeoTIFF"),
            (change_res.d_ndmi_tif_path, "DERIVED", "Temporal ΔNDMI float32 GeoTIFF"),
            (ind_t1.ndvi_png_path, "DERIVED", "t1 NDVI Mercator RGBA overlay"),
            (ind_t1.ndmi_png_path, "DERIVED", "t1 NDMI Mercator RGBA overlay"),
            (ind_t2.ndvi_png_path, "DERIVED", "t2 NDVI Mercator RGBA overlay"),
            (ind_t2.ndmi_png_path, "DERIVED", "t2 NDMI Mercator RGBA overlay"),
            (change_res.d_ndvi_png_path, "DERIVED", "ΔNDVI Mercator RGBA overlay"),
            (change_res.d_ndmi_png_path, "DERIVED", "ΔNDMI Mercator RGBA overlay"),
            (epoch_t1.valid_mask_png_path, "DERIVED", "t1 SCL valid-mask overlay"),
            (epoch_t2.valid_mask_png_path, "DERIVED", "t2 SCL valid-mask overlay"),
            (derived_dir / "t1_valid_mask.tif", "DERIVED", "t1 SCL valid-mask GeoTIFF"),
            (derived_dir / "t2_valid_mask.tif", "DERIVED", "t2 SCL valid-mask GeoTIFF"),
        ]
        if epoch_t1.truecolor_png_path:
            derived_files.append((epoch_t1.truecolor_png_path, "OBSERVED", "t1 scaled true-color overlay"))
        if epoch_t2.truecolor_png_path:
            derived_files.append((epoch_t2.truecolor_png_path, "OBSERVED", "t2 scaled true-color overlay"))

        t1_meta_dict = json.loads(run.t1_metadata_json or "{}")
        t2_meta_dict = json.loads(run.t2_metadata_json or "{}")

        # GMW v4.1.12 Reference Integration & 30m Mangrove-Stratified Spectral Analysis
        active_gmw_provider = gmw_provider or get_gmw_provider(settings)
        year_t1 = acq_t1.sanitized.acquired_at.year if acq_t1.sanitized.acquired_at else 2023
        year_t2 = acq_t2.sanitized.acquired_at.year if acq_t2.sanitized.acquired_at else 2025
        ref_raw_dir = run_dir / "reference" / "raw"
        ref_derived_dir = run_dir / "reference" / "derived"

        gmw_cmp = align_and_compare_gmw_years(
            boundary_geojson=boundary_geom,
            provider=active_gmw_provider,
            ref_raw_dir=ref_raw_dir,
            ref_derived_dir=ref_derived_dir,
            year_t1=year_t1,
            year_t2=year_t2,
            comparison_resolution_m=settings.bcs_reference_comparison_resolution_m,
        )

        # Real-Site U-Net 25-feature Readiness & Exploratory Inference on target epoch (t2)
        if settings.bcs_enable_unet_inference:
            active_model_input_provider = model_input_provider or get_model_input_provider(settings)
            model_status, model_info, model_bundle, model_outputs = run_real_site_unet_inference(
                model_path=Path(settings.bcs_model_path),
                acquisition=acq_t2,
                boundary_geojson=boundary_geom,
                run_dir=run_dir,
                derived_dir=derived_dir,
                storage_root=settings.storage_root,
                settings=settings,
                stac_provider=active_provider,
                model_input_provider=active_model_input_provider,
                gmw_comparison=gmw_cmp,
                tag="t2",
            )
            if model_bundle is not None:
                derived_files.extend(model_bundle.input_artifacts)
                warnings.extend(model_bundle.warnings)
            if model_outputs is not None:
                results_summary["model_overlay_coordinates"] = model_info.get("overlay_coordinates")
                layer_paths["model_habitat_class"] = model_outputs.class_png_path
                layer_paths["model_confidence"] = model_outputs.confidence_png_path
                derived_files.extend(
                    [
                        (model_outputs.class_tif_path, "MODEL_DERIVED", "Exploratory U-Net 7-class habitat 10m GeoTIFF"),
                        (model_outputs.class_png_path, "MODEL_DERIVED", "Exploratory U-Net 7-class habitat Mercator overlay"),
                        (model_outputs.confidence_tif_path, "MODEL_DERIVED", "Exploratory U-Net confidence 10m GeoTIFF"),
                        (model_outputs.confidence_png_path, "MODEL_DERIVED", "Exploratory U-Net confidence Mercator overlay"),
                    ]
                )
                if model_outputs.disagreement_tif_path and model_outputs.disagreement_png_path:
                    layer_paths["model_disagreement"] = model_outputs.disagreement_png_path
                    derived_files.extend(
                        [
                            (model_outputs.disagreement_tif_path, "MODEL_DERIVED", "U-Net vs GMW 30m spatial disagreement GeoTIFF"),
                            (model_outputs.disagreement_png_path, "MODEL_DERIVED", "U-Net vs GMW 30m spatial disagreement Mercator overlay"),
                        ]
                    )
                if model_outputs.sample_plan_geojson_path and model_outputs.sample_plan_csv_path:
                    derived_files.extend(
                        [
                            (model_outputs.sample_plan_geojson_path, "DERIVED", "Stratified field-validation sample plan GeoJSON (SAMPLE_TARGET)"),
                            (model_outputs.sample_plan_csv_path, "DERIVED", "Stratified field-validation sample plan CSV (SAMPLE_TARGET)"),
                        ]
                    )
        else:
            model_status, model_info = evaluate_model_feasibility(Path(settings.bcs_model_path))

        ref_rows: list[ReferenceLayer] = []
        reference_manifest_meta: dict[str, Any] | None = None
        if gmw_cmp is not None:
            r_west, r_south, r_east, r_north = transform_bounds(
                f"EPSG:{gmw_cmp.grid_30m.crs_epsg}",
                "EPSG:4326",
                *array_bounds(gmw_cmp.grid_30m.height, gmw_cmp.grid_30m.width, gmw_cmp.grid_30m.transform),
            )
            results_summary["reference_overlay_coordinates"] = [
                [round(float(r_west), 6), round(float(r_north), 6)],
                [round(float(r_east), 6), round(float(r_north), 6)],
                [round(float(r_east), 6), round(float(r_south), 6)],
                [round(float(r_west), 6), round(float(r_south), 6)],
            ]

            strat = compute_mangrove_stratified_analysis(
                t1_bands=t1_bands,
                t2_bands=t2_bands,
                gmw=gmw_cmp,
                derived_dir=derived_dir,
            )
            results_summary["gmw_reference"] = gmw_cmp.summary
            results_summary["mangrove_stratified"] = strat.summary

            layer_paths["gmw_2023"] = gmw_cmp.layer_paths["gmw_2023_png"]
            layer_paths["gmw_2025"] = gmw_cmp.layer_paths["gmw_2025_png"]
            layer_paths["mangrove_t2_ndvi"] = strat.layer_paths["mangrove_t2_ndvi_png"]

            # Add all GMW raw inputs, clipped masks, transitions, and 30m stratified outputs to manifest
            for src_obj in (gmw_cmp.source_t1, gmw_cmp.source_t2):
                if src_obj.clipped_raster_path and src_obj.clipped_raster_path.exists():
                    derived_files.append(
                        (
                            src_obj.clipped_raster_path,
                            "REFERENCE_PRODUCT",
                            f"GMW {GMW_RELEASE} {src_obj.year} clipped ~30m WGS84 raster",
                        )
                    )
                if src_obj.clipped_vector_path and src_obj.clipped_vector_path.exists():
                    derived_files.append(
                        (
                            src_obj.clipped_vector_path,
                            "REFERENCE_PRODUCT",
                            f"GMW {GMW_RELEASE} {src_obj.year} clipped AOI GeoJSON",
                        )
                    )

            for k, desc in (
                ("gmw_2023_tif", f"GMW {year_t1} 30m UTM extent GeoTIFF"),
                ("gmw_2025_tif", f"GMW {year_t2} 30m UTM extent GeoTIFF"),
                ("gmw_transition_tif", "GMW two-date transition 30m UTM GeoTIFF"),
                ("gmw_2023_png", f"GMW {year_t1} extent Mercator overlay"),
                ("gmw_2025_png", f"GMW {year_t2} extent Mercator overlay"),
                ("gmw_persistent_png", "GMW persistent mangrove Mercator overlay"),
                ("gmw_gain_png", "GMW mapped gain Mercator overlay"),
                ("gmw_loss_png", "GMW mapped loss Mercator overlay"),
            ):
                derived_files.append((gmw_cmp.layer_paths[k], "REFERENCE_PRODUCT", desc))

            for k, desc in (
                ("mangrove_t1_ndvi_tif", "Mangrove-stratified t1 NDVI 30m GeoTIFF"),
                ("mangrove_t2_ndvi_tif", "Mangrove-stratified t2 NDVI 30m GeoTIFF"),
                ("mangrove_t1_ndmi_tif", "Mangrove-stratified t1 NDMI 30m GeoTIFF"),
                ("mangrove_t2_ndmi_tif", "Mangrove-stratified t2 NDMI 30m GeoTIFF"),
                ("mangrove_t1_ndvi_png", "Mangrove-stratified t1 NDVI Mercator overlay"),
                ("mangrove_t2_ndvi_png", "Mangrove-stratified t2 NDVI Mercator overlay"),
                ("mangrove_t1_ndmi_png", "Mangrove-stratified t1 NDMI Mercator overlay"),
                ("mangrove_t2_ndmi_png", "Mangrove-stratified t2 NDMI Mercator overlay"),
            ):
                derived_files.append((strat.layer_paths[k], "DERIVED", desc))

            for rec_dict in gmw_cmp.reference_records:
                src_match = gmw_cmp.source_t1 if rec_dict["year"] == year_t1 else gmw_cmp.source_t2
                rel = (
                    src_match.clipped_raster_path.relative_to(settings.storage_root).as_posix()
                    if src_match.clipped_raster_path
                    else None
                )
                ref_row = ReferenceLayer(
                    project_id=project.id,
                    monitoring_run_id=run.id,
                    boundary_id=boundary.id,
                    boundary_version=boundary.version,
                    provenance_class="REFERENCE_PRODUCT",
                    dataset_name=GMW_DATASET_NAME,
                    dataset_release=GMW_RELEASE,
                    publisher=GMW_PUBLISHER,
                    doi=GMW_DOI,
                    source_url=GMW_SOURCE_URL,
                    reference_year=rec_dict["year"],
                    original_resolution_m=GMW_SOURCE_RESOLUTION_M,
                    original_crs=GMW_SOURCE_CRS,
                    local_analysis_crs=gmw_cmp.grid_30m.crs_str,
                    local_resolution_m=gmw_cmp.grid_30m.resolution_m,
                    source_file_identifier=rec_dict["source_file_identifier"],
                    artifact_relpath=rel,
                    checksum_sha256=rec_dict["checksum_sha256"],
                    license=GMW_LICENSE,
                    status="AVAILABLE",
                    processing_operations_json=json.dumps(rec_dict["processing_operations"]),
                    warnings_json=json.dumps(rec_dict["warnings"]),
                    spatial_summary_json=json.dumps(rec_dict["spatial_summary"]),
                    retrieved_at=src_match.retrieved_at,
                )
                db.add(ref_row)
                ref_rows.append(ref_row)

            reference_manifest_meta = {
                "provenance_class": "REFERENCE_PRODUCT",
                "dataset_name": GMW_DATASET_NAME,
                "dataset_release": GMW_RELEASE,
                "publisher": GMW_PUBLISHER,
                "doi": GMW_DOI,
                "source_url": GMW_SOURCE_URL,
                "license": GMW_LICENSE,
                "source_resolution_m": GMW_SOURCE_RESOLUTION_M,
                "original_crs": GMW_SOURCE_CRS,
                "comparison_grid_crs": gmw_cmp.grid_30m.crs_str,
                "comparison_grid_resolution_m": gmw_cmp.grid_30m.resolution_m,
                "alignment_method": strat.summary["resampling_details"],
                "years": [year_t1, year_t2],
                "records": gmw_cmp.reference_records,
            }
        else:
            results_summary["gmw_reference"] = {
                "provenance_class": "REFERENCE_PRODUCT",
                "status": "UNAVAILABLE",
                "dataset_name": GMW_DATASET_NAME,
                "dataset_release": GMW_RELEASE,
                "doi": GMW_DOI,
                "reason": "GMW v4.1.12 data unavailable or project AOI falls outside global GMW tile extent.",
            }

        # Write preliminary manifest first to compute stable manifest fingerprint for the PDF footer
        manifest_path, manifest_sha, _ = build_and_write_manifest(
            run_id=run.id,
            project_id=project.id,
            project_name=project.name,
            boundary_id=boundary.id,
            boundary_version=boundary.version,
            boundary_geojson_str=boundary.geometry_geojson,
            provider=run.provider,
            stac_collection=run.stac_collection,
            t1_meta=t1_meta_dict,
            t2_meta=t2_meta_dict,
            t1_bands=t1_bands,
            t2_bands=t2_bands,
            analysis_crs=grid.crs_str,
            output_resolution_m=grid.resolution_m,
            cloud_mask_method=run.cloud_mask_method,
            results_summary=results_summary,
            model_info=model_info,
            warnings=warnings,
            software_versions=software_versions,
            run_dir=run_dir,
            derived_files=derived_files,
            reference_metadata=reference_manifest_meta,
        )

        report_path = run_dir / "report.pdf"
        loc_parts = [p for p in (project.site_name, project.district, project.state, project.country_code) if p]
        build_ecowatch_pdf_report(
            out_path=report_path,
            run_id=run.id,
            project_name=project.name,
            project_location=", ".join(loc_parts) or project.country_code,
            boundary_version=boundary.version,
            boundary_area_ha=boundary.calculated_area_ha,
            provider=run.provider,
            stac_collection=run.stac_collection,
            t1_meta=t1_meta_dict,
            t2_meta=t2_meta_dict,
            analysis_crs=grid.crs_str,
            output_resolution_m=grid.resolution_m,
            cloud_mask_method=run.cloud_mask_method,
            results=results_summary,
            model_info=model_info,
            warnings=warnings,
            manifest_sha256=manifest_sha,
            layer_paths=layer_paths,
        )

        # Include generated report.pdf inside final canonical manifest
        derived_files.append((report_path, "DERIVED", "EcoWatch monitoring PDF report"))
        manifest_path, manifest_sha, _ = build_and_write_manifest(
            run_id=run.id,
            project_id=project.id,
            project_name=project.name,
            boundary_id=boundary.id,
            boundary_version=boundary.version,
            boundary_geojson_str=boundary.geometry_geojson,
            provider=run.provider,
            stac_collection=run.stac_collection,
            t1_meta=t1_meta_dict,
            t2_meta=t2_meta_dict,
            t1_bands=t1_bands,
            t2_bands=t2_bands,
            analysis_crs=grid.crs_str,
            output_resolution_m=grid.resolution_m,
            cloud_mask_method=run.cloud_mask_method,
            results_summary=results_summary,
            model_info=model_info,
            warnings=warnings,
            software_versions=software_versions,
            run_dir=run_dir,
            derived_files=derived_files,
            reference_metadata=reference_manifest_meta,
        )

        run.status = "COMPLETED"
        run.analysis_crs = grid.crs_str
        run.results_json = json.dumps(results_summary)
        run.model_status = model_status
        run.model_info_json = json.dumps(model_info)
        run.warnings_json = json.dumps(warnings)
        run.manifest_relpath = manifest_path.relative_to(settings.storage_root).as_posix()
        run.manifest_sha256 = manifest_sha
        run.report_relpath = report_path.relative_to(settings.storage_root).as_posix()
        run.completed_at = utc_now()
        db.add(run)
        db.commit()
        db.refresh(run)
        return _to_run_detail(run, settings, ref_rows)

    except Exception as exc:
        # Clean partial files and persist sanitized failure message without exposing host paths
        if run_dir.exists():
            shutil.rmtree(run_dir, ignore_errors=True)
        run.status = "FAILED"
        run.error_message = f"EcoWatch processing failed: {exc.__class__.__name__}: {str(exc)[:300]}"
        run.completed_at = utc_now()
        db.add(run)
        db.commit()
        db.refresh(run)
        return _to_run_detail(run, settings)


def list_monitoring_runs(db: DBSession, project_id: str, user: User) -> list[MonitoringRunSummary]:
    """List EcoWatch monitoring runs for an authorized project member or ADMIN."""
    _get_project_and_role(db, project_id, user)
    rows = db.scalars(
        select(MonitoringRun)
        .where(MonitoringRun.project_id == project_id)
        .order_by(MonitoringRun.created_at.desc())
    ).all()
    return [_to_run_summary(r) for r in rows]


def _get_run_for_project(db: DBSession, project_id: str, run_id: str, user: User) -> MonitoringRun:
    _get_project_and_role(db, project_id, user)
    row = db.scalar(
        select(MonitoringRun).where(
            MonitoringRun.id == run_id,
            MonitoringRun.project_id == project_id,
        )
    )
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Monitoring run not found.")
    return row


def get_monitoring_run_detail(
    db: DBSession, project_id: str, run_id: str, user: User, settings: Settings
) -> MonitoringRunDetail:
    """Return full monitoring run details."""
    row = _get_run_for_project(db, project_id, run_id, user)
    ref_rows = list(
        db.scalars(
            select(ReferenceLayer)
            .where(ReferenceLayer.monitoring_run_id == row.id)
            .order_by(ReferenceLayer.reference_year.asc())
        ).all()
    )
    return _to_run_detail(row, settings, ref_rows)


def resolve_run_layer_file(
    db: DBSession,
    project_id: str,
    run_id: str,
    layer_name: str,
    fmt: str,
    user: User,
    settings: Settings,
) -> tuple[Path, str, str]:
    """Resolve an authorized, whitelisted run raster/image layer path."""
    row = _get_run_for_project(db, project_id, run_id, user)
    if row.status != "COMPLETED" or not row.run_relpath:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Monitoring run has no completed outputs.")
    meta = ALLOWED_LAYER_FILES.get(layer_name)
    if meta is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unknown monitoring layer.")

    rel_target = meta["tif"] if fmt == "tif" else meta["filename"]
    if not rel_target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="GeoTIFF format is unavailable for this layer.")

    run_dir = _resolve_safe_storage_path(settings.storage_root, row.run_relpath)
    file_path = _resolve_safe_storage_path(run_dir, rel_target)
    if not file_path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Requested layer artifact is missing.")

    media_type = "image/tiff" if fmt == "tif" else "image/png"
    ext = "tif" if fmt == "tif" else "png"
    return file_path, media_type, f"{project_id}_{run_id}_{layer_name}.{ext}"


def resolve_run_report_file(
    db: DBSession, project_id: str, run_id: str, user: User, settings: Settings
) -> Path:
    """Resolve authorized PDF report file."""
    row = _get_run_for_project(db, project_id, run_id, user)
    if not row.report_relpath:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="PDF report is not available.")
    path = _resolve_safe_storage_path(settings.storage_root, row.report_relpath)
    if not path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="PDF report artifact is missing.")
    return path


def resolve_run_manifest_file(
    db: DBSession, project_id: str, run_id: str, user: User, settings: Settings
) -> Path:
    """Resolve authorized canonical evidence manifest file."""
    row = _get_run_for_project(db, project_id, run_id, user)
    if not row.manifest_relpath:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence manifest is not available.")
    path = _resolve_safe_storage_path(settings.storage_root, row.manifest_relpath)
    if not path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence manifest artifact is missing.")
    return path


def resolve_run_sample_plan_file(
    db: DBSession, project_id: str, run_id: str, fmt: str, user: User, settings: Settings
) -> tuple[Path, str, str]:
    """Resolve authorized stratified field-validation sample plan (CSV or GeoJSON)."""
    row = _get_run_for_project(db, project_id, run_id, user)
    if row.status != "COMPLETED" or not row.run_relpath:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Monitoring run has no completed outputs.")
    if fmt == "csv":
        rel = "derived/sample_plan.csv"
        media = "text/csv"
        ext = "csv"
    elif fmt == "geojson":
        rel = "derived/sample_plan.geojson"
        media = "application/geo+json"
        ext = "geojson"
    else:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Format must be 'csv' or 'geojson'.")
    run_dir = _resolve_safe_storage_path(settings.storage_root, row.run_relpath)
    path = _resolve_safe_storage_path(run_dir, rel)
    if not path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sample plan artifact is not available for this run.")
    return path, media, f"sample-plan-{project_id}-{run_id}.{ext}"


def verify_monitoring_run_evidence(
    db: DBSession, project_id: str, run_id: str, user: User, settings: Settings
) -> ManifestVerificationResponse:
    """Verify manifest SHA-256 and all artifact hashes for a completed run."""
    row = _get_run_for_project(db, project_id, run_id, user)
    if not row.run_relpath or not row.manifest_relpath:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence manifest not available for this run.")
    run_dir = _resolve_safe_storage_path(settings.storage_root, row.run_relpath)
    manifest_path = _resolve_safe_storage_path(settings.storage_root, row.manifest_relpath)
    return verify_run_manifest(
        run_id=row.id,
        run_dir=run_dir,
        manifest_path=manifest_path,
        expected_manifest_sha256=row.manifest_sha256,
    )
