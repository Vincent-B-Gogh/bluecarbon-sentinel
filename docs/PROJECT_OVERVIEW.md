# BlueCarbon Sentinel — Technical Project Overview

**Navigation:** [README](../README.md) · [Demo & Interview Guide](DEMO_GUIDE.md) · [EcoWatch V1 Spec](architecture/ECOWATCH_V1.md) · [Ansure Creek Feasibility](research/ANSURE_CREEK_FEASIBILITY.md) · [Implementation Status](architecture/IMPLEMENTATION_STATUS.md)

---

## 4.1 Problem Definition: Why Coastal Mangrove Monitoring Is Hard

Coastal mangrove ecosystems sit at the intersection of terrestrial vegetation, intertidal mudflats, aquaculture ponds, and estuarine water. Monitoring them reliably from space presents structural engineering and scientific challenges that generic NDVI scripts ignore:

1. **Monsoon Cloud Contamination:** Along India's Konkan coast (Ratnagiri district), June–September southwest monsoon cloud cover routinely exceeds 80–95%. Meaningful multi-year comparison requires matched dry-season acquisitions paired with explicit pixel-level quality masks rather than assuming low scene-wide cloud metadata implies clear pixels over an estuary.
2. **Tidal Stage Confounding:** Sentinel-2 crosses coastal Maharashtra around **05:44 UTC** (~11:14 IST) regardless of whether low or high tide is occurring. Higher water levels submerge intertidal mudflats and lower mangrove pneumatophores/fringe canopies, shifting near-infrared and short-wave infrared absorption (`NDVI`, `NDMI`) without any biological change in biomass.
3. **20 m Mixed Pixels & Spatial Heterogeneity:** Ansure Creek channels and fringe mangrove belts are often narrower than 20–40 m. Because Sentinel-2 Short-Wave Infrared (`B11`) and Scene Classification (`SCL`) are sampled natively at 20 m (`400 m²`), aligning `NDVI` and `NDMI` to a defensible `20 m` grid inevitably produces mixed water/canopy boundary pixels.
4. **Lack of Ground-Truth Vector Boundaries & Field Plots:** Notified Reserved Forest parcels (~23.22 ha at Ansure Creek) rarely have open, machine-readable vector shapefiles, and satellite imagery alone cannot establish tree species composition, survival rates, or human planting interventions.
5. **Provenance Gaps & Silent Math Bugs:** Ad-hoc geospatial notebooks frequently lose track of radiometric scaling metadata, projection choices, nodata clamping side-effects, and whether files were edited after reporting—conflating spectral change with ecological restoration.

---

## 4.2 Why This Architecture?

BlueCarbon Sentinel V1 is intentionally built as a **local-first modular monolith** rather than a distributed microservice stack or a static notebook wrapper:

| Decision | Choice Made | Why This Tradeoff Makes Sense for V1 |
|---|---|---|
| **System Topology** | **Modular Monolith** (`backend/app` + `apps/web`) | Avoids Redis, Celery, Kubernetes, and message brokers while maintaining clean service boundaries (`stac_service`, `acquisition_service`, `preprocessing_service`, `indices_service`, `change_service`, `manifest_service`, `report_service`). Bounded synchronous execution (capped at `25,000 ha`) keeps run state atomic and trivially reproducible. |
| **Backend API** | **FastAPI + Pydantic v2** | Enforces strict input schemas (`ConfigDict(extra="forbid")`, date windows, cloud limits, coordinate bounds), exposes OpenAPI documentation, and natively serves both JSON metadata and streaming GeoTIFF/PNG/PDF artifacts under server-side RBAC. |
| **Frontend & Mapping** | **React 19 + TypeScript + Vite + MapLibre GL JS** | Separates authenticated workflows from visualization cleanly. MapLibre renders RFC 7946 `Polygon`/`MultiPolygon` boundaries directly over `EPSG:3857` RGBA raster overlays with interactive opacity controls and attribution. |
| **Persistence** | **SQLite + SQLAlchemy 2.0 + Alembic** | Zero-setup local durability (`PRAGMA foreign_keys=ON`) with reproducible schema migrations (`0001`→`0003`) while keeping ORM abstractions clean for future PostgreSQL + PostGIS migration. |
| **Satellite Discovery** | **PySTAC Client (`StacProvider` protocol)** | Replaces hardcoded scene URLs with spatial/temporal/cloud filtering (`AwsEarthSearchProvider`) while decoupling catalog discovery from downstream raster math and stripping remote asset `href`s from API responses. |
| **Raster Access** | **Windowed COG reads via `rasterio`** | Reads only the AOI-clipped pixel window from public Cloud-Optimized GeoTIFFs via HTTP range requests (`~300–500 KB` vs. `>800 MB` for full MGRS tiles), reducing bandwidth and disk footprint by >99%. |
| **Evidence Integrity** | **Canonical sorted JSON + SHA-256** | Gives deterministic tamper detection (`VALID`, `MISSING`, `HASH_MISMATCH`) across raw inputs, derived GeoTIFFs, visual PNGs, and the PDF report without premature blockchain infrastructure. |

