# BlueCarbon Sentinel — Provenance & Ownership Matrix

**Project:** BlueCarbon Sentinel (`https://github.com/Vincent-B-Gogh/bluecarbon-sentinel`)  
**Created by:** Vincent  
**Branch:** `feature/bluecarbon-sentinel-mvp`  
**Audit Date:** 2026-12-24  

This document establishes a transparent boundary between what is **original** to BlueCarbon Sentinel, what is **inherited** from the MIT-licensed BlueCarbon-AI foundation, what has been **modified**, what is **integrated** from third-party datasets/services, and what remains **unverified** locally.

---

## Classification Key

| Category | Meaning |
|---|---|
| `ORIGINAL` | Independently designed and implemented for BlueCarbon Sentinel. |
| `INHERITED` | Preserved directly from upstream BlueCarbon-AI (`yanicksanchez14-creator/bluecarbon-ai`, MIT License, Copyright (c) 2025-2026 Yanick Sanchez). |
| `MODIFIED` | Inherited repository file updated for BlueCarbon Sentinel environment, configuration, or documentation. |
| `INTEGRATED` | Third-party external dataset, model library, STAC API, or open-source framework consumed at runtime. |
| `UNVERIFIED` | Requires independent local verification (e.g., local field ground truth or live WebGL browser check). |

---

## 1. Repository File & Subsystem Provenance

| Path / Subsystem | Classification | Origin / Author | Purpose & Notes |
|---|---|---|---|
| `src/bluecarbon/` | `INHERITED` | Yanick Sanchez (BlueCarbon-AI, MIT) | Unmodified scientific Python package (`features.py`, `model.py`, `predict.py`, `priors.py`, `schema.py`, `carbon.py`, `screen.py`, etc.). |
| `models/bluecarbon_v2.pt` | `INHERITED` | BlueCarbon-AI (MIT) + `segmentation-models-pytorch` / ImageNet ResNet-34 | Unmodified 25-feature U-Net checkpoint (`FEATURE_NAMES_ANC_RADAR`). SHA-256 verified at runtime. |
| `models/bluecarbon_v2.seagrass.json`, `models/model_report.json` | `INHERITED` | BlueCarbon-AI (MIT) | Preserved upstream artifacts; seagrass classifier not used in Ansure Creek workflow. |
| `data/soil_carbon_cores.csv`, `data/site_biomass.json`, `demo_data/`, `demo_kelp/` | `INHERITED` | BlueCarbon-AI / Smithsonian CCRCN v1.7.0 | Preserved upstream reference datasets. |
| `app/streamlit_app.py`, `configs/`, `notebooks/`, `scripts/` | `INHERITED` | BlueCarbon-AI (MIT) | Preserved untouched as upstream reference. |
| `tests/` | `INHERITED` | BlueCarbon-AI (MIT) | Original 67-passed, 2-skipped scientific test suite (including `test_no_paid_services.py`). |
| `LICENSE` | `INHERITED` | Yanick Sanchez (MIT) | Preserved upstream MIT license intact. |
| `pyproject.toml` | `MODIFIED` | BlueCarbon-AI + Vincent | Added optional `[backend]` dependency group; original scientific dependencies preserved. |
| `.env.example`, `.gitignore` | `MODIFIED` | Vincent (BlueCarbon Sentinel) | Safe secret-free environment template and ignore rules for `.env`, `*.db`, `backend/storage/`, `node_modules/`, `dist/`. |
| `backend/app/core/` | `ORIGINAL` | Vincent | FastAPI config, SQLite/SQLAlchemy engine (`PRAGMA foreign_keys=ON`), Argon2id security, HttpOnly cookie sessions, CSRF/Origin checks, RBAC. |
| `backend/app/models/`, `backend/alembic/versions/0001..0006` | `ORIGINAL` | Vincent | Users, sessions, projects, memberships, versioned `ProjectBoundary`, `MonitoringRun`, `ReferenceLayer`, and `FieldReferenceObservation` migrations. |
| `backend/app/services/ecowatch/stac_service.py` | `ORIGINAL` | Vincent | Swappable `StacProvider` adapter querying AWS Earth Search `sentinel-2-l2a`, stripping signed/raw URLs. |
| `backend/app/services/ecowatch/acquisition_service.py` | `ORIGINAL` | Vincent | Windowed COG reads via `rasterio` with SHA-256 checksums. |
| `backend/app/services/ecowatch/preprocessing_service.py` | `ORIGINAL` | Vincent | UTM grid alignment, single-application BOA offset guard, SCL `{4,5,6}` mask, QC quantiles. |
| `backend/app/services/ecowatch/indices_service.py`, `change_service.py` | `ORIGINAL` | Vincent | Denominator-guarded `NDVI`/`NDMI` and temporal deltas over valid intersection. |
| `backend/app/services/ecowatch/reference_service.py`, `stratification_service.py` | `ORIGINAL` | Vincent | GMW `v4.1.12` tile retrieval/clipping, 30 m comparison grid, mutually exclusive AOI partition (`1,247.22 ha`). |
| `backend/app/services/ecowatch/model_input_service.py` | `ORIGINAL` | Vincent | 25-feature readiness matrix, 10-band S2, 8-scene clear-water composite, NASADEM, Murray tidal probability, Sentinel-1 RTC acquisition. |
| `backend/app/services/ecowatch/inference_service.py` | `ORIGINAL` | Vincent (adapter calling `src/bluecarbon/`) | Clean integration adapter invoking inherited `load_checkpoint`, `predict_array`, and `priors.apply_to_classes`. |
| `backend/app/services/ecowatch/evaluation_service.py` | `ORIGINAL` | Vincent | Native `10 m` vs `30 m` area reconciliation, binary confusion matrix, IoU/F1/precision/recall/balanced accuracy, disagreement clustering, uncalibrated confidence analysis. |
| `backend/app/services/ecowatch/sampling_service.py` | `ORIGINAL` | Vincent | Deterministic stratified `SAMPLE_TARGET` generator (`seed=202604`, `min_distance_m=90 m`), CSV/GeoJSON export. |
| `backend/app/services/field_reference_service.py` | `ORIGINAL` | Vincent | FieldTrace Lite manual creation, CSV/GeoJSON import, self-approval guard, eligibility QC, and raster evaluation. |
| `backend/app/services/ecowatch/report_service.py`, `manifest_service.py` | `ORIGINAL` | Vincent | ReportLab PDF dossier generator, canonical sorted-JSON manifest, and SHA-256 verification. |
| `backend/tests/` | `ORIGINAL` | Vincent | 31 passing tests covering auth, RBAC, boundaries, EcoWatch, GMW stratification, 25-feature U-Net adapter, evaluation, sampling, and FieldTrace Lite. |
| `apps/web/` | `ORIGINAL` | Vincent | React 19 + TypeScript + Vite + Tailwind v4 + MapLibre GL JS v5 application (`AppShell`, `OverviewPage`, `ProjectsPage`, `ProjectDetailPage`, `EcoWatchPage`, `ModelAssessmentSection`, `ProjectMap`). |
| `data/fixtures/ansure_creek_provisional_aoi.geojson` | `ORIGINAL` | Vincent (provisional research AOI) | WGS84 polygon (`1,247.18 ha`); explicitly **not** the official 23.22 ha notified Reserved Forest parcel. |
| `docs/architecture/`, `docs/research/`, `docs/RELEASE_READINESS.md` | `ORIGINAL` | Vincent | Architecture specs, Ansure Creek feasibility/evaluation/field-validation docs, release readiness report. |

