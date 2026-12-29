# BlueCarbon Sentinel — Interview & Demonstration Guide

**Navigation:** [README](../README.md) · [Technical Project Overview](PROJECT_OVERVIEW.md) · [EcoWatch V1 Spec](architecture/ECOWATCH_V1.md) · [Ansure Creek Feasibility](research/ANSURE_CREEK_FEASIBILITY.md)

---

## 1. 60-Second Project Introduction

> "BlueCarbon Sentinel is a geospatial environmental Monitoring, Reporting, and Verification (MRV) platform I built on top of an open-source Sentinel-2 ML foundation (`BlueCarbon-AI`), refactored into a production-style FastAPI + React + MapLibre modular monolith. Focused initially on mangrove monitoring at Ansure Creek, Maharashtra, a user uploads a GeoJSON project boundary, searches real Sentinel-2 Level-2A scenes via AWS Earth Search STAC, streams only the AOI-clipped Cloud-Optimized GeoTIFF windows, runs multi-date radiometric preprocessing and cloud masking to compute `NDVI`, `NDMI`, and temporal deltas, and generates a ReportLab PDF report plus a canonical SHA-256 evidence manifest that can detect file tampering."

---

## 2. 3-Minute Technical Walkthrough

1. **Architecture & Boundaries:** Start with a modular monolith—FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, and SQLite with strict `PRAGMA foreign_keys=ON`—paired with a React 19 + TypeScript + MapLibre GL JS client using cookie sessions and server-side RBAC (`ADMIN`, `OWNER`, `FIELD_RESEARCHER`, `REVIEWER`). GeoJSON uploads go through Shapely topology validation and `pyproj.Geod` WGS84 geodesic measurement into immutable boundary versions.
2. **Real Satellite Processing (`EcoWatch`):** Rather than downloading 800 MB full Sentinel-2 scenes, `acquisition_service.py` streams only the bounding window intersecting the project AOI from AWS Earth Search COGs. Bands are projected onto a snapped `20 m` UTM grid (`EPSG:32643`) matching `B11` and `SCL`, with average resampling for 10 m optical bands, bilinear for 20 m SWIR, and strictly nearest-neighbor for categorical `SCL` (`{4 Vegetation, 5 Non-vegetated, 6 Water}`).
3. **Scientific Rigor & Integrity:** During live QA over Ansure Creek (`2023-12-30` vs. `2025-12-29`), we caught and fixed a real STAC `earthsearch:boa_offset_applied` double-offset anomaly that had been collapsing median NDVI to `1.0000`. We also refuse to run the inherited 25-feature U-Net (`models/bluecarbon_v2.pt`) on synthetic zeros—honestly surfacing `UNAVAILABLE_MISSING_INPUTS` while guaranteeing 31/31 SHA-256 manifest verification across all generated GeoTIFFs, PNG overlays, and PDFs.

---

## 3. 5-Minute Live Demonstration Sequence

1. **Sign In & Project Boundary (`Projects`):**
   - Start backend (`uvicorn`) and frontend (`vite`), sign in via HttpOnly cookie auth, open the Ansure Creek project, and show `Project Geography` (`1,247.18 ha` WGS84 geodesic AOI rendered in MapLibre, version history `v1`, and GeoJSON export). Point out the explicit distinction between the provisional research AOI (`1,247.18 ha`) and the ~23.22 ha notified Reserved Forest parcel.
2. **STAC Discovery (`EcoWatch`):**
   - Search `sentinel-2-l2a` from `2023-12-01` to `2025-12-31` (`<= 5%` scene cloud). Highlight sanitized metadata (`OBSERVED` provenance badge, MGRS `43QCU`, PB `05.10` / `05.11`, zero remote asset URLs leaked to the browser) and select `S2B_43QCU_20231230_0_L2A` (`t1`) and `S2B_43QCU_20251229_0_L2A` (`t2`).
3. **MapLibre Overlays & Spectral Comparison:**
   - Open the completed run, switch between `t1 True Color` (`OBSERVED`), `t2 NDVI` (`DERIVED`), `ΔNDVI (t2 - t1)`, and `Valid Mask`, and adjust opacity.
   - Show the SCL stratum table (`4 Vegetation`: NDVI `0.6824 → 0.6866`; `6 Water`: NDVI `-0.4182 → -0.3495`), highlighting why separating water from vegetation matters and why `ΔNDVI = +0.0136` / `ΔNDMI = +0.0615` indicate spectral condition change, not verified restoration.
