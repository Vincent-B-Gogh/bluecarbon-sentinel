# BlueCarbon U-Net (`models/bluecarbon_v2.pt`) — Authoritative Input Contract

**Target Geography:** Ansure Creek, Ratnagiri, Maharashtra, India (`16.5654° N, 73.3691° E`)
**Model Artifact:** `models/bluecarbon_v2.pt` (`Unet`, `resnet34` encoder, `CHECKPOINT_VERSION = 2`)
**Authoritative Source Code:** `src/bluecarbon/features.py`, `src/bluecarbon/predict.py`, `src/bluecarbon/model.py`, `src/bluecarbon/schema.py`, `src/bluecarbon/gee.py`

---

## 1. Checkpoint Structure & Inference Signature

Verified directly via `torch.load("models/bluecarbon_v2.pt", map_location="cpu", weights_only=False)`:

- **Architecture:** `segmentation_models_pytorch.Unet` with `resnet34` encoder (`in_channels = 25`, `classes = 7`).
- **Feature Ordering (`FEATURE_NAMES_ANC_RADAR`, length 25):**
  `['B2', 'B3', 'B4', 'B5', 'B6', 'B7', 'B8', 'B8A', 'B11', 'B12', 'NDVI', 'NDWI', 'MNDWI', 'NDMI', 'ELEV', 'TIDAL', 'B2_CLEAR', 'B3_CLEAR', 'B4_CLEAR', 'B8_CLEAR', 'LN_B2_B3_CLEAR', 'LN_B3_B4_CLEAR', 'S1_VV', 'S1_VH', 'S1_VH_VV']`
- **Output Classes (`src/bluecarbon/schema.py`):**
  `0: water`, `1: mangrove`, `2: saltmarsh`, `3: seagrass`, `4: tidal_flat`, `5: other_land`, `6: freshwater`; `255 = IGNORE_INDEX`.
- **Per-Feature Standardization (`Normalizer`):** Baked into checkpoint (`normalizer["mean"]`, `normalizer["std"]`, float32 length 25): `(feat - mean) / (std + 1e-6)`.
- **Class Bias:** `[0.0, 0.0, 0.0, -0.25, 0.0, 0.0, 0.0]` applied during `predict_array` (`prob * exp(class_bias)`, re-normalized).
- **Tile / TTA Inference (`src/bluecarbon/predict.py`):** `256 × 256` tiles with `64` overlap, smooth Hann blending window, and 3-way flip TTA (`id`, `flip(-1)`, `flip(-2)`). If `H < 256` or `W < 256`, `predict_array` reflect-pads internally before cropping back to `(H, W)`.
- **Valid Mask (`valid_mask(bands)`):** Requires all 10 `S2_BANDS` finite (`np.isfinite`) AND not all zero (`(bands != 0).any(axis=0)`). Pixels failing this mask are forced to `IGNORE_INDEX = 255`.

---

## 2. Complete 25-Channel Feature Matrix

All formulas and clipping constants below match `src/bluecarbon/features.py` and `src/bluecarbon/gee.py` verbatim. Wait: `compute_features(bands, S2_BANDS, anc, features)` expects:
- `bands` (`float32` `(10, H, W)` in reflectance `[0..1]` when `max <= 2.0`, or scaled `uint16` `[0..10000]` divided by `10000.0`).
- `anc` (`float32` / `int16` `(10, H, W)`): `[elevation, tidal_prob, abs_lat, B2_clear, B3_clear, B4_clear, B8_clear, depth, s1_vv, s1_vh]`. Note `anc[2]` (`abs_lat`) and `anc[7]` (`depth`) are skipped by `FEATURE_NAMES_ANC_RADAR`, so `USE_DEPTH_FEATURE = False`.

