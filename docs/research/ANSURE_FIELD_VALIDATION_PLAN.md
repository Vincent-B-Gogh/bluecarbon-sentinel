# Ansure Creek — Stratified Field Validation Plan & Reference Import Guide

**Release:** BlueCarbon Sentinel V1.3
**Site:** Ansure Creek, Ratnagiri, Maharashtra, India (provisional AOI `1,247.18 ha`)
**Current Local Validation Status:** **`LOCAL_FIELD_VALIDATION_UNAVAILABLE`**

---

## 1. Purpose

No independently collected field-reference observations have been imported for Ansure Creek yet. To guide future field surveys efficiently rather than sampling upland terrain blindly, BlueCarbon Sentinel generates reproducible **proposed survey targets (`SAMPLE_TARGET`)** stratified across model/reference agreement and disagreement zones.

> **Important:** `SAMPLE_TARGET` points are survey-planning locations ONLY. They are never ground truth and are rejected automatically by the field-reference import API if submitted as observations.

---

## 2. Stratified Sampling Design (`sampling_service.py`)

Deterministic pseudo-random sampling (`seed = 202604`, minimum inter-point spacing `90 m`, strictly inside valid non-nodata 30 m cells):

| Stratum Key | Default Target | Priority | Survey Rationale |
|---|---:|---|---|
| `AGREEMENT_MANGROVE` | `6` | `HIGH` | Confirm whether high-agreement pixels actually contain standing mangrove habitat. |
| `UNET_MANGROVE_ONLY` | `8` | `CRITICAL` | Test whether U-Net detects narrow fringes omitted by ~30 m GMW or produces false positives. |
| `GMW_MANGROVE_ONLY` | `8` | `CRITICAL` | Diagnose model omissions, tidal-stage confounding, or GMW commission errors. |
| `MANGROVE_BOUNDARY` | `6` | `HIGH` | Verify mixed intertidal transition boundaries within 1 pixel of mangrove. |
| `NON_MANGROVE_CONTROL` | `6` | `MEDIUM` | Unbiased negative controls (upland, mudflat, aquaculture, water) to detect false negatives. |

Exports:
- `sample_plan.geojson` (RFC 7946 `FeatureCollection` of `Point` features)
- `sample_plan.csv` (tabular survey sheet)

Both carry `classification="SAMPLE_TARGET"`, `project_id`, `monitoring_run_id`, `boundary_version`, coordinates, stratum, U-Net prediction, uncalibrated confidence score, GMW class, resolution, priority, rationale, seed, and timestamp.

---

## 3. Importing Genuine Field-Reference Observations

Authorized project members (`OWNER`, `FIELD_RESEARCHER`, `ADMIN`) can import future CSV or GeoJSON point datasets via `POST /api/v1/projects/{project_id}/field-references/import`:

- **Required fields:** `observation_id`, `observation_date` (`YYYY-MM-DD`), `latitude`, `longitude`, `observed_habitat_class`, `observation_method`, `observer_or_source`.
- **Optional fields:** `positional_accuracy_m` (never silently invented), `notes`, `evidence_identifier`.
- **Supported `observation_method` values** (distinguishing physical visits from desk interpretation):
  - `FIELD_VISIT_GROUND`, `FIELD_VISIT_BOAT`, `FIELD_VISIT_DRONE`
  - `DESK_INTERPRETATION_HIGH_RES`, `EXTERNAL_SURVEY_IMPORT`
- **Provenance & review rules:**
  - All imports carry `provenance_class = "FIELD_REFERENCE"` and start as `UNREVIEWED`.
  - Only `REVIEWER`, `OWNER`, or `ADMIN` may mark records `REVIEWED_ELIGIBLE` or `REVIEWED_EXCLUDED`.
  - Spatial overlap with the current AOI boundary and temporal mismatch relative to satellite acquisition (`<= 180` days default) are enforced before eligibility counts advance.
  - Upload alone never constitutes independent verification or regulatory accuracy certification.