4. **Model Status, PDF Report & Cryptographic Verification:**
   - Show `Inherited Habitat Classification Model Status` (`UNAVAILABLE_MISSING_INPUTS` with checkpoint SHA-256 `b486a9f0...`), download the ReportLab PDF (`report.pdf`) and canonical `manifest.json`, and click **Verify Evidence Integrity** (`31 / 31 artifacts VALID`). (Optionally show `test_ecowatch.py` tampering a GeoTIFF byte to trigger `HASH_MISMATCH`.)

---

## 4. Core Workflow Diagram

```mermaid
flowchart LR
    B["GeoJSON AOI v1<br/>(EPSG:4326, 1247.18 ha)"] --> S["AWS Earth Search STAC<br/>(S2B 2023-12-30 & 2025-12-29)"]
    S --> W["Windowed COG Read<br/>+ Raw SHA-256"]
    W --> P["UTM 20m Grid EPSG:32643<br/>Offset Guard + SCL 4/5/6"]
    P --> I["NDVI & NDMI + Δ(t2 - t1)<br/>over 97.23% Intersection"]
    I --> R["PDF Report (305 KB)<br/>+ MapLibre PNGs"]
    R --> V["Canonical manifest.json<br/>31/31 SHA-256 Verified"]
```

---

## 5. Summary of Scientific Methodology & Key Engineering Decisions

- **Methodology:** Single-application reflectance scaling (`DN * scale + offset`, overriding `offset=0.0` when `earthsearch:boa_offset_applied=True`); common `20 m` UTM grid (`EPSG:32643`); strict SCL `{4, 5, 6}` masking; non-negative reflectance and denominator `>= 0.005` stability rule; valid-pixel intersection (`mask_t1 & mask_t2`) before temporal subtraction.
- **Decisions:**
  1. Preserved `src/bluecarbon/`, `models/`, and `app/streamlit_app.py` untouched rather than rewriting verified scientific code.
  2. Separated declared `Project.area_ha` from `ProjectBoundary.calculated_area_ha` (`pyproj.Geod`) and prevented overwrites via immutable boundary versions.
  3. Built a `StacProvider` protocol cleanly decoupling AWS Earth Search so Planetary Computer or Copernicus providers can be swapped in without altering raster processing.
  4. Reprojected generated RGBA overlays into `EPSG:3857` for accurate MapLibre `image` source alignment while keeping analytical GeoTIFFs in native UTM `EPSG:32643`.

---

## 6. Five Real Technical Challenges & How They Were Solved

1. **STAC Metadata vs. COG Pixel Double-Offset Bug (`Median NDVI = 1.0`):** AWS Earth Search items set `earthsearch:boa_offset_applied = True` while still listing `raster:bands[].offset = -0.1`. Applying `-0.1` again turned ~80% of valid red reflectances negative, clamping them to `0.0` and pinning NDVI to `1.0`. **Solution:** Inspect `boa_offset_applied`, force `offset = 0.0` when already applied, remove blind `0.0` clamping in QC checks, and add regression tests for both states.
2. **Preventing Huge Full-Scene Satellite Downloads:** Full MGRS Sentinel-2 L2A scenes exceed ~800 MB across bands. **Solution:** Reproject the project GeoJSON into source COG CRS and issue `rasterio.windows.from_bounds` reads padded by 2 pixels—downloading only ~300–500 KB per epoch over HTTP range requests.
3. **UTM Analytical Precision vs. Web-Mercator Map Alignment:** Analysis requires equal-area metric pixels (`20 m` in `EPSG:32643`), whereas MapLibre GL JS renders Web Mercator (`EPSG:3857`). **Solution:** Compute all GeoTIFFs and statistics on the snapped UTM grid, then warp visual RGBA PNGs to `EPSG:3857` with exact transformed WGS84 corner bounds.
4. **Honest Gating of `models/bluecarbon_v2.pt`:** The checkpoint loads cleanly in PyTorch, but needs 25 multi-sensor features (NASADEM elevation, Murray tidal probability, clear-water seasonal ratios, Sentinel-1 SAR). **Solution:** Keep inference cleanly gated (`UNAVAILABLE_MISSING_INPUTS`) instead of passing zeros, preserving scientific honesty.
5. **Security Around Remote Asset URLs & Storage Traversal:** Exposing STAC signed asset URLs or filesystem paths leaks credentials/topology. **Solution:** Strip `href` from API schemas via Pydantic, resolve all local artifacts through `Path.resolve()` containment checks and layer whitelists, and gate every download behind RBAC cookie auth.

