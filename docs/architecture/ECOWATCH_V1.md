# EcoWatch V1.0 Architecture & Scientific Specification

**Release:** BlueCarbon Sentinel V1.3 (EcoWatch + Mangrove Reference Intelligence + Real-Site Exploratory U-Net + Evaluation & Field Validation Planning)
**Demonstration Geography:** Ansure Creek, Ratnagiri District, Maharashtra, India (`16.5654° N, 73.3691° E`, MGRS `43QCU`)
**Last Verified:** 2026-12-23

---

## 1. End-to-End Architecture

```
Project GeoJSON Boundary (EPSG:4326)
   │
   ▼
[1] STAC Discovery (stac_service.py -> AwsEarthSearchProvider)
   │   - Collection: sentinel-2-l2a (AWS Earth Search public S3 COGs)
   │   - Strips signed/raw asset hrefs before API serialization
   │
   ▼
[2] Windowed Acquisition & Checksum (acquisition_service.py)
   │   - Reads only AOI-clipped COG windows via rasterio/GDAL
   │   - Computes SHA-256 checksums for every downloaded GeoTIFF
   │
   ▼
[3] Preprocessing & Spatial Alignment (preprocessing_service.py)
   │   - Target CRS: EPSG:32643 (UTM zone selected from AOI centroid)
   │   - Common Analysis Grid: 20 m x 20 m (matching native B11/SCL)
   │   - Optical reflectance scaling: DN * scale + offset
   │     * When earthsearch:boa_offset_applied=True, offset is overridden to 0.0 so the PB>=04.00
   │       -1000 DN offset already applied in COG pixel creation is never subtracted twice.
   │   - Resampling: average for 10m bands -> 20m, bilinear for 20m SWIR16, nearest for SCL
   │   - SCL Quality Mask: accepts classes {4 Vegetation, 5 Non-vegetated, 6 Water} ONLY;
   │     excludes {0 No data, 1 Defective, 2 Cast shadows, 3 Cloud shadows, 7 Unclassified,
   │     8 Med cloud, 9 High cloud, 10 Thin cirrus, 11 Snow/ice}
   │
   ▼
[4] Spectral Indicators & Temporal Change (indices_service.py, change_service.py)
   │   - NDVI = (B08 - B04) / (B08 + B04), NDMI = (B08 - B11) / (B08 + B11)
   │   - Validity guard: non-negative reflectances & denominator >= 0.005 (prevents blowups)
   │   - Separates Vegetation (4), Non-vegetated (5), and Water (6) summary metrics
   │   - Temporal Change over valid intersection (mask_t1 & mask_t2): ΔI = I_t2 - I_t1
   │   - Outputs UTM Float32 GeoTIFFs + EPSG:3857 RGBA overlays for MapLibre GL JS
   │
   ▼
[5] 25-Feature Model Readiness & Exploratory U-Net Inference (model_input_service.py, inference_service.py)
   │   - Verifies checkpoint models/bluecarbon_v2.pt SHA-256 & 25-feature FEATURE_NAMES_ANC_RADAR contract
   │   - Acquires all 10 S2 bands + SCL, 2025 clear-water composite (8 low-cloud scenes, p20 B8 median),
   │     Planetary Computer NASADEM elevation, Murray et al. (2022) twprobabilityEnd (30m), and Sentinel-1 RTC (dB)
   │   - Evaluates per-feature Readiness Matrix (AVAILABLE / PARTIAL / UNAVAILABLE / INVALID); blocks if <25/25
   │   - Executes tiled CPU inference via src/bluecarbon/predict.py + priors.py on a common 10m EPSG:32643 grid
   │   - Writes model_habitat_class.tif/.png (0..6, 255=nodata) & model_confidence.tif/.png (0..100%)
   │   - Performs exploratory spatial comparison vs GMW 2025 on the 30m comparison grid (never reported as local accuracy)
   │
   ▼
[6] External Mangrove Reference & Stratified Analysis (reference_service.py, stratification_service.py)
   │   - Dataset: Global Mangrove Watch (GMW) v4.1.12 (DOI: 10.5281/zenodo.21346457, CC-BY-4.0)
   │   - vs v4.0.19: Prioritizes v4.1.12 annual timeseries (1985-2025, ~30 m) for 2023 & 2025 comparison;
   │     keeps v4.0.19 (2020 10 m) strictly separate as an optional contextual baseline (never mixed into time series)
   │   - Retrieval: Streams/extracts only intersecting tile N17E073 (73°–74°E, 16°–17°N) and clips to AOI
   │   - Dual-grid design: Preserves existing 20 m Sentinel-2 products; builds a separate 30 m UTM comparison
   │     grid (`EPSG:32643`) with nearest-neighbor categorical GMW reprojection & continuous average Sentinel-2 bands
   │   - Separates persistent mangrove, GMW-mapped gain/loss, non-mangrove terrestrial, open water, & invalid strata
   │
   ▼
[7] PDF Report & Canonical Evidence Manifest (report_service.py, manifest_service.py)
       - ReportLab monitoring dossier (report.pdf) with embedded raster visuals + GMW reference & stratified tables
       - Canonical sorted-JSON manifest.json recording all SHA-256 digests (`51/51` artifacts verified) + `REFERENCE_PRODUCT` provenance
       - Re-verification endpoint (POST .../verify) detects missing or tampered files (including GMW reference GeoTIFFs)
```

