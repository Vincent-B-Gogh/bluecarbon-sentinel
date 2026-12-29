# Ansure Creek — Exploratory U-Net Model Evaluation & Spatial Disagreement

**Release:** BlueCarbon Sentinel V1.3
**Site:** Ansure Creek, Ratnagiri, Maharashtra, India (`16.576° N, 73.384° E`, provisional AOI `1,247.18 ha`)
**Model Artifact:** `models/bluecarbon_v2.pt` (`Unet` / `resnet34`, 25 channels, `FEATURE_NAMES_ANC_RADAR`)
**Target Observation:** `S2B_43QCU_20251229_0_L2A` + `S1A_IW_GRDH_1SDV_20251228T005539` (`-1` day delta)
**External Comparison Reference:** Global Mangrove Watch (`GMW`) `v4.1.12` (`2025`, ~30 m, `CC-BY-4.0`, `10.5281/zenodo.21346457`)

> **Critical Methodological Distinction:** All metrics in this document measure **exploratory agreement with the GMW v4.1.12 reference product**, NOT independently validated local accuracy. Neither `models/bluecarbon_v2.pt` (trained on `GMW v3 ∩ ESA WorldCover`) nor `GMW v4.1.12` constitutes field-verified ground truth at Ansure Creek. Current local validation status: **`LOCAL_FIELD_VALIDATION_UNAVAILABLE`**.

---

## 1. Reconciling Native 10 m vs. 30 m Comparison-Grid Area

In V1.2, two different mangrove areas were reported:
- **Native 10 m U-Net prediction grid (`EPSG:32643`, `0.01 ha/px`):** `12.10 ha` (`1,210` mangrove pixels out of `121,766` valid 10 m pixels / `1,217.66 ha`).
- **30 m comparison grid (`EPSG:32643`, `0.09 ha/px`, `Resampling.mode`):** `14.94 ha` (`10.26 ha` both + `4.68 ha` U-Net-only = `166` pixels out of `13,754` valid compared pixels / `1,237.86 ha`).

**Cause of the `+2.84 ha` difference:**
1. **`Resampling.mode` block aggregation:** Each 30 m comparison cell aggregates a `3 × 3` block of 10 m U-Net pixels (`0.09 ha`). In narrow linear creek-fringe blocks or tie-breaking blocks where mangrove ties or outnumbers individual alternative classes, mode aggregation expands class `1` footprint slightly beyond the native 10 m pixel sum.
2. **Valid-mask / nodata boundary differences:** Native 10 m valid coverage (`1,217.66 ha`) excludes `SCL`-invalid pixels individually, whereas the 30 m comparison grid intersects mode-resampled U-Net predictions with valid GMW `2025` cells (`1,237.86 ha`).
3. **Pixel-area quantization:** Native pixels represent `0.01 ha`; 30 m pixels represent `0.09 ha`.

`backend/app/services/ecowatch/evaluation_service.py` now reports both grids explicitly and never forces the values to match artificially.

---

## 2. Binary Confusion Matrix & Exploratory Agreement (Common 30 m Grid)

Computed strictly from exact integer pixel counts on `valid_cmp` (`13,754` valid pixels = `1,237.86 ha`, `TP + FP + FN + TN = 13,754`):

| Category | 30 m Pixel Count | Area (ha) | Meaning |
|---|---:|---:|---|
| `TP` (`AGREEMENT_MANGROVE`) | `114` | `10.26` | Both U-Net and GMW 2025 indicate mangrove |
| `FP` (`UNET_MANGROVE_ONLY`) | `52` | `4.68` | U-Net predicts mangrove; GMW 2025 does not |
| `FN` (`GMW_MANGROVE_ONLY`) | `151` | `13.59` | GMW 2025 maps mangrove; U-Net predicts non-mangrove |
| `TN` (`AGREEMENT_NON_MANGROVE`) | `13,437` | `1,209.33` | Both indicate non-mangrove |

**Derived Exploratory Metrics (vs. GMW v4.1.12, NOT local ground-truth accuracy):**
- **Intersection over Union (IoU / Jaccard):** `0.3596` (`114 / 317`)
- **Dice / F1 Score:** `0.5290` (`228 / 431`)
- **Reference-Positive Precision:** `0.6867` (`114 / 166`)
- **Reference-Positive Recall:** `0.4302` (`114 / 265`)
- **Specificity:** `0.9961` (`13,437 / 13,489`)
- **Balanced Accuracy:** `0.7132`
- **Overall Pixel Agreement:** `0.9852` (`98.52%`) — **heavily inflated by the `98.07%` non-mangrove class dominance and NOT suitable as the primary metric.**

---

## 3. Model Confidence Semantics & Limitations

- `predict_array()` returns the maximum 3-way flip-TTA softmax output scaled to `0–100%`.
- These values are **uncalibrated relative model confidence scores**, NOT calibrated probabilities of correctness.
- High mean overall confidence (`98.08%`, median `99.72%`) is driven by easy upland `Other land` (`91.49%` of valid AOI area); `Mangrove` predictions carry substantially lower confidence (`mean 78.15%`, `median 80.98%`).
- `evaluation_service.py` computes confidence distributions by predicted habitat class, by 30 m disagreement stratum, and across sensitivity thresholds (`50%`–`90%`) without altering model weights.