---

## 2. Integrated External Datasets & Services

| Dataset / Service | Provider / Citation | License | Local Use |
|---|---|---|---|
| Sentinel-2 Level-2A COGs | ESA Copernicus via AWS Earth Search STAC | Copernicus Open Access | Optical/red-edge/SWIR bands + SCL quality mask (`OBSERVED`). |
| Global Mangrove Watch `v4.1.12` | Bunting et al., Zenodo `10.5281/zenodo.21346457` | CC-BY-4.0 | External ~30 m annual mangrove extent reference (`REFERENCE_PRODUCT`). |
| NASADEM HGT v001 | NASA/USGS via Microsoft Planetary Computer | Public Domain / CC0-1.0 | 30 m elevation feature (`ELEV`) for U-Net adapter. |
| Sentinel-1 RTC (IW VV/VH) | ESA Copernicus via Microsoft Planetary Computer | Copernicus Open Access | Linear `γ⁰ → dB` radar features (`S1_VV`, `S1_VH`, `S1_VH_VV`). |
| Global Intertidal Change `v1.0.1` (`twprobabilityEnd`) | Murray et al. (2022), *Science* 376 | CC-BY-4.0 | Historical 2017–2019 30 m tidal-wetland probability (`TIDAL`). |

---

## 3. Currently Unverified Items

| Item | Status | Reason |
|---|---|---|
| Ansure Creek local field-verified accuracy | `UNVERIFIED` | Zero genuine field visits imported (`LOCAL_FIELD_VALIDATION_UNAVAILABLE`). |
| Live desktop/mobile browser WebGL screenshots | `UNVERIFIED` | Automated browser tooling was not run in the latest validation pass. |
| Official notified Reserved Forest boundary vector | `UNVERIFIED` | Government GIS parcel polygon unavailable; provisional 1,247.18 ha AOI used instead. |