---

## 7. Limitations to Acknowledge Upfront

- Provisional research AOI (`1,247.18 ha`) mixes creek mangroves with ~48% dry upland and aquaculture ponds and is not the ~23.22 ha Reserved Forest parcel.
- Two single dates (`~05:44 UTC`) are still subject to unmodeled tidal-stage differences along intertidal mudflats.
- Sentinel-2 spectral indices measure condition only—never biomass, species composition, or certified carbon removals.
- Browser WebGL visual check via `chrome_devtools` could not execute locally (Vite proxy API smoke check and PNG inspection verified alignment).

---

## 8. Technical Interview Questions & Grounded Answer Outlines

1. **Why use STAC + PySTAC Client instead of downloading pre-packaged ZIPs or calling Google Earth Engine?**
   *Outline:* STAC provides vendor-neutral spatial/temporal/cloud search and standardized asset metadata across public COGs. Avoiding GEE keeps V1 free of proprietary cloud runtime dependencies and hidden server-side compositing; the `StacProvider` protocol lets us swap AWS Earth Search for Planetary Computer cleanly.
2. **How do Cloud-Optimized GeoTIFFs (COGs) enable fast local windowed processing in FastAPI?**
   *Outline:* COGs organize internal tiles and IFD headers so GDAL/`rasterio` can fetch only the byte ranges overlapping the AOI (`Window` from `from_bounds`), reducing I/O from ~800 MB to <1 MB per band without copying whole MGRS tiles.
3. **Why did Sentinel-2 L2A Processing Baseline `>= 04.00` cause a `Median NDVI = 1.0` anomaly in V1 QA, and how did you fix it?**
   *Outline:* ESA shifted PB `>= 04.00` BOA reflectance by `+1000` DN (`offset = -0.1`), but AWS Earth Search COGs set `earthsearch:boa_offset_applied = True` (already baked out) while leaving `offset = -0.1` in `raster:bands`. Double-subtracting pushed ~80% of low `B04` pixels negative, clamping them to `0.0` so `(NIR - 0)/(NIR + 0) = 1.0`. Reading `boa_offset_applied` fixed `offset = 0.0` (`NDVI` median normalized to `0.4159` / `0.4460`).
4. **What is the physical difference between NDVI and NDMI in a mangrove estuary?**
   *Outline:* `NDVI = (B08 - B04)/(B08 + B04)` responds to chlorophyll red absorption and cellular NIR scattering (canopy greenness). `NDMI = (B08 - B11)/(B08 + B11)` contrasts NIR against 1.61 µm SWIR moisture absorption (foliage/surface water content). In Ansure Creek, water scores negative NDVI (`-0.4182`) and positive NDMI (`+0.2779`).
5. **Why did you change SCL acceptance from `{4, 5, 6, 7, 11}` to `{4, 5, 6}`, and why not call coverage "cloud-free"?**
   *Outline:* SCL `7` (`Unclassified`, 561–662 AOI pixels) and `11` (`Snow/Ice`) represent ambiguous/irrelevant classifications, while `2` (`Cast shadows`) and `3` (`Cloud shadows`) distort radiometry. Accepting only `{4 Vegetation, 5 Non-vegetated, 6 Water}` keeps coastal land/water targets while excluding shadows/clouds/unclassified; because SCL automated masks have finite commission/omission error, we label it *SCL-valid observation coverage*.
6. **How do you handle mixing 10 m (`B04`, `B08`) and 20 m (`B11`, `SCL`) Sentinel-2 bands?**
   *Outline:* Both are snapped to a common `20 m` UTM grid (`EPSG:32643`). `B04`/`B08` use `Resampling.average` (conserving energy across four 10 m pixels), `B11` uses `Resampling.bilinear`, and categorical `SCL` strictly uses `Resampling.nearest` so discrete class IDs are never averaged into invalid numbers.