---

## 4.3 End-to-End Data Lifecycle

1. **Authentication & Authorization (`auth.py`, `security.py`):** Users register (`Argon2id` password hash) and log in to receive a database-backed, revocable `HttpOnly` `SameSite=Lax` cookie (`bcs_session`), protected against CSRF via `Origin`/`Referer` enforcement. Every project action checks project membership (`OWNER`, `FIELD_RESEARCHER`, `REVIEWER`) or global `ADMIN`.
2. **Project & Boundary Versioning (`boundary_service.py`):** Authorized owners/admins upload RFC 7946 `Polygon`, `MultiPolygon`, or `Feature` GeoJSON boundaries (`<= 2 MB`, `<= 25,000` coordinates, `EPSG:4326` only). Shapely validates topology without silently distorting footprints, `pyproj.Geod(ellps="WGS84")` computes geodesic area and perimeter, and each upload creates an immutable versioned `ProjectBoundary` row (`1, 2, ...`) distinct from declared `Project.area_ha`.
3. **STAC Discovery (`stac_service.py`):** Queries AWS Earth Search (`sentinel-2-l2a`) intersecting the latest project boundary, verifies `red`, `nir`, `swir16`, and `scl` assets, extracts per-asset resolution/scale/offset/nodata, computes AOI overlap percentage, and strips external URLs.
4. **Windowed Acquisition (`acquisition_service.py`):** Reprojects the AOI polygon into the source COG's CRS (`EPSG:32643`), pads by 2 source pixels for clean resampling, writes compressed local GeoTIFFs into `backend/storage/ecowatch/<project_id>/<run_id>/raw/`, and computes SHA-256 hashes.
5. **Preprocessing & Indicators (`preprocessing_service.py`, `indices_service.py`, `change_service.py`):** Builds a snapped `20 m` UTM grid, resamples continuous and categorical bands appropriately, computes radiometrically calibrated `NDVI` and `NDMI`, computes `t2 - t1` deltas over `valid_t1 & valid_t2`, and warps visual overlays to `EPSG:3857`.
6. **Reporting & Verification (`report_service.py`, `manifest_service.py`):** Builds the ReportLab monitoring PDF (`report.pdf`), serializes `manifest.json` with sorted keys, persists `manifest_sha256` on `MonitoringRun`, and exposes `POST /verify` to re-hash all 31 artifacts on demand.

---

## 4.4 Scientific Methodology & Design Decisions

- **UTM Grid Selection (`utm_epsg_for_lonlat`):** Every project AOI is projected automatically from its centroid to its local WGS84 UTM zone (`EPSG:32643` for Ratnagiri, India) and snapped to exact `20 m` coordinate multiples so multi-date rasters share identical transforms (`237 × 136`), pixel counts (`31,177` inside Ansure Creek AOI), and `400 m²` (`0.04 ha`) pixel areas.
- **Band-Appropriate Resampling:**
  - `B04` (Red, 10 m) and `B08` (NIR, 10 m) → `Resampling.average` to 20 m (conserves radiative energy across four 10 m sub-pixels).
  - `B11` (SWIR, 20 m) → `Resampling.bilinear` onto the snapped grid.
  - `SCL` (Scene Classification, 20 m categorical) → strictly `Resampling.nearest` so discrete class codes are never interpolated.
