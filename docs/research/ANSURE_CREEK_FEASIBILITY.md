# Ansure Creek (Ratnagiri, Maharashtra, India) — Study Area & Satellite Feasibility Assessment

**Assessment Date:** 2026-12-22
**Target Release:** BlueCarbon Sentinel V1.0 (EcoWatch)
**Target Geography:** Ansure Creek, Rajapur Taluka, Ratnagiri District, Maharashtra, India

---

## 1. Study Area & Boundary Classification

### Verified / Source-Derived Context
- **Geographic Reference (`SOURCE-DERIVED`):** Ansure village in Rajapur taluka, Ratnagiri district, Maharashtra is located near **16.5654° N, 73.3691° E** (Geographic.org / regional coastal records). The creek is a tidal estuarine system (~6.5 km long, ~250–300 m wide) along the Konkan coast north of Vijaydurg / Vaghotan (`16.5508° N, 73.3365° E`), supporting intertidal mudflats and mangrove species including *Avicennia marina*, *Rhizophora mucronata*, *Sonneratia caseolaris*, and *Acanthus ilicifolius*.
- **Legal Protection Context (`SOURCE-DERIVED`):** Approximately **23.22 ha** of mangrove land in Ansure Creek was notified as **Reserved Forest** under Section 3 of the Indian Forest Act, 1927 (Maharashtra Forest Department Mangrove Cell / CMPA Indo-German Biodiversity Programme pilot site).
- **Official Boundary Availability (`UNRESOLVED LIMITATION`):** Machine-readable, authoritative polygon shapefiles or GeoJSON coordinates for the exact 23.22 ha notified Reserved Forest parcel were not publicly downloadable from an authoritative Maharashtra Forest Department endpoint during this assessment.

### Provisional Research AOI Used in V1.0
- **Artifact:** [`data/fixtures/ansure_creek_provisional_aoi.geojson`](../../data/fixtures/ansure_creek_provisional_aoi.geojson)
- **Geometry:** WGS84 (`EPSG:4326`) bounding polygon `[73.362, 16.564, 73.406, 16.588]` (**1,247.18 ha** geodesic area, **14,703.5 m** perimeter via `pyproj.Geod(ellps="WGS84")`).
- **Derivation (`TECHNICAL OBSERVATION`):** Positioned around the Ansure village reference coordinate (`16.5654° N, 73.3691° E`) and verified directly against Sentinel-2 L2A `S2B_43QCU_20251229_0_L2A` NIR/Red/Green imagery (`NDWI > 0.05` tidal channel and `NDVI > 0.50` vegetated banks spanning `16.565° N–16.588° N`, `73.362° E–73.406° E`).
- **Mandatory Distinction (`ASSUMPTION / LIMITATION`):** This polygon is a **provisional research study area** encompassing both the tidal creek ecosystem and surrounding upland/agricultural margins. It is **not** an officially notified Maharashtra Forest Department Reserved Forest boundary, and its 1,247.18 ha extent must **never** be equated to the 23.22 ha legal Reserved Forest area or actual mangrove extent.

---

## 2. Sentinel-2 Level-2A Acquisition Feasibility

Two public STAC catalogues were queried directly using `pystac-client 0.9.1` on 2026-12-22 over `[73.32, 16.53, 73.40, 16.59]`:

| Provider | Endpoint | Collection | Access & Assets | Selection Decision |
|---|---|---|---|---|
| **AWS Earth Search** | `https://earth-search.aws.element84.com/v1` | `sentinel-2-l2a` | Public Cloud-Optimized GeoTIFFs (COGs) on S3 (`red` 10 m, `nir` 10 m, `swir16` 20 m, `scl` 20 m, `visual` 10 m). Includes explicit `raster:bands` `scale: 0.0001` and `offset: -0.1` for PB ≥ 04.00. No SAS token or credentials needed. | **Selected primary provider** |
| **Microsoft Planetary Computer** | `https://planetarycomputer.microsoft.com/api/stac/v1` | `sentinel-2-l2a` | Same MGRS tile `43QCU` observations (`B04`, `B08`, `B11`, `SCL`, `visual`), but requires SAS token signing (`planetary-computer` library) for Azure Blob COG reads. | Verified viable fallback |