---

## 2. Persistence & Migrations (`0003` & `0004`)

- `monitoring_runs` (`0003_ecowatch_monitoring_runs`): stores run status (`PENDING`, `RUNNING`, `COMPLETED`, `FAILED`), `OBSERVED` STAC metadata, analysis grid metadata, spectral/GMW/stratified summaries, model status, warnings, and artifact paths.
- `reference_layers` (`0004_gmw_reference_layers`, `backend/app/models/reference_layer.py`): records external `REFERENCE_PRODUCT` dataset provenance (`dataset_name`, `dataset_release`, `publisher`, `doi`, `source_url`, `reference_year`, `original_resolution_m`, `original_crs`, `local_analysis_crs`, `local_resolution_m`, `source_file_identifier`, `checksum_sha256`, `license`, `processing_operations_json`, `warnings_json`, `spatial_summary_json`).
- `field_reference_observations` (`0005_field_reference_observations`, `backend/app/models/field_reference.py`): stores imported `FIELD_REFERENCE` point records (`UNREVIEWED`, `REVIEWED_ELIGIBLE`, `REVIEWED_EXCLUDED`), observation methods distinguishing physical visits from desk interpretation, optional positional accuracy, and source SHA-256. Proposed `SAMPLE_TARGET` points are rejected on import.

### V1.3 Model Evaluation, Disagreement & Field Validation (`evaluation_service.py`, `sampling_service.py`)
- See [`docs/research/ANSURE_MODEL_EVALUATION.md`](../research/ANSURE_MODEL_EVALUATION.md) and [`docs/research/ANSURE_FIELD_VALIDATION_PLAN.md`](../research/ANSURE_FIELD_VALIDATION_PLAN.md).
- Reconciles native `10 m` U-Net mangrove area (`12.10 ha`) vs `30 m` mode-resampled comparison area (`14.94 ha`) explicitly without forcing equality.
- Computes pixel-count binary confusion matrix (`TP`, `FP`, `FN`, `TN`), `IoU`, `Dice/F1`, precision, recall, specificity, balanced accuracy, and class-imbalance-flagged overall agreement strictly as exploratory GMW agreement (`LOCAL_FIELD_VALIDATION_UNAVAILABLE`).
- Outputs 30 m spatial disagreement GeoTIFF/PNG (`model_disagreement_30m.tif` / `model_disagreement.png`), connected-component disagreement clusters, uncalibrated confidence analysis with threshold sweep, and deterministic stratified `SAMPLE_TARGET` plans (`sample_plan.geojson`, `sample_plan.csv`).