| Ch | Exact Name | Definition / Formula (`features.py`) | Source Product | Native Res. | Expected Units & Scaling | Normalizer Mean / Std (`ckpt`) |
|---:|---|---|---|---|---|---|
| 0 | `B2` | Sentinel-2 Blue reflectance `[0, 1]` | AWS Earth Search `sentinel-2-l2a` (`blue`) | 10 m | Surface reflectance (`DN*0.0001 + off`), BOA guard | `0.0661` / `0.0468` |
| 1 | `B3` | Sentinel-2 Green reflectance `[0, 1]` | AWS Earth Search `sentinel-2-l2a` (`green`) | 10 m | Surface reflectance | `0.0803` / `0.0537` |
| 2 | `B4` | Sentinel-2 Red reflectance `[0, 1]` | AWS Earth Search `sentinel-2-l2a` (`red`) | 10 m | Surface reflectance | `0.0628` / `0.0655` |
| 3 | `B5` | Sentinel-2 Red Edge 1 (705 nm) `[0, 1]` | AWS Earth Search `sentinel-2-l2a` (`rededge1`) | 20 m | Surface reflectance (bilinear -> target grid) | `0.0835` / `0.0739` |
| 4 | `B6` | Sentinel-2 Red Edge 2 (740 nm) `[0, 1]` | AWS Earth Search `sentinel-2-l2a` (`rededge2`) | 20 m | Surface reflectance (bilinear -> target grid) | `0.1175` / `0.1088` |
| 5 | `B7` | Sentinel-2 Red Edge 3 (783 nm) `[0, 1]` | AWS Earth Search `sentinel-2-l2a` (`rededge3`) | 20 m | Surface reflectance (bilinear -> target grid) | `0.1336` / `0.1259` |
| 6 | `B8` | Sentinel-2 NIR (842 nm) `[0, 1]` | AWS Earth Search `sentinel-2-l2a` (`nir`) | 10 m | Surface reflectance | `0.1346` / `0.1303` |
| 7 | `B8A` | Sentinel-2 Narrow NIR (865 nm) `[0, 1]` | AWS Earth Search `sentinel-2-l2a` (`nir08`) | 20 m | Surface reflectance (bilinear -> target grid) | `0.1411` / `0.1385` |
| 8 | `B11` | Sentinel-2 SWIR 1 (1610 nm) `[0, 1]` | AWS Earth Search `sentinel-2-l2a` (`swir16`) | 20 m | Surface reflectance (bilinear -> target grid) | `0.0930` / `0.1078` |
| 9 | `B12` | Sentinel-2 SWIR 2 (2190 nm) `[0, 1]` | AWS Earth Search `sentinel-2-l2a` (`swir22`) | 20 m | Surface reflectance (bilinear -> target grid) | `0.0612` / `0.0835` |
| 10 | `NDVI` | `(B8 - B4) / (B8 + B4)`, `[-1, 1]` (`_nd`) | Derived from aligned `B8`, `B4` | Target grid | Dimensionless (`|den|>1e-6`, else `0`) | `0.1226` / `0.4551` |
| 11 | `NDWI` | `(B3 - B8) / (B3 + B8)`, `[-1, 1]` | Derived from aligned `B3`, `B8` | Target grid | Dimensionless (McFeeters water index) | `0.0143` / `0.5393` |
| 12 | `MNDWI` | `(B3 - B11) / (B3 + B11)`, `[-1, 1]` | Derived from aligned `B3`, `B11` | Target grid | Dimensionless (Xu modified water index) | `0.1473` / `0.5148` |
| 13 | `NDMI` | `(B8 - B11) / (B8 + B11)`, `[-1, 1]` | Derived from aligned `B8`, `B11` | Target grid | Dimensionless (canopy moisture) | `0.1794` / `0.2124` |
| 14 | `ELEV` | `clip(elevation_m, -10, 60) / 60.0` | NASADEM `NASADEM_HGT/001` (Planetary Computer `nasadem`) | ~30 m (1 arcsec) | Metres (EGM96 geoid), scaled `[-0.167, 1.0]` | `-0.0607` / `0.2197` |
| 15 | `TIDAL` | `clip(twprobability_end, 0, 100) / 100.0` | Murray et al. (2022) `twprobabilityEnd` (2019, `v1-0-1`) | 30 m | Probability `% [0, 100]` -> `[0.0, 1.0]` | `0.2519` / `0.3371` |
| 16 | `B2_CLEAR` | Clearest-20% NIR multi-date median `B2` `[0, 1]` | AWS Earth Search 2025 `sentinel-2-l2a` (`blue`, SCL `{4,5,6}`) | 10 m | `int16 (refl*1e4) -> [0, 1]` | `0.0494` / `0.0410` |
| 17 | `B3_CLEAR` | Clearest-20% NIR multi-date median `B3` `[0, 1]` | AWS Earth Search 2025 `sentinel-2-l2a` (`green`, SCL `{4,5,6}`) | 10 m | `int16 (refl*1e4) -> [0, 1]` | `0.0606` / `0.0492` |
| 18 | `B4_CLEAR` | Clearest-20% NIR multi-date median `B4` `[0, 1]` | AWS Earth Search 2025 `sentinel-2-l2a` (`red`, SCL `{4,5,6}`) | 10 m | `int16 (refl*1e4) -> [0, 1]` | `0.0451` / `0.0599` |
| 19 | `B8_CLEAR` | Clearest-20% NIR multi-date median `B8` `[0, 1]` | AWS Earth Search 2025 `sentinel-2-l2a` (`nir`, SCL `{4,5,6}`) | 10 m | `int16 (refl*1e4) -> [0, 1]` | `0.0950` / `0.1124` |
| 20 | `LN_B2_B3_CLEAR` | `clip(ln(B2_CLEAR + 1e-3) - ln(B3_CLEAR + 1e-3), -3, 3)` | Derived from aligned `B2_CLEAR`, `B3_CLEAR` | Target grid | Log ratio (Lyzenga/Stumpf water-column invariant) | `-0.1841` / `0.3744` |
| 21 | `LN_B3_B4_CLEAR` | `clip(ln(B3_CLEAR + 1e-3) - ln(B4_CLEAR + 1e-3), -3, 3)` | Derived from aligned `B3_CLEAR`, `B4_CLEAR` | Target grid | Log ratio | `0.6617` / `0.8382` |
| 22 | `S1_VV` | `(clip(vv_dB, -30, 5) + 30) / 35.0` | Planetary Computer `sentinel-1-rtc` (`vv` -> `10*log10(γ0)`) | 10 m | `dB * 100` in `anc[8]` -> normalized `[0, 1]` | `0.4212` / `0.1595` |
| 23 | `S1_VH` | `(clip(vh_dB, -35, 0) + 35) / 35.0` | Planetary Computer `sentinel-1-rtc` (`vh` -> `10*log10(γ0)`) | 10 m | `dB * 100` in `anc[9]` -> normalized `[0, 1]` | `0.3438` / `0.1985` |
| 24 | `S1_VH_VV` | `clip(vh_dB - vv_dB, -20, 5) / 20.0` | Derived from `S1_VH`, `S1_VV` (`dB`) | Target grid | Polarization ratio in dB, normalized `[-1, 0.25]` | `-0.3854` / `0.1156` |