### Verified Comparable Seasonal Scene Pair (MGRS Tile `43QCU`, EPSG:32643)

Konkan coast experiences heavy cloud cover during the southwest monsoon (June–September). Post-monsoon dry-season (late December) acquisitions provide nearly cloud-free, phenologically comparable conditions:

| Role | STAC Item ID | Acquisition Date (UTC) | Platform | Processing Baseline | Scene Cloud Cover | AOI Valid SCL Coverage |
|---|---|---|---|---|---|---|
| **Baseline (`t1`)** | `S2B_43QCU_20231230_0_L2A` | `2023-12-30` | `sentinel-2b` | `05.10` (`offset = -0.1`) | `0.001%` | **99.84%** (`31,127 / 31,177` 20 m pixels) |
| **Comparison (`t2`)** | `S2B_43QCU_20251229_0_L2A` | `2025-12-29` | `sentinel-2b` | `05.11` (`offset = -0.1`) | `0.010%` | **99.78%** (`31,108 / 31,177` 20 m pixels) |

- **Spatial & Sensor Consistency:** Both acquisitions are from **Sentinel-2B** on MGRS tile `43QCU` in native `EPSG:32643` (UTM Zone 43N), separated by 730 days (exact 2-year seasonal anniversary, minimizing sun-angle and seasonal phenology bias).
- **Licensing & Attribution:** Copernicus Sentinel-2 data (ESA), processed to Level-2A COGs by Element 84 / Sinergise on AWS Earth Search; attribution required.

---

## 3. Inherited Model (`models/bluecarbon_v2.pt`) Integration Feasibility

Inspection of `models/bluecarbon_v2.pt` (`Unet`, `resnet34` encoder) confirmed it requires **25 aligned input features**:
1. 10 Sentinel-2 bands (`B2`, `B3`, `B4`, `B5`, `B6`, `B7`, `B8`, `B8A`, `B11`, `B12`) + 4 indices (`NDVI`, `NDWI`, `MNDWI`, `NDMI`).
2. `ELEV` (NASADEM elevation) and `TIDAL` (Murray et al. tidal wetland probability).
3. Clear-water seasonal 20th-percentile composite layers (`B2_CLEAR`, `B3_CLEAR`, `B4_CLEAR`, `B8_CLEAR`, `LN_B2_B3_CLEAR`, `LN_B3_B4_CLEAR`).
4. **Sentinel-1 C-band SAR backscatter** (`S1_VV`, `S1_VH`, `S1_VH_VV`).

**Feasibility Verdict (`TECHNICAL OBSERVATION`):** Because V1.0 forbids Google Earth Engine dependencies and lacks local Sentinel-1 GRD radiometric terrain correction, NASADEM, and Murray tidal probability pipelines, **`models/bluecarbon_v2.pt` cannot be scientifically executed on single-date Sentinel-2 L2A STAC acquisitions without fabricating missing features**. In strict compliance with scientific integrity rules, EcoWatch V1.0 executes the full real-data Sentinel-2 L2A spectral preprocessing, NDVI/NDMI, and temporal change pipeline and records model status as `UNAVAILABLE_MISSING_INPUTS` with the exact missing features listed.

---

## 4. Residual Unresolved Limitations

1. **Tidal Stage Confounding:** Two single-date snapshots (Dec 30, 2023 and Dec 29, 2025) may correspond to different tidal heights at acquisition time (`~05:44 UTC`), affecting exposed mudflats vs. inundated creek margins and lower canopy edges (`NDMI` / `NDVI`).
2. **20 m Common Grid Resolution:** Native 20 m `swir16` (`B11`) and `scl` bands restrict comparable multi-index (`NDVI` + `NDMI`) analysis to a common **20 m** grid (`400 m²` / `0.04 ha` per pixel), meaning narrow creek fringes `< 20 m` wide exhibit mixed-pixel spectral effects.
3. **Spectral Condition != Verified Mangrove Change:** Positive or negative `ΔNDVI` / `ΔNDMI` over a provisional AOI reflects upland crop/seasonal/tidal/vegetation greenness and moisture changes as well as mangroves; it is **not** a verified mangrove area gain/loss measurement or carbon stock figure.
