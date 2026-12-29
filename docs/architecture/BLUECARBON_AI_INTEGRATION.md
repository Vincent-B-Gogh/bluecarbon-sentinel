# BlueCarbon-AI Scientific Engine Integration Audit (P0)

## 1. Ownership & Attribution
- **Inherited scientific foundation:** `src/bluecarbon/` and `models/bluecarbon_v2.pt` originate from **BlueCarbon-AI** (MIT License, Copyright © 2025–2026 Yanick Sanchez).
- **BlueCarbon Sentinel original contribution:** FastAPI orchestration, React/MapLibre Ocean Observatory UI, project/boundary versioning, GMW v4.1.12 reference comparison, FieldTrace review workflow, canonical SHA-256 manifests, and PDF evidence reporting.
- Inherited models, pretrained weights, and upstream datasets are preserved unmodified and credited explicitly.

## 2. Pretrained Model Inventory
| Artifact | Status | Details |
| --- | --- | --- |
| `models/bluecarbon_v2.pt` | **Available & Verified** | `49,141,051` bytes · SHA-256 `b486a9f010ef6a2431220a5e0fe053978aab265c7b127d614dbae28d5729ae69` · Architecture: `Unet` (`resnet34` encoder) · Version `2` |
| `models/bluecarbon_v2.seagrass.json` | Available | `2,867,239` bytes · Auxiliary seagrass classifier artifact (not used in Ansure Creek mangrove pilot) |
| `models/model_report.json` | Available | `15,972` bytes · Upstream training benchmark report |

### Exact `bluecarbon_v2.pt` Input Contract (25 Features)
`['B2', 'B3', 'B4', 'B5', 'B6', 'B7', 'B8', 'B8A', 'B11', 'B12', 'NDVI', 'NDWI', 'MNDWI', 'NDMI', 'ELEV', 'TIDAL', 'B2_CLEAR', 'B3_CLEAR', 'B4_CLEAR', 'B8_CLEAR', 'LN_B2_B3_CLEAR', 'LN_B3_B4_CLEAR', 'S1_VV', 'S1_VH', 'S1_VH_VV']`

### Output Class Mapping (7 Classes)
`0: water`, `1: mangrove`, `2: saltmarsh`, `3: seagrass`, `4: tidal_flat`, `5: other_land`, `6: freshwater`

## 3. Carbon Methodology & Local Soil Data Check
- Inherited module: `src/bluecarbon/carbon.py` (Monte Carlo uncertainty using triangular distributions).
- Core library: `data/soil_carbon_cores.csv` (`2,515` rows total: `mangrove: 711`, `saltmarsh: 1,438`, `seagrass: 366`).
- **Ansure Creek (`16.5654° N, 73.3691° E`) check:** `local_soil(16.5654, 73.3691)` returned `{}` (< 8 measured cores within 100 km or 300 km).
- **Consequence:** Any standing stock calculation at Ansure Creek must fall back to **IPCC Tier 1 global default** (`mangrove: (436.0, 471.0, 510.0) t C/ha`, `source: "ipcc"`) and must **never** be represented as site-measured carbon or verified net removals.

## 4. Integration Status in BlueCarbon Sentinel

| Capability | Module | Backend Integrated | Executed on Ansure Creek |
| --- | --- | --- | --- |
| STAC discovery (Sentinel-2 L2A) | `stac_service.py` | Yes | Ready (requires live network run on DB project `cd2b428b-...`) |
| Radiometric preprocessing & SCL `{4,5,6}` mask | `preprocessing_service.py` | Yes | Ready |
| NDVI / NDMI & temporal change | `indices_service.py`, `change_service.py` | Yes | Ready |
| 25-feature U-Net input assembly | `model_input_service.py` | Yes | Ready |
| Exploratory `bluecarbon_v2.pt` inference | `inference_service.py` | Yes | Ready (7-class habitat + confidence GeoTIFF/PNG) |
| GMW v4.1.12 reference & stratification | `reference_service.py`, `stratification_service.py` | Yes | Local tile present in `backend/storage/reference/gmw/v4.1.12/` |
| Evaluation, disagreement & sample plan | `evaluation_service.py`, `sampling_service.py` | Yes | Ready |
| Canonical JSON manifest & SHA-256 verify | `manifest_service.py` | Yes | Ready |
| PDF monitoring report | `report_service.py` | Yes | Ready |
| Carbon screening (`bluecarbon.carbon`) | `src/bluecarbon/carbon.py` | **Not yet connected** | Not executed (IPCC Tier 1 fallback only at Ansure Creek) |
| Explainable findings & Investigation Queue | *(planned P6)* | **Not yet implemented** | Not executed |

## 5. Known Scientific Limitations
1. Training labels for `bluecarbon_v2.pt` derived mangrove targets from GMW v3 ∩ ESA WorldCover across 71 coastal sites; Ratnagiri/Ansure Creek was not part of the 5-site held-out benchmark.
2. Runtime Sentinel-1 RTC (`gamma0` dB) approximates upstream Earth Engine `S1_GRD` (`sigma0` dB).
3. Top-class softmax outputs represent relative model confidence, not calibrated probabilities.
4. No independent local field observations exist yet (`LOCAL_FIELD_VALIDATION_UNAVAILABLE`).
5. Local database projects (`73d644b4-...` and `cd2b428b-...`) currently have `0` persisted monitoring runs.