---

## 3. Critical Alignment, Radiometry, and Training-vs-Inference Notes

1. **Sentinel-2 Spatial Resolution vs. Training (`10 m` vs `20 m`):**
   Training (`configs/default.yaml`) sampled all layers onto a **10 m** local UTM grid (`imagery.scale_m: 10`), using 10 m Sentinel-2 bands (`B2,B3,B4,B8`), bilinearly resampled 20 m red-edge/SWIR bands (`B5,B6,B7,B8A,B11,B12`), 10 m Sentinel-1, and 30 m NASADEM/Murray ancillary layers. Running `models/bluecarbon_v2.pt` on a **10 m UTM grid (`EPSG:32643`)** preserves exact convolutional spatial receptive-field scale (`256 × 256` = `2.56 km × 2.56 km`) matching training! However, 30 m ancillary inputs (`ELEV`, `TIDAL`) and 20 m Sentinel-2 bands (`B5..B12`) carry coarser intrinsic spatial detail (bilinearly interpolated onto the 10 m inference grid) and must never be misrepresented as true 10 m measurements.
2. **Sentinel-1 Linear RTC vs. GEE `COPERNICUS/S1_GRD` Log-Scaled dB:**
   `src/bluecarbon/gee.py::radar_image` uses GEE `COPERNICUS/S1_GRD` (`IW`, `VV+VH`), which GEE serves in **decibels (`dB`)** scaled by `100` (`int16`). Planetary Computer `sentinel-1-rtc` serves linear radiometrically terrain-corrected `float32` backscatter (`> 0`), so converting `10.0 * np.log10(linear)` yields physical backscatter in `dB` matching GEE `S1` distribution (`VV p50 = -9.37 dB` -> `( -9.37 + 30 ) / 35 = 0.589`, `VH p50 = -16.09 dB` -> `( -16.09 + 35 ) / 35 = 0.540`, `VH - VV = -6.72 dB` -> `-0.336`, directly aligned with the checkpoint normalizer means `0.421`, `0.344`, `-0.385`!). Temporal median over recent IW passes (or the `2025-12-28` coincident pass, 1 day prior to `2025-12-29`) should be documented with exact acquisition IDs and calibration difference (`RTC γ0` vs `GRD σ0`).
3. **Clear-Water Composite (`B*_CLEAR`):**
   `src/bluecarbon/gee.py::clear_water_composite` selects Cloud Score+ clear observations over the period, finds the per-pixel 20th percentile of `B8` (`NIR`), takes the median across scenes where `B8 <= B8_p20`, and falls back to the all-clear median where too few observations fall under the cutoff. Reproducing this from AWS Earth Search 2025 `sentinel-2-l2a` scenes filtered by `SCL ∈ {4, 5, 6}` matches the exact physical definition (with `earthsearch:boa_offset_applied` guard!).
4. **Independence Caveat vs. GMW:**
   `ckpt["extra"]["training_data"]` states `models/bluecarbon_v2.pt` was trained using **WorldCover ∩ GMW v3** as training labels across 71 global sites (with Ratnagiri/Ansure Creek NOT among the 5 held-out estuaries). Consequently, comparing predictions against **GMW v4.1.12** is an exploratory reference comparison—not an independent local validation.