- **Per-Stratum Metric Separation:** Reporting a single AOI-wide NDVI average blends dense mangrove foliage with brackish tidal channels and dry laterite hills. EcoWatch reports full AOI quantiles (`p5, p10, p25, median, p75, p90, p95`) **and** separates statistics by SCL class (`4 Vegetation`, `5 Non-vegetated`, `6 Water`).

---

## 4.5 The Radiometric Double-Offset Debugging Case Study

During first live execution over Ansure Creek, initial statistics surfaced an immediate physical red flag: **median NDVI equaled exactly `1.0000` on both dates** (`mean = 0.9436` in Dec 2023 and `0.9244` in Dec 2025), despite known open creek water and bare plateau rock inside the AOI.

### Root Cause Investigation
1. **ESA Processing Baseline `>= 04.00` Offset vs. Earth Search COGs:** Since ESA Baseline `04.00` (Jan 2022), L2A JP2 pixel values carry `BOA_ADD_OFFSET = -1000` (`+1000` DN shift, corresponding to `-0.1` reflectance). However, inspection of the live AWS Earth Search STAC items (`S2B_43QCU_20231230_0_L2A` PB `05.10`, `S2B_43QCU_20251229_0_L2A` PB `05.11`) revealed an upstream `sentinel2-to-stac` metadata inconsistency:
   - Item properties explicitly set `earthsearch:boa_offset_applied = True` (Element 84 had **already baked out** the `-1000` DN shift when converting JP2s to COGs, verified by COG headers showing `scales=(1.0,), offsets=(0.0,)`).
   - Asset metadata `raster:bands[0]` **still advertised `offset: -0.1`**.
2. **Raw Pixel Verification:** Direct sampling of the Ansure Creek `B04` COGs confirmed `81.7%` of `t1` pixels (`103,759 / 126,968`) and `78.1%` of `t2` pixels (`99,186 / 126,968`) had raw DN `< 1000` (`median DN = 687` and `702` → true reflectance `~0.069–0.070`).
3. **Why Clamping Collapsed NDVI to `1.0`:** Subtracting `-0.1` a second time pushed ~80% of valid red reflectances negative (`-0.0868 .. 0.0`). An earlier `np.clip(scaled, 0.0, 1.5)` clamped those negative `B04` values to `0.0`. Whenever `B08 > 0` and `B04 = 0`,

```math
NDVI = \frac{B08 - 0.0}{B08 + 0.0} = +1.0000
```

   forcing median NDVI to `1.0000`, while dark water pixels where both `B04` and `B08` clamped to `0.0` vanished as zero-denominator `NaN`s.

### Fix & Provider-Safe Design
- `stac_service.py` now parses `boa_offset_applied` (`earthsearch:boa_offset_applied` / `s2:boa_offset_applied`). When `True`, `offset` is forced to `0.0`; when `False` or absent on PB `>= 4.0` products, `-0.1` is applied once.
- `_scale_reflectance` retains true sub-zero residuals down to `-0.5` for QC diagnostics instead of silently clamping them to `0.0`.
- Re-running live Ansure Creek data shifted `2023-12-30` NDVI to realistic values: mean `0.4024`, median `0.4159` (`SCL 4 Vegetation` mean `0.6824`, `SCL 6 Water` mean `-0.4182`, zero negative/zero-clamped reflectance pixels).
- *(Note: Different STAC providers handle PB `>= 04.00` differently—for instance, Planetary Computer omits `raster:bands` scale/offset and keeps raw `+1000`-shifted DN—so provider metadata must always be verified rather than globally assuming one rule.)*

---

## 4.6 Spatial Quality Control