**In-process execution note:** V1.0 executes windowed COG processing synchronously within the request lifecycle under an explicit AOI limit (`bcs_max_ecowatch_aoi_ha = 25000.0`) and zero-cloud failure guard, avoiding Redis/Celery while recording `RUNNING`/`COMPLETED`/`FAILED` status atomically.

---

## 3. Provenance Classes & Scientific Limitations

Every dataset and UI card carries one of:
- `OBSERVED`: Discovered STAC item metadata and scaled true-color imagery (`B04/B03/B02`).
- `DERIVED`: Cloud masks, `NDVI`, `NDMI`, `ΔNDVI`, `ΔNDMI`, valid-pixel intersection stats, and mangrove-stratified Sentinel-2 indicators.
- `REFERENCE_PRODUCT`: Independent external datasets (GMW `v4.1.12` annual mangrove extent and transitions).
- `MODEL_DERIVED`: Inherited U-Net (`models/bluecarbon_v2.pt`) checkpoint metadata, 25-feature Readiness Matrix, and exploratory 10 m 7-class habitat/confidence predictions (`UNAVAILABLE_MISSING_INPUTS` if any input is missing, never zero-substituted).
- `ILLUSTRATIVE`: Clearly reserved for synthetic/sample values (not used in live Ansure Creek outputs).

### Why GMW v4.1.12 & Scientific Distinctions
- **Dataset Choice (`v4.1.12` vs `v4.0.19`):** `GMW v4.1.12` provides consistent annual 1985–2025 ~30 m extent layers built from Landsat/Sentinel-2 + JAXA L-band SAR (`10.5281/zenodo.21346457`, `CC-BY-4.0`), supplying both `2023` and `2025` for Ansure Creek. `GMW v4.0.19` (`10.5281/zenodo.12756047`) is a 2020-only 10 m baseline and is kept strictly separate to avoid mixing resolutions/methodologies into the annual timeseries.
- **Spatial Alignment Integrity:** GMW v4.1.12 is never upscaled to 20 m and advertised as 20 m detail. Instead, V1.1 creates a dedicated **30 m UTM comparison grid** (`EPSG:32643`), reprojects GMW masks via `Resampling.nearest`, aggregates Sentinel-2 reflectances via `Resampling.average`, and keeps `SCL` categorical via `Resampling.nearest`.
- **Mandatory Caveats:** GMW mapped extent is **not** locally verified ground truth (global F1 `0.9276`, omission `6.357%`, commission `8.093%` across 120 sites is not Ansure Creek site accuracy); mapped gain/loss at ~30 m (`~0.09 ha/px` minimum mapping unit) is affected by boundary rasterization on narrow `<30 m` creek fringes and is not proof of restoration or degradation.

Verified Ansure Creek V1.1 Live Run (`run 419f0196`, `S2B_43QCU_20231230_0_L2A` → `S2B_43QCU_20251229_0_L2A`, provisional AOI `1,247.18 ha`):
- **20 m AOI-wide Grid:** SCL-valid `{4, 5, 6}` = `98.04%` (`t1`) / `97.66%` (`t2`), temporal intersection `97.23%` (`1,212.52 ha`); `NDVI` mean `0.4024 → 0.4171` (`Δ +0.0136`), `NDMI` mean `-0.0345 → 0.0277` (`Δ +0.0615`).
- **30 m GMW v4.1.12 Extent (`EPSG:32643` comparison grid & WGS84 geodesic vector):**
  - `2023` mapped mangrove: `22.95 ha` (`255` px on 30 m grid) / `23.2407 ha` geodesic vector.
  - `2025` mapped mangrove: `23.94 ha` (`266` px on 30 m grid) / `24.2695 ha` geodesic vector.
  - Persistence (`MANGROVE_IN_BOTH_YEARS`): `22.95 ha` (`255` px); Product-mapped Gain (`2025 only`): `0.99 ha` (`11` px, `1.0288 ha` vector); Product-mapped Loss (`2023 only`): `0.00 ha` (`0` px); Non-mangrove both years: `1,223.28 ha` (`13,592` px).