7. **Why enforce `MIN_INDEX_DENOMINATOR = 0.005` and non-negative reflectances in normalized differences?**
   *Outline:* Near-zero denominators over deep water or radiometric noise amplify small errors into extreme `±1.0` index spikes; negative band reflectance in `(A - B)/(A + B)` can even exceed `[-1, 1]` or invert sign. Guarding both produces clean `NaN` nodata propagation.
8. **Why compute area geodesically with `pyproj.Geod` instead of Shapely `.area` or UTM pixel counts alone?**
   *Outline:* Shapely `.area` on GeoJSON (`EPSG:4326`) computes square degrees, which are physically meaningless. `pyproj.Geod(ellps="WGS84")` measures true ellipsoidal polygon area (`1,247.18 ha`) independent of UTM zone distortion, whereas raster pixel counts (`30,313 × 0.04 ha`) quantify aligned `20 m` pixel coverage.
9. **How is temporal comparison computed so cloud shadows don't create false change?**
   *Outline:* Both dates must pass SCL `{4, 5, 6}` and valid radiometry individually, and `ΔI = I_t2 - I_t1` is computed strictly over the per-pixel boolean intersection `valid_mask_t1 & valid_mask_t2` (`97.23%` of Ansure Creek AOI).
10. **Why is positive `ΔNDVI` or `ΔNDMI` not proof of mangrove restoration?**
    *Outline:* Spectral deltas capture canopy/moisture condition across the whole provisional AOI—including tidal height shifts (`~05:44 UTC`), upland agriculture greenness, aquaculture ponds, and seasonal moisture (`ΔNDMI = +0.0615` across both water and upland in Dec 2023 vs Dec 2025). Confirming ecological restoration requires multi-sensor/high-res extent mapping, field plots, and baseline control.
11. **Why does `models/bluecarbon_v2.pt` report `UNAVAILABLE_MISSING_INPUTS` despite passing Milestone 1 inference tests?**
    *Outline:* Milestone 1 proved checkpoint deserialization (`resnet34` U-Net) on a synthetic 25-channel tensor matching `FEATURE_NAMES_ANC_RADAR`. Real-site inference requires NASADEM `ELEV`, Murray `TIDAL`, seasonal clear-water ratios, red-edge/SWIR2 bands, and Sentinel-1 SAR (`S1_VV`, `S1_VH`, `S1_VH_VV`), which single-date Sentinel-2 L2A STAC queries do not contain. We refuse to pass zeros.
12. **Why choose a FastAPI modular monolith + SQLite over microservices + PostGIS for V1?**
    *Outline:* Bounded single-project AOI processing (`<= 25,000 ha`), clean SQLAlchemy repository boundaries, and local-first reproducibility require zero distributed queues or external DB servers, while remaining portable to PostgreSQL/PostGIS and background workers later.
13. **How do versioned project boundaries protect historical monitoring runs?**
    *Outline:* `ProjectBoundary` enforces `UniqueConstraint("project_id", "version")` and never edits or deletes prior versions. Each `MonitoringRun` foreign-keys the exact `boundary_id` and `boundary_version` used, preventing retroactive boundary changes from invalidating stored statistics or manifests.
14. **How does SHA-256 manifest verification work, and what are its limits?**
    *Outline:* Every raw COG window, derived GeoTIFF/PNG, and PDF report is hashed (`sha256_file`), serialized deterministically (`sort_keys=True`), and fingerprinted as `manifest_sha256` in SQLite. Re-verification re-hashes every path inside whitelisted run storage to catch `HASH_MISMATCH` or `MISSING`. Crucially, it proves data integrity since generation—not environmental truth.
15. **How did you secure authentication, uploads, and private raster storage against common web vulnerabilities?**
    *Outline:* `Argon2id` password hashing, high-entropy hashed tokens in SQLite (`HttpOnly`, `SameSite=Lax`), `Origin`/`Referer` CSRF validation, strict RBAC (`REVIEWER` cannot launch runs), Pydantic validation with size/topology/coordinate caps on GeoJSON uploads, `Path.resolve()` traversal guards, and layer allowlists (`ALLOWED_LAYER_FILES`).
