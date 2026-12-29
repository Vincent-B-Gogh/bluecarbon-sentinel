"""Pydantic schemas for lightweight field-reference observation imports and review."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

ObservationMethodLiteral = Literal[
    "FIELD_VISIT",
    "FIELD_VISIT_GROUND",
    "FIELD_VISIT_BOAT",
    "FIELD_VISIT_DRONE",
    "DESK_INTERPRETATION",
    "DESK_INTERPRETATION_HIGH_RES",
    "EXTERNAL_SURVEY_IMPORT",
]

ReviewStatusLiteral = Literal[
    "UNREVIEWED",
    "ACCEPTED",
    "REJECTED",
    "REVIEWED_ELIGIBLE",
    "REVIEWED_EXCLUDED",
]

HabitatClassLiteral = Literal[
    "water",
    "mangrove",
    "saltmarsh",
    "seagrass",
    "tidal_flat",
    "other_land",
    "freshwater",
    "non_mangrove",
]


class FieldReferenceRecord(BaseModel):
    """Safe API representation of an imported field-reference observation."""

    id: str
    project_id: str
    observation_id: str
    observation_date: date
    latitude: float
    longitude: float
    observed_habitat_class: str
    observation_method: str
    observer_or_source: str
    positional_accuracy_m: float | None = None
    notes: str | None = None
    evidence_identifier: str | None = None
    sample_id: str | None = None
    monitoring_run_id: str | None = None
    provenance_class: str = "FIELD_REFERENCE"
    review_status: str = "UNREVIEWED"
    review_notes: str | None = None
    source_format: str
    source_filename: str | None = None
    source_sha256: str | None = None
    imported_by: str
    reviewed_by: str | None = None
    reviewed_at: datetime | None = None
    created_at: datetime


class FieldReferenceCreateRequest(BaseModel):
    """Create a single field-reference observation record (always starts as UNREVIEWED)."""

    model_config = ConfigDict(extra="forbid")

    observation_id: str = Field(min_length=2, max_length=96)
    observation_date: date
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    observed_habitat_class: HabitatClassLiteral
    observation_method: ObservationMethodLiteral
    observer_or_source: str = Field(min_length=1, max_length=160)
    positional_accuracy_m: float | None = Field(default=None, ge=0.0, le=5000.0)
    notes: str | None = Field(default=None, max_length=2000)
    evidence_identifier: str | None = Field(default=None, max_length=160)
    sample_id: str | None = Field(default=None, max_length=96)
    monitoring_run_id: str | None = Field(default=None, max_length=36)


class FieldReferenceImportSummary(BaseModel):
    """Result summary after importing a CSV or GeoJSON batch of field-reference points."""

    project_id: str
    source_format: str
    source_sha256: str
    imported_count: int
    rejected_count: int
    rejected_reasons: list[str] = Field(default_factory=list)
    observations: list[FieldReferenceRecord] = Field(default_factory=list)
    validation_notice: str


class FieldReferenceReviewRequest(BaseModel):
    """Explicit reviewer action updating an observation's review eligibility status."""

    model_config = ConfigDict(extra="forbid")

    review_status: Literal["ACCEPTED", "REJECTED", "REVIEWED_ELIGIBLE", "REVIEWED_EXCLUDED"]
    review_notes: str | None = Field(default=None, max_length=1000)


class FieldValidationEligibilitySummary(BaseModel):
    """Project-level summary of field-reference availability and eligibility."""

    project_id: str
    status: str  # LOCAL_FIELD_VALIDATION_UNAVAILABLE | FIELD_REFERENCES_PENDING_REVIEW | EXPLORATORY_FIELD_REFERENCES_AVAILABLE
    total_records: int
    unreviewed_count: int
    reviewed_eligible_count: int
    reviewed_excluded_count: int
    field_visit_count: int
    desk_interpretation_count: int
    eligible_for_formal_validation: bool
    exclusion_reasons: dict[str, int] = Field(default_factory=dict)
    note: str


class FieldReferenceEvaluationResult(BaseModel):
    """Exploratory comparison of eligible reviewed field observations against a run's raster."""

    project_id: str
    monitoring_run_id: str
    status: str  # LOCAL_FIELD_VALIDATION_UNAVAILABLE | EXPLORATORY_FIELD_EVALUATION_COMPLETED
    raster_crs: str | None = None
    raster_resolution_m: int | None = None
    max_temporal_mismatch_days: int
    max_sample_distance_m: float
    total_observations: int
    eligible_field_visit_count: int
    eligible_desk_interpretation_count: int
    excluded_count: int
    exclusion_reasons: dict[str, int] = Field(default_factory=dict)
    class_sample_counts: dict[str, int] = Field(default_factory=dict)
    field_visit_confusion_matrix: dict[str, Any] | None = None
    desk_interpretation_confusion_matrix: dict[str, Any] | None = None
    sampled_records: list[dict[str, Any]] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    note: str