- **Accepted SCL Mask `{4, 5, 6}`:** Earlier code accepted `{4, 5, 6, 7, 11}`, allowing `Unclassified` (`7`: 561 px in `t1`, 662 px in `t2`) and `Snow/Ice` (`11`) into statistics. V1 QA narrowed `SCL_VALID_CLASSES` strictly to `(4, 5, 6)` (`Vegetation`, `Non-vegetated`, `Water`) and persists full 12-class breakdowns (`accepted_scl_fraction`, `cloud_and_cirrus_fraction`, `cloud_shadow_fraction`, `invalid_unclassified_fraction`, `nodata_fraction`).
- **Temporal Intersection (`97.23%`):** Even at `<0.01%` scene cloud cover, excluding `SCL 2` cast shadows and `SCL 7` unclassified fringes leaves `98.04%` valid AOI pixels in `t1` and `97.66%` in `t2`, with `97.23%` (`30,313` px / `1,212.52 ha`) overlapping cleanly across both dates. Coverage is explicitly labeled **SCL-valid observation coverage (not guaranteed cloud-free)**.
- **Denominator Stability Guard:** `normalized_difference` enforces `a >= 0.0`, `b >= 0.0`, and `(a + b) >= 0.005` (`MIN_INDEX_DENOMINATOR`) to avoid noisy `-1.0 / +1.0` division spikes over ultra-dark water (`NDMI` has `357` dark-water pixels `< 0.02` in `t1`, with `denominator_min = 0.01255`, still cleanly above `0.005`).

---

## 4.7 Model Integration & Verification Boundaries

The inherited `models/bluecarbon_v2.pt` checkpoint (`U-Net`, `resnet34` encoder, SHA-256 `b486a9f0...`) validated cleanly in Milestone 1 on **synthetic test fixtures** matching its 25-channel contract (`FEATURE_NAMES_ANC_RADAR`):
- 10 Sentinel-2 bands (`B2..B12`), 4 indices (`NDVI`, `NDWI`, `MNDWI`, `NDMI`),
- `ELEV` (NASADEM 30 m), `TIDAL` (Murray et al. tidal probability),
- 6 clear-water seasonal composite/log-ratio bands (`B2_CLEAR..LN_B3_B4_CLEAR`), and
- 3 Sentinel-1 C-band SAR channels (`S1_VV`, `S1_VH`, `S1_VH_VV`).

Because single-date Sentinel-2 L2A STAC acquisitions lack Sentinel-1 SAR, elevation, tidal layers, and seasonal composites—and V1 explicitly forbids Google Earth Engine dependencies or substituting synthetic zero arrays—`inference_service.py` records `model_status = "UNAVAILABLE_MISSING_INPUTS"` along with the exact missing features. Passing Milestone 1 synthetic tensor tests proves software/weight deserialization only; it is never misrepresented as real-site habitat classification accuracy at Ansure Creek.

---

## 4.8 Evidence Integrity vs. Scientific Validity

`manifest_service.py` records a canonical sorted-JSON file (`sort_keys=True, separators=(",", ":")`) containing project/boundary references, sanitized `OBSERVED` STAC metadata, software package versions, spectral summaries, model status, warnings, and SHA-256 digests + byte sizes for every raw GeoTIFF, derived GeoTIFF, RGBA overlay, and the final PDF (`31` artifacts total). `MonitoringRun.manifest_sha256` stores the top-level digest in SQLite.

**Critical Distinction:** Re-running `POST .../verify` proves cryptographic byte-for-byte integrity relative to the point of manifest creation; it detects post-run tampering (`HASH_MISMATCH`) or missing files (`MISSING`). It does **not** verify ground truth or scientific accuracy—hence every output remains anchored in documented inputs, QC metrics, and explicit limitations.

---

## 4.9 Engineering & Scientific Limitations

- Provisional research AOI (`1,247.18 ha`) mixes mangroves with tidal water and ~48% upland dry terrain.
- Two single-date snapshots (`2023-12-30`, `2025-12-29`) remain sensitive to unmodeled tidal height at `~05:44 UTC`.
- 20 m common resolution introduces mixed pixels along narrow creek margins.
- No ground-level field plots (`FieldTrace`), formal methodology accounting (`CarbonCore`), or live browser DOM/WebGL inspection (`DevToolsActivePort` unavailable) are complete in V1.

---

## 4.10 Future Architectural Extensibility

Because STAC acquisition, windowed raster IO, boundary versioning, RBAC, PDF reporting, and SHA-256 manifests are decoupled from ecological index formulas, extending BlueCarbon Sentinel to new mangrove sites—or later adding separate scientific pipelines for **seagrass** (water-column optical correction) or **salt marsh** ecosystems—can reuse the exact project/acquisition/manifest backbone without polluting ecosystem-specific science.
