# BlueCarbon Sentinel — Implementation Status

**Last Verified:** 2026-12-23
**Branch:** `feature/bluecarbon-sentinel-mvp`
**Repository:** `C:\Users\vince\Documents\Projects\bluecarbon-sentinel-clean`

---

## 1. Milestone 1 Summary (Scientific Foundation & Environment)

- **Python Environment:** Repository-local `.venv` (`Python 3.13.2`, CPU PyTorch `2.15.0+cpu`, `bluecarbon 2.0.0` editable install with `[dev,report,backend]`).
- **Node Environment:** `Node.js v22.19.0`, `npm 10.9.3`.
- **Foundry (`forge` / `anvil`):** Not installed yet (deferred to ChainProof milestone).
- **Inherited Scientific Baseline (`src/bluecarbon/`, `models/bluecarbon_v2.pt`):** Preserved intact with zero modifications.

---

## 2. Milestone 2 Summary (Backend Foundation, Auth, Projects & React App Shell)

- **Stack:** FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, SQLite (`PRAGMA foreign_keys=ON`), Argon2id (`argon2-cffi`), React 19, TypeScript, Vite 6, Tailwind CSS v4, MapLibre GL JS v5.
- **Database Schema (`0001_initial_schema`):** `users`, `sessions`, `projects`, `project_memberships`.
- **Auth & RBAC:** HttpOnly `SameSite=Lax` database-backed cookie sessions (`bcs_session`), `Origin`/`Referer` CSRF protection, narrow CORS, interactive `create-admin` CLI, and server-side RBAC (`ADMIN`, `OWNER`, `FIELD_RESEARCHER`, `REVIEWER`).

---

## 3. Milestone 3A Summary (Project Geography & GeoJSON Boundaries)

- **Database Schema (`0002_project_boundaries`):** Immutable versioned `ProjectBoundary` records (`Polygon`, `MultiPolygon`, `Feature`), geodesic WGS84 area/perimeter via `pyproj.Geod` (`area_basis = "geometric_boundary_only"`), strict coordinate/CRS/Shapely topology validation, separate from declared `Project.area_ha`.
- **Frontend:** `ProjectGeographySection` upload/history/download + `ProjectMap` MapLibre polygon/marker rendering.

---

## 4. V1.0 EcoWatch Summary (Ansure Creek Satellite Monitoring & Evidence Integrity)

See detailed specification in [`docs/architecture/ECOWATCH_V1.md`](ECOWATCH_V1.md) and study-area assessment in [`docs/research/ANSURE_CREEK_FEASIBILITY.md`](../research/ANSURE_CREEK_FEASIBILITY.md).

