"""Pydantic schemas for EcoWatch STAC discovery, monitoring runs, and evidence integrity."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ProvenanceClassLiteral = Literal["OBSERVED", "DERIVED", "MODEL_DERIVED", "REFERENCE_PRODUCT", "ILLUSTRATIVE"]


class StacSearchRequest(BaseModel):
    """Search Sentinel-2 L2A acquisitions intersecting the project boundary."""

    model_config = ConfigDict(extra="forbid")

    start_date: date
    end_date: date
    max_cloud_cover: float = Field(default=20.0, ge=0.0, le=100.0)
    collection: str = Field(default="sentinel-2-l2a", min_length=1, max_length=64)
    limit: int = Field(default=20, ge=1, le=50)

    @model_validator(mode="after")
    def validate_dates(self) -> StacSearchRequest:
        if self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date.")
        if (self.end_date - self.start_date).days > 1465:
            raise ValueError("Search date range must not exceed 4 years per query.")
        return self


class AssetDescriptor(BaseModel):
    """Sanitized metadata for a STAC asset (never exposes signed URLs or credentials)."""

    key: str
    band_role: str
    resolution_m: int | None
    scale: float | None = None
    offset: float | None = None
    nodata: int | float | None = None


class StacAcquisition(BaseModel):
    """Sanitized Sentinel-2 acquisition metadata (OBSERVED)."""

    provenance_class: ProvenanceClassLiteral = "OBSERVED"
    item_id: str
    collection: str
    provider: str
    platform: str | None = None
    acquired_at: datetime | None = None
    cloud_cover_pct: float | None = None
    aoi_overlap_pct: float
    processing_baseline: str | None = None
    boa_offset_applied: bool | None = None
    mgrs_tile: str | None = None
    epsg: int | None = None
    license: str
    attribution: str
    source_reference: str
    available_bands: list[str]
    assets: list[AssetDescriptor]
    usable_for_ecowatch: bool
    missing_required_bands: list[str] = Field(default_factory=list)


class StacSearchResponse(BaseModel):
    """STAC discovery results for a project's current boundary."""

    project_id: str
    boundary_version: int
    provider: str
    collection: str
    total_found: int
    items: list[StacAcquisition]


class MonitoringRunCreateRequest(BaseModel):
    """Request to run two-date EcoWatch analysis on a project's current boundary."""

    model_config = ConfigDict(extra="forbid")

    t1_item_id: str = Field(min_length=3, max_length=160)
    t2_item_id: str = Field(min_length=3, max_length=160)
    max_cloud_cover: float = Field(default=20.0, ge=0.0, le=100.0)
    collection: str = Field(default="sentinel-2-l2a", min_length=1, max_length=64)

    @model_validator(mode="after")
    def validate_pair(self) -> MonitoringRunCreateRequest:
        if self.t1_item_id.strip() == self.t2_item_id.strip():
            raise ValueError("Baseline (t1) and comparison (t2) acquisitions must be distinct.")
        return self


class MonitoringRunSummary(BaseModel):
    """Summary entry for monitoring run listings."""

    id: str
    project_id: str
    boundary_version: int
    status: str
    provider: str
    stac_collection: str
    t1_item_id: str
    t2_item_id: str
    t1_acquired_at: datetime | None = None
    t2_acquired_at: datetime | None = None
    analysis_crs: str | None = None
    output_resolution_m: int
    model_status: str
    manifest_sha256: str | None = None
    created_at: datetime
    completed_at: datetime | None = None


class MonitoringRunDetail(MonitoringRunSummary):
    """Full monitoring run details, statistics, model feasibility, and artifacts."""

    boundary_id: str
    created_by: str
    max_cloud_cover: float
    cloud_mask_method: str
    t1_metadata: dict[str, Any] | None = None
    t2_metadata: dict[str, Any] | None = None
    results: dict[str, Any] | None = None
    model_info: dict[str, Any] | None = None
    warnings: list[str] = Field(default_factory=list)
    software_versions: dict[str, str] = Field(default_factory=dict)
    available_layers: list[dict[str, Any]] = Field(default_factory=list)
    reference_layers: list[ReferenceLayerRecord] = Field(default_factory=list)
    report_available: bool = False
    manifest_available: bool = False
    error_message: str | None = None
    started_at: datetime | None = None


class ReferenceLayerRecord(BaseModel):
    """Provenance and spatial summary for an external mangrove reference dataset layer."""

    id: str
    provenance_class: ProvenanceClassLiteral = "REFERENCE_PRODUCT"
    dataset_name: str
    dataset_release: str
    publisher: str
    doi: str
    source_url: str
    reference_year: int
    original_resolution_m: int
    original_crs: str
    local_analysis_crs: str
    local_resolution_m: int
    source_file_identifier: str
    checksum_sha256: str | None = None
    license: str
    status: str
    processing_operations: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    spatial_summary: dict[str, Any] = Field(default_factory=dict)
    retrieved_at: datetime


class ArtifactCheckResult(BaseModel):
    """Integrity status for a single artifact in an evidence manifest."""

    identifier: str
    expected_sha256: str
    actual_sha256: str | None = None
    expected_size_bytes: int
    actual_size_bytes: int | None = None
    status: Literal["VALID", "MISSING", "HASH_MISMATCH"]


class ManifestVerificationResponse(BaseModel):
    """Cryptographic integrity verification summary for a monitoring run."""

    run_id: str
    verified: bool
    manifest_sha256_expected: str | None
    manifest_sha256_actual: str | None
    manifest_intact: bool
    checked_at: datetime
    total_artifacts: int
    valid_artifacts: int
    missing_artifacts: list[str]
    mismatched_artifacts: list[str]
    artifacts: list[ArtifactCheckResult]
    integrity_note: str = (
        "Cryptographic verification confirms file integrity relative to the recorded canonical "
        "manifest; it does not independently prove ecological accuracy."
    )