- **30 m Mangrove-Stratified Spectral Comparison:**
  - `persistent_mangrove` (`22.95 ha`): `NDVI` `0.7298 → 0.7209` (`Δ -0.0180`, `220` valid pair px / `19.80 ha`, missing `13.73%`), `NDMI` `0.4698 → 0.4946` (`Δ +0.0237`).
  - `gmw_mapped_gain` (`0.99 ha`, `8` valid px): descriptive `NDVI` `0.1448 → 0.2029`, `NDMI` `0.2921 → 0.3662` (not verification of mangrove growth).
  - `non_mangrove_terrestrial` (`SCL 4/5`, `1,112.94 ha`): `NDVI` `0.4547 → 0.4659` (`Δ +0.0112`), `NDMI` `-0.0661 → -0.0085` (`Δ +0.0576`).
  - `open_water` (`SCL 6`, `78.66 ha` pair): `NDVI` `-0.3874 → -0.3339`, `NDMI` `0.2573 → 0.3817`.
- **30 m GMW v4.1.12 AOI Partition Reconciliation (V1.2 Fix):** Stratified AOI partition (`persistent_mangrove` `22.95 ha` + `gmw_mapped_gain` `0.99 ha` + `gmw_mapped_loss` `0.00 ha` + `non_mangrove_terrestrial` `1,112.94 ha` + `open_water` `78.66 ha` + `unmapped_or_invalid` `31.68 ha`) reconciles to `1,247.22 ha` (`13,858` pixels at `30 m`, difference `0.0 ha`). Note that `gmw_2023_mangrove` (`22.95 ha`), `gmw_2025_mangrove` (`23.94 ha`), and `gmw_mangrove_union` (`23.94 ha`) are overlapping single-year/union views and must not be summed onto the partition.
- **V1.2 Live Exploratory 10 m U-Net Verification (`S2B_43QCU_20251229_0_L2A`, `25/25` `AVAILABLE` inputs):**
  - Tensor `[25, 271, 473]` (`float32`), `121,766` / `124,718` valid 10 m pixels (`1,217.66 ha`), ecological latitude prior active (`16.576° N`, `0` pixels reassigned).
  - Multi-source inputs: 10-band S2 `2025-12-29` + 8-scene 2025 clear-water composite (`2025-02-07..2025-12-14`) + Planetary Computer `NASADEM_HGT_n16e073` + Murray et al. (2022) `twprobabilityEnd` (`2017-2019`, 30 m) + Planetary Computer Sentinel-1 RTC IW Descending RelOrbit 136 (`S1A...20251228`, `-1` day delta, median across 4 passes, `gamma0 -> dB`).
  - Predicted 10 m distribution (`MODEL_DERIVED`, exploratory): `Other land` `1,114.05 ha` (`91.49%`), `Open water` `88.92 ha` (`7.30%`), `Mangrove` `12.10 ha` (`0.99%`, mean conf `78.15%`, med `80.98%`), `Tidal flat / bare` `2.51 ha` (`0.21%`), `Salt marsh` `0.04 ha`, `Freshwater wetland` `0.04 ha`; overall mean confidence `98.08%`, median `99.72%`.
  - Exploratory spatial comparison vs GMW 2025 (30 m mode grid, `1,237.86 ha` valid overlap): both mapped mangrove `10.26 ha`, U-Net only `4.68 ha`, GMW only `13.59 ha`, Jaccard IoU `0.3596`, binary spatial agreement `98.52%` (not local site accuracy).
- **PDF Report (`312,592` bytes) & Canonical Manifest (`41e098a46c5e29a3be531ef8b3db3ed7a922ffb7aba4369581e7fa86780d7533`):** `51 / 51` artifacts `VALID` (`verified: true`) verified on V1.1 persisted run; V1.2 U-Net layers & input artifacts integrate into the same canonical manifest + PDF dossier pipeline.