### Implemented Backend Capabilities (`backend/app/services/ecowatch/`)
- **STAC Discovery (`stac_service.py`):** `AwsEarthSearchProvider` querying `https://earth-search.aws.element84.com/v1` (`sentinel-2-l2a`), checking AOI overlap and required band availability (`red`, `nir`, `swir16`, `scl`), and stripping raw asset URLs before API serialization.
- **Windowed Acquisition (`acquisition_service.py`):** Downloads only the AOI-clipped COG windows via `rasterio` and computes SHA-256 checksums per raw GeoTIFF.
- **Preprocessing (`preprocessing_service.py`):** Aligns multi-resolution Sentinel-2 bands to a uniform `20 m` UTM grid (`EPSG:32643` for Ansure Creek), honors `earthsearch:boa_offset_applied=True` (`scale=0.0001, offset=0.0`) so PB `>= 04.00` offsets are never double-subtracted, retains only SCL classes `{4 Vegetation, 5 Non-vegetated, 6 Water}`, records full 12-class SCL QC fractions and `B04`/`B08`/`B11` band diagnostics, and writes `EPSG:3857` RGBA PNG overlays alongside true-color previews.
- **Indicators & Temporal Change (`indices_service.py`, `change_service.py`):** Computes Float32 `NDVI` and `NDMI` GeoTIFFs (requiring non-negative reflectances and denominator `>= 0.005`), per-stratum (`4`, `5`, `6`) statistics, and two-date temporal deltas (`ΔNDVI`, `ΔNDMI`) over valid-pixel intersection (`mask_t1 & mask_t2`), explicitly tagged *"Spectral condition change, not verified mangrove extent change."*
- **Inherited Model Readiness & Exploratory Inference (`model_input_service.py`, `inference_service.py`):** Reconstructs and enforces the exact 25-feature `FEATURE_NAMES_ANC_RADAR` contract for `models/bluecarbon_v2.pt` (10 Sentinel-2 bands, 4 spectral indices, NASADEM 30 m elevation, Murray et al. 2022 30 m `twprobabilityEnd`, 8-scene Sentinel-2 clear-water composite + log-ratios, and Planetary Computer Sentinel-1 RTC IW VV/VH backscatter in dB). Records a per-feature Readiness Matrix (`AVAILABLE | PARTIAL | UNAVAILABLE | INVALID`) and input QC statistics, halts safely (`UNAVAILABLE_MISSING_INPUTS`) if any mandatory input is absent, and executes tiled CPU inference (`predict_array` + ecological latitude `priors`) on a `10 m` UTM grid (`EPSG:32643`) only when 25/25 features pass validation—rendering `model_habitat_class.tif/.png`, `model_confidence.tif/.png`, and exploratory 30 m GMW spatial agreement metrics.
- **PDF Report & Evidence Manifest (`report_service.py`, `manifest_service.py`):** Generates a downloadable ReportLab monitoring report (`report.pdf`), canonical SHA-256 evidence `manifest.json`, and an integrity verification endpoint (`POST .../verify`) detecting tampered (`HASH_MISMATCH`) or deleted (`MISSING`) artifacts across raw inputs, derived products, GMW reference layers, and U-Net input/output artifacts.
- **External Reference & Stratified Analysis (`reference_service.py`, `stratification_service.py`):** Integrates Global Mangrove Watch (`GMW`) `v4.1.12` (`10.5281/zenodo.21346457`, `CC-BY-4.0`) for `2023` & `2025` (tile `N17E073`), builds a separate `30 m` UTM comparison grid with nearest-neighbor categorical GMW masks and average-resampled Sentinel-2 bands, classifies transitions (`MANGROVE_IN_BOTH_YEARS`, `MANGROVE_2023_ONLY`, `MANGROVE_2025_ONLY`, `NON_MANGROVE_IN_BOTH_YEARS`, `NODATA_OR_UNOBSERVED`), and partitions the AOI (`1,247.22 ha`, difference `0.0 ha`) cleanly into mutually exclusive strata separated from overlapping single-year/union views.
- **Migrations (`0003_ecowatch_monitoring_runs`, `0004_gmw_reference_layers`):** Adds `monitoring_runs` and `reference_layers` (`REFERENCE_PRODUCT` provenance) cleanly.

### Live Ansure Creek V1.1 Verification Results (`2026-12-23`)
*(V1.1 adds GMW v4.1.12 mangrove stratification onto a dedicated 30 m grid while preserving all 20 m post-QA Sentinel-2 metrics; supersedes pre-QA run `8e0d6fd0` and V1.0 run `90ac6ee2`.)*
- **Provisional AOI (`data/fixtures/ansure_creek_provisional_aoi.geojson`):** `1,247.1783 ha`, `14,703.47 m` perimeter (`EPSG:4326`) — distinguished from the 23.22 ha notified Reserved Forest parcel.
- **Verified Pair:** `S2B_43QCU_20231230_0_L2A` (`98.04%` SCL `{4,5,6}` valid) → `S2B_43QCU_20251229_0_L2A` (`97.66%` SCL `{4,5,6}` valid), temporal intersection `97.23%` (`1,212.52 ha` at `20 m`; labeled as SCL-valid observation coverage).
- **20 m AOI-wide Indicators:** `NDVI` mean `0.4024` → `0.4171` (`Δ +0.0136`), `NDMI` mean `-0.0345` → `0.0277` (`Δ +0.0615`).
- **30 m GMW v4.1.12 Mapped Extent:** `2023 = 22.95 ha` (`23.2407 ha` geodesic vector), `2025 = 23.94 ha` (`24.2695 ha` geodesic vector), persistent intersection `= 22.95 ha` (`255` px), mapped gain `= 0.99 ha` (`11` px), mapped loss `= 0.00 ha`.
- **30 m Stratified Spectral Metrics:** Persistent GMW mangrove (`19.80 ha` valid pair) `NDVI` `0.7298 → 0.7209` (`Δ -0.0180`), `NDMI` `0.4698 → 0.4946` (`Δ +0.0237`); Non-mangrove terrestrial (`1,112.94 ha`) `NDVI` `0.4547 → 0.4659` (`Δ +0.0112`), `NDMI` `-0.0661 → -0.0085` (`Δ +0.0576`); Open water (`78.66 ha` pair) `NDVI` `-0.3874 → -0.3339`.
- **30 m Stratified Partition Reconciliation (V1.2 Fix):** Mutually exclusive strata (`persistent_mangrove` `22.95 ha` + `gmw_mapped_gain` `0.99 ha` + `gmw_mapped_loss` `0.00 ha` + `non_mangrove_terrestrial` `1,112.94 ha` + `open_water` `78.66 ha` + `unmapped_or_invalid` `31.68 ha`) reconcile exactly to `1,247.22 ha` (`13,858` pixels at `30 m`, difference `0.0 ha`).
- **Live V1.2 Real-Site 10 m U-Net Verification (`S2B_43QCU_20251229_0_L2A`, `25/25` `AVAILABLE`):** Assembled `[25, 271, 473]` `float32` tensor (`121,766` valid pixels / `1,217.66 ha`) from AWS Earth Search S2 (10 bands + 8-scene 2025 clear-water composite), Planetary Computer `NASADEM_HGT_n16e073`, Murray et al. (2022) `twprobabilityEnd` (30 m), and Sentinel-1 RTC IW Descending RelOrbit 136 (`-1` day delta). Exploratory class predictions: `Other land` `1,114.05 ha` (`91.49%`), `Open water` `88.92 ha` (`7.30%`), `Mangrove` `12.10 ha` (`0.99%`, mean conf `78.15%`, med `80.98%`), `Tidal flat` `2.51 ha`, `Salt marsh` `0.04 ha`, `Freshwater` `0.04 ha`; exploratory spatial comparison vs GMW 2025 (`30 m` mode grid): both `10.26 ha`, U-Net only `4.68 ha`, GMW only `13.59 ha`, Jaccard IoU `0.3596`, binary spatial agreement `98.52%`.
- **Integrity Check:** `51 / 51` artifacts matched SHA-256 (`verified: true`, `manifest_sha256: 41e098a46c5e29a3be531ef8b3db3ed7a922ffb7aba4369581e7fa86780d7533`), `312,592`-byte `%PDF` report generated.

