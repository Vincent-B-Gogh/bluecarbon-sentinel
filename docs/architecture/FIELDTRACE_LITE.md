# FieldTrace Lite Architecture & Workflow Specification

**Release:** BlueCarbon Sentinel V1.4
**Scope:** Lightweight field-validation planning, manual/bulk field-reference observation management, review lifecycle, and exploratory raster evaluation.
**Current Ansure Creek Field Validation Status:** `LOCAL_FIELD_VALIDATION_UNAVAILABLE` (zero real field visits imported yet).

---

## 1. End-to-End FieldTrace Lite Workflow

1. **Stratified Sample Planning (`sampling_service.py`):** Generates deterministic `SAMPLE_TARGET` survey points (`seed=202604`, `min_distance_m=90 m`) across 5 strata (`AGREEMENT_MANGROVE`, `UNET_MANGROVE_ONLY`, `GMW_MANGROVE_ONLY`, `MANGROVE_BOUNDARY`, `NON_MANGROVE_CONTROL`), exported as `sample_plan.geojson` and `sample_plan.csv`.
2. **Interactive MapLibre Symbology (`ProjectMap.tsx`):** Renders `SAMPLE_TARGET` pins as hollow stratum-colored diamonds (`◇`) and `FIELD_REFERENCE` observations as solid white-bordered circles (`●`) colored by review status inside the single shared MapLibre instance, with independent toggles and popups.
3. **Observation Creation & Bulk Import (`field_reference_service.py`):**
   - Individual creation: `POST /api/v1/projects/{project_id}/field-references` (JSON).
   - Bulk import: `POST /api/v1/projects/{project_id}/field-references/import` (CSV or GeoJSON `Point` `FeatureCollection`).
   - Strictly rejects `SAMPLE_TARGET` masquerading as `FIELD_REFERENCE`, out-of-bounds coordinates, non-Point GeoJSON, duplicates, and missing `observer_or_source`.
   - Preserves missing `positional_accuracy_m` as `null` (never invented).
4. **Review Lifecycle (`0005` + `0006` migrations):**
   - All newly submitted records start as `UNREVIEWED`.
   - Authorized `REVIEWER`, `OWNER`, or `ADMIN` may record `ACCEPTED` / `REJECTED` (and backward-compatible `REVIEWED_ELIGIBLE` / `REVIEWED_EXCLUDED`) with notes.
   - Non-`ADMIN` users cannot approve their own submitted observations (`403 Forbidden`); `ADMIN` self-review overrides are explicitly tagged `[ADMIN_SELF_REVIEW_OVERRIDE]`.
5. **Eligibility QC & Field-Reference Evaluation (`POST .../field-references/evaluate?run_id=...`):**
   - Separates physical field visits (`FIELD_VISIT`, `FIELD_VISIT_GROUND`, `FIELD_VISIT_BOAT`, `FIELD_VISIT_DRONE`) from desk interpretations (`DESK_INTERPRETATION`, `DESK_INTERPRETATION_HIGH_RES`).
   - Checks review status, compatible `monitoring_run_id`, boundary containment, temporal mismatch (`<= 180` days default), geodesic distance to linked `sample_id` (`<= 100 m` default), raster bounds, and nodata (`255`).
   - Samples `derived/model_habitat_class.tif` in `EPSG:32643`, returning exact confusion matrix metrics strictly for eligible `FIELD_VISIT` observations (keeping desk interpretations separate).
   - Returns `LOCAL_FIELD_VALIDATION_UNAVAILABLE` whenever zero eligible `FIELD_VISIT` observations exist, and warns when `n < 30`.