### Implemented Frontend Capabilities (`apps/web/src/modules/ecowatch/EcoWatchPage.tsx`)
- Dedicated `/projects/:projectId/ecowatch` workspace linked from `ProjectDetailPage`.
- MapLibre raster image overlay switcher (`t1_truecolor`, `t2_truecolor`, `t1_valid_mask`, `t2_valid_mask`, `t1_ndvi`, `t2_ndvi`, `t1_ndmi`, `t2_ndmi`, `change_ndvi`, `change_ndmi`, GMW 2023/2025/persistent/gain/loss, mangrove-masked `NDVI`/`NDMI`, plus `model_habitat_class` and `model_confidence` 10 m overlays) with grid-aware overlay alignment (`10 m` vs `20 m` vs `30 m`), dynamic legends, opacity control, GeoTIFF download, and provenance badges (`OBSERVED`, `DERIVED`, `REFERENCE_PRODUCT`, `MODEL_DERIVED`).
- STAC discovery table, `t1`/`t2` selection, run launcher, spectral delta cards, GMW extent/transition summary cards, mangrove-stratified spectral comparison table, U-Net exploratory classification table, GMW agreement panel, collapsible 25-feature Readiness Matrix, warnings list, PDF/manifest downloads, and interactive SHA-256 integrity verifier.

---

## 5. Windows PowerShell Setup & Verification Commands

```powershell
# Install dependencies & run Alembic migrations
.\.venv\Scripts\python.exe -m pip install -e ".[dev,report,backend]"
.\.venv\Scripts\alembic.exe -c backend\alembic.ini upgrade head
Push-Location apps\web; npm install; Pop-Location

# Start backend (Terminal 1) & frontend (Terminal 2)
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --reload
Push-Location apps\web; npm run dev; Pop-Location

# Verification suite
.\.venv\Scripts\ruff.exe check src tests app scripts backend
.\.venv\Scripts\pytest.exe backend\tests -v
.\.venv\Scripts\pytest.exe -q -rf --tb=short
Push-Location apps\web; npm test; npm run build; Pop-Location
```

---

## 6. Deferred Work & Limitations

- Full cross-repository security audit deferred to dedicated security review.
- FieldTrace (field observations), CarbonCore (BM FR05.001 formal accounting), ChainProof (`MRVEvidenceRegistry.sol` / Foundry), VeriDesk, and ImpactAtlas are deferred to subsequent releases.
- **U-Net Model Limitations (V1.2 Exploratory Inference):** Real-site Ansure Creek inference is operational when all 25 inputs are available (`S2B_43QCU_20251229_0_L2A`), using Sentinel-1 RTC (`gamma0` dB) where training used GEE `S1_GRD` (`sigma0` dB) and GMW v3 ∩ WorldCover training labels across 71 global sites; outputs remain exploratory habitat likelihoods rather than locally validated ground truth.
