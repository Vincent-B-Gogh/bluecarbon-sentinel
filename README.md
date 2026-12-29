# BlueCarbon Sentinel

**Evidence-first geospatial intelligence for coastal blue-carbon ecosystems.**

![React](https://img.shields.io/badge/React-19-0f172a?style=flat-square&logo=react&logoColor=50D6BB)
![TypeScript](https://img.shields.io/badge/TypeScript-5.7-0f172a?style=flat-square&logo=typescript&logoColor=50D6BB)
![FastAPI](https://img.shields.io/badge/FastAPI-Python_3.13-0f172a?style=flat-square&logo=fastapi&logoColor=50D6BB)
![MapLibre](https://img.shields.io/badge/MapLibre_GL-5.1-0f172a?style=flat-square&logo=mapbox&logoColor=50D6BB)
![PyTorch](https://img.shields.io/badge/PyTorch-U--Net_resnet34-0f172a?style=flat-square&logo=pytorch&logoColor=50D6BB)
![License](https://img.shields.io/badge/License-MIT-0f172a?style=flat-square)

**Created by [Vincent](https://github.com/Vincent-B-Gogh)** · Initial study area: **Ansure Creek, Ratnagiri District, Maharashtra, India**

<p align="center">
  <img src="docs/assets/maps/ansure-creek-study-area.png" alt="BlueCarbon Sentinel — Ansure Creek provisional AOI polygon rendered over EOX Sentinel-2 cloudless satellite mosaic with Geographic Intelligence panel" width="100%" />
  <br />
  <em>Ansure Creek study workspace showing the validated 1,247.18 ha provisional research AOI (<code>EPSG:4326</code>) and approximate site-reference coordinate (<code>16.5654° N, 73.3691° E</code>) over a key-free Sentinel-2 cloudless annual mosaic (EOX, CC BY-NC-SA 4.0). Context basemap only — distinct from analysis-time monitoring rasters.</em>
</p>

---

## What is BlueCarbon Sentinel?

**BlueCarbon Sentinel** is a full-stack coastal environmental monitoring and Measurement, Reporting, and Verification (MRV) intelligence platform focused initially on **mangrove ecosystems**.

> **Measure environmental change. Explain how measurements were obtained. Preserve their provenance. Make evidence independently verifiable.**

Satellite habitat scripts are often disconnected from project governance, boundary versioning, reference comparisons, and reproducible evidence. BlueCarbon Sentinel wraps real Earth-observation processing, habitat inference, reference agreement analysis, and field-evidence workflows inside a single authenticated geospatial application.

---

## Key Capabilities

| Capability | Status | Details |
| --- | --- | --- |
| **Auth & Project RBAC** | Implemented | Argon2 password hashing, HttpOnly revocable sessions, server-enforced project roles (`OWNER`, `FIELD_RESEARCHER`, `REVIEWER`) |
| **Versioned Project Geography** | Implemented | Immutable RFC 7946 GeoJSON Polygon/MultiPolygon uploads (`EPSG:4326`), Shapely validation, PyProj WGS84 geodesic area & perimeter, full version history |
| **EcoWatch STAC Discovery** | Implemented | Live AWS Earth Search `sentinel-2-l2a` scene search, cloud/AOI overlap filters, processing baseline metadata, pair selection (`t1` / `t2`) |
| **25-Feature Scientific Pipeline** | Implemented | BOA radiometric scaling, strict SCL `{4,5,6}` mask, NDVI/NDMI, temporal change, Sentinel-1 RTC, NASADEM, Murray tidal probability, 8-scene clear-water composite |
| **Inherited Habitat Classification** | Implemented | Executes `models/bluecarbon_v2.pt` (U-Net `resnet34`, 25 channels, 7 classes) at 10 m with relative softmax confidence GeoTIFF/PNG outputs |
| **GMW v4.1.12 Reference Comparison** | Implemented | 30 m common-grid confusion matrix, IoU, Dice/F1, precision, recall, balanced accuracy, and spatial disagreement raster |
| **Explainable Findings & Queue** | Implemented (API) | Deterministic `findings_service.py` + `GET .../findings` endpoint with prioritized investigation queue and IPCC Tier 1 carbon screening fallback |
| **FieldTrace Lite** | Implemented | Stratified `SAMPLE_TARGET` map pins (`◇`) vs. `FIELD_REFERENCE` pins (`●`), manual entry, CSV/GeoJSON import, independent review with self-approval guard |
| **Evidence & Reproducibility** | Implemented | Downloadable PDF monitoring report, canonical `manifest.json`, and `POST .../verify` SHA-256 checksum verification |
| **Frontend Findings Tab** | Planned | Dedicated React UI view consuming the live `GET .../findings` API endpoint |
| **Site-Measured Carbon Accounting** | Planned | Requires local soil cores (`< 8` measured cores exist within 300 km of Ansure Creek) |

---

## Platform Walkthrough

### 1. Environmental Intelligence Command Centre
![Environmental Intelligence Overview showing workspace telemetry strip and empty-state onboarding](docs/assets/screenshots/platform-overview.png)
*Command-centre overview derived strictly from persisted database records — zero fabricated metrics or activity.*

### 2. Mangrove Monitoring Projects Catalogue & Registration
| Projects Catalogue | Project Registration Form |
| :---: | :---: |
| ![Mangrove Monitoring Projects catalogue with interactive satellite map and project list](docs/assets/screenshots/projects-catalogue.png) | ![Register Mangrove Project form populated with Ansure Creek coordinates](docs/assets/screenshots/create-mangrove-project.png) |
| *Interactive multi-basemap catalogue (`Satellite` / `Topo` / `Streets`) showing project coordinates, role, and lifecycle status.* | *Validated project creation form with explicit WGS84 coordinate pairing and optional declared area.* |

### 3. Project Geography & Immutable Boundary Versioning
![Project Geography panel showing uploaded v1 GeoJSON boundary metadata, geodesic area, and version history table](docs/assets/screenshots/project-geography-boundary.png)
*Versioned GeoJSON upload (`ansure_creek_provisional_aoi.geojson` → `v1`), Shapely geometry validation, and WGS84 geodesic measurement (`1,247.18 ha`, `14,703.5 m`).*

### 4. EcoWatch — Sentinel-2 L2A Acquisition Discovery
![EcoWatch Sentinel-2 L2A Acquisition Discovery listing real AWS Earth Search scenes with cloud cover and pair selection](docs/assets/screenshots/ecowatch-observations.png)
*Live AWS Earth Search STAC discovery over Ansure Creek (`MGRS-43QCU`) with cloud filtering, baseline tracking (`PB 05.11`), and `t1`/`t2` pair selection.*

---

## System Architecture

```mermaid
flowchart LR
    subgraph Client["Frontend (apps/web/)"]
        UI["React 19 + TypeScript + Vite"]
        MAP["MapLibre GL JS (Satellite / Topo / Streets)"]
        UI --> MAP
    end

    subgraph API["Backend API (backend/app/)"]
        AUTH["Auth & RBAC (Argon2 + HttpOnly Sessions)"]
        PROJ["Projects & Boundary Versioning"]
        ECO["EcoWatch Orchestrator"]
        FIND["Findings & Investigation Service"]
        FIELD["FieldTrace Lite API"]
    end

    subgraph Science["Scientific Engine (Inherited, MIT)"]
        BC["src/bluecarbon/ (features, model, predict, carbon)"]
        CKPT["models/bluecarbon_v2.pt (U-Net resnet34, 25 ch)"]
    end

    subgraph Data["External Data Sources"]
        STAC["AWS Earth Search STAC (Sentinel-2 L2A)"]
        PC["Planetary Computer (Sentinel-1 RTC, NASADEM)"]
        GMW["Global Mangrove Watch v4.1.12 (30 m)"]
        MUR["Murray et al. (2022) Tidal Probability (30 m)"]
    end

    subgraph Storage["Persistence & Integrity"]
        DB["SQLAlchemy + Alembic (0001–0006, SQLite)"]
        ART["Artifact Storage (GeoTIFF, PNG, PDF, manifest.json)"]
    end

    UI -->|"/api/v1"| AUTH
    AUTH --> PROJ
    AUTH --> ECO
    AUTH --> FIND
    AUTH --> FIELD
    PROJ --> DB
    FIELD --> DB
    ECO --> STAC
    ECO --> PC
    ECO --> GMW
    ECO --> MUR
    ECO --> BC
    BC --> CKPT
    ECO --> ART
    ECO --> DB
    FIND --> ECO
    ART --> UI
```

All **6 editable Mermaid diagrams** (Architecture, Monitoring Workflow, EcoWatch Pipeline, Provenance & Reproducibility, Model Assessment, FieldTrace Investigation) are documented in [`docs/architecture/DIAGRAMS.md`](docs/architecture/DIAGRAMS.md) with source `.mmd` files in `docs/assets/diagrams/`.

---

## Verified Ansure Creek Demonstration Results

Executed end-to-end on real satellite and ancillary observations:

- **Project / Boundary:** `cd2b428b-536f-4035-85b8-4b7901c6ca80` · Boundary `v1` (`1,247.18 ha` provisional research AOI, **not** an official legal forest boundary)
- **Monitoring Run ID:** `ec96286d-2c0a-48f4-a953-e39be41c0c7f` (`COMPLETED`, `model_status: COMPLETED`)
- **Observation Pair (`sentinel-2-l2a`, tile `43QCU`):**
  - `T1`: `S2B_43QCU_20231230_0_L2A` (`2023-12-30 05:44:26 UTC`, cloud `0.0006%`, baseline `05.10`)
  - `T2`: `S2B_43QCU_20251229_0_L2A` (`2025-12-29 05:44:24 UTC`, cloud `0.0098%`, baseline `05.11`)
- **Inherited Model:** `models/bluecarbon_v2.pt` (`Unet`, `resnet34` encoder, SHA-256: `b486a9f010ef6a2431220a5e0fe053978aab265c7b127d614dbae28d5729ae69`)
- **Analysis CRS:** `EPSG:32643` (indices/change: `20 m`; U-Net native: `10 m`; GMW comparison: `30 m`)

### Native 10 m Habitat Classification (`derived/model_habitat_class.tif`)

| Class | Habitat | Pixels | Area (ha) | Share of Valid (%) | Mean Conf. (%) |
| --- | --- | ---: | ---: | ---: | ---: |
| 0 | Open water | 8,892 | 88.92 | 7.30% | 92.59% |
| 1 | **Mangrove** | **1,210** | **12.10** | **0.99%** | **78.15%** |
| 2 | Salt marsh | 4 | 0.04 | 0.00% | 36.79% |
| 3 | Seagrass | 0 | 0.00 | 0.00% | — |
| 4 | Tidal flat / bare | 251 | 2.51 | 0.21% | 57.10% |
| 5 | Other land | 111,405 | 1,114.05 | 91.49% | 98.83% |
| 6 | Freshwater wetland | 4 | 0.04 | 0.00% | 32.13% |

*Total 10 m AOI: `124,718` px (`1,247.18 ha`) · Valid predicted: `121,766` px (`1,217.66 ha`, `97.63%`) · Excluded/nodata: `2,952` px (`29.52 ha`, `2.37%`).*

### Exploratory Reference-Map Agreement (GMW v4.1.12, 30 m Grid)

| Metric | Value | Interpretation |
| --- | ---: | --- |
| **Native 10 m U-Net mangrove** | `12.10 ha` | Direct 10 m model output |
| **30 m mode-aggregated U-Net** | `14.94 ha` | `3×3` `Resampling.mode` (`Δ +2.84 ha` vs. 10 m) |
| **30 m GMW v4.1.12 (2025)** | `23.85 ha` | External ~30 m reference product |
| **Valid compared area** | `1,237.86 ha` | `13,754` px (`reconciled: true`) |
| **IoU (Jaccard)** | **`0.3596`** | `TP = 10.26 ha`, `FP = 4.68 ha`, `FN = 13.59 ha` |
| **Dice / F1** | **`0.5290`** | Harmonic mean of precision & recall |
| **Precision / Recall** | `0.6867` / `0.4302` | Reference-positive agreement |
| **Balanced Accuracy** | `0.7131` | Adjusts for class imbalance |
| **Overall Pixel Agreement** | `0.9852` | *Dominated by non-mangrove (`1,209.33 ha`); not headline accuracy* |

> **Integrity Verification:** **`74 / 74` artifacts `VALID`** (`manifest_sha256: 4d78ba9471d9d39ea85f18262c01c9f429d6bdb2d6f91515b76663a611f0b9a0`). Cryptographic verification confirms file integrity against the manifest — it does not independently prove ecological accuracy.

---

## Technology Stack

- **Frontend (`apps/web/`):** React 19, TypeScript 5.7, Vite 6, Tailwind CSS 4, MapLibre GL JS 5.1, React Router 7, Lucide icons, Vitest + Testing Library
- **Backend (`backend/`):** FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic (`0001`–`0006`), SQLite (local MVP), Argon2id password hashing, ReportLab (PDF)
- **Geospatial & ML (`src/bluecarbon/`, `backend/app/services/ecowatch/`):** Rasterio, Shapely, PyProj, NumPy, SciPy, PySTAC Client, PyTorch (CPU inference)

---

## Installation & Local Execution (Windows)

The Python virtual environment lives at the **repository root** (`.venv`), not inside `backend\`.

```powershell
# 1. Start FastAPI backend (port 8000)
.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --reload

# 2. Apply database migrations (first run only)
.venv\Scripts\python.exe -m alembic -c backend\alembic.ini upgrade head

# 3. Start React + Vite frontend (in a second terminal)
cd apps\web
npm install
npm run dev
```

- **Frontend:** `http://127.0.0.1:5173/`
- **Backend API & Docs:** `http://127.0.0.1:8000/docs`
- **Health Check:** `GET http://127.0.0.1:8000/api/v1/health`

Copy `.env.example` to `.env` for custom configuration. Never commit `.env`, SQLite databases, or `backend/storage/`.

---

## Repository Structure

```text
bluecarbon-sentinel/
├── apps/web/                     # React + TypeScript + Vite + MapLibre frontend
├── backend/
│   ├── alembic/versions/         # Database migrations 0001–0006
│   ├── app/
│   │   ├── api/v1/               # FastAPI routers (auth, projects, ecowatch, field-references)
│   │   ├── models/               # SQLAlchemy models
│   │   ├── schemas/              # Pydantic v2 schemas
│   │   └── services/ecowatch/    # STAC, preprocessing, indices, inference, GMW, findings, reports
│   └── tests/                    # Backend pytest suite
├── src/bluecarbon/               # Inherited BlueCarbon-AI scientific package (MIT)
├── models/                       # Pretrained bluecarbon_v2.pt checkpoint & report
├── data/fixtures/                # ansure_creek_provisional_aoi.geojson
├── docs/
│   ├── architecture/             # DIAGRAMS.md, BLUECARBON_AI_INTEGRATION.md
│   ├── assets/                   # Visually verified screenshots, maps & Mermaid .mmd files
│   ├── QA/                       # Audit, bug inventory, repair & release verification reports
│   ├── DEPLOYMENT_GUIDE.md
│   ├── PORTFOLIO_SUMMARY.md
│   └── PROVENANCE.md
├── tests/                        # Inherited scientific package tests
├── THIRD_PARTY_NOTICES.md
└── LICENSE
```

---

## Verification & Automated Tests

```powershell
.venv\Scripts\ruff.exe check backend\app\services\ecowatch\findings_service.py backend\app\api\v1\ecowatch.py backend\tests\test_findings_service.py
.venv\Scripts\python.exe -m pytest backend\tests -q
.venv\Scripts\python.exe -m pytest tests\ -q
cd apps\web ; npx tsc -b ; npx vitest run ; npm run build
```

Latest verified results:
- **Backend tests (`backend/tests/`):** `31 passed` (baseline) + `1 passed` (`test_findings_service.py`)
- **Scientific suite (`tests/`):** `67 passed, 2 skipped`
- **Frontend (`apps/web/`):** `4` test files passed, `13` tests passed; production build succeeded (`vite build`)

---

## Limitations & Responsible Interpretation

- The Ansure Creek polygon (`1,247.18 ha`) is a **provisional research AOI**, not an official Maharashtra Forest Department Reserved Forest boundary (separate ~23.22 ha parcel).
- **Local field validation is currently unavailable** (`LOCAL_FIELD_VALIDATION_UNAVAILABLE`). No independent ground-truth observations exist yet for this site.
- Global Mangrove Watch (`v4.1.12`) comparisons measure **reference-map agreement**, not locally verified model accuracy.
- Model softmax scores represent **relative uncalibrated confidence**, not calibrated probabilities.
- `bluecarbon.carbon.local_soil(16.5654, 73.3691)` returns `{}` (`< 8` measured soil cores within 300 km); any carbon screening uses **IPCC Tier 1 global defaults** (`source: "ipcc"`).
- BlueCarbon Sentinel does **not** issue certified carbon credits, guarantee carbon sequestration, or perform accredited regulatory verification.

---

## Attribution & Licensing

This repository preserves the upstream **MIT License** (`Copyright (c) 2025–2026 Yanick Sanchez`) and maintains [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).

- **Inherited scientific foundation:** `src/bluecarbon/`, `models/bluecarbon_v2.pt`, and `data/soil_carbon_cores.csv` originate from [BlueCarbon-AI](https://github.com/yanicksanchez14-creator/bluecarbon-ai).
- **Original BlueCarbon Sentinel contributions:** Full-stack React/MapLibre *Ocean Observatory* application, FastAPI backend, Argon2 session auth & RBAC, immutable versioned GeoJSON boundaries, EcoWatch orchestration, GMW v4.1.12 integration, spatial disagreement & sample planning, deterministic Findings & Investigation Queue, FieldTrace Lite, PDF reporting, and SHA-256 evidence manifests.

---

## Author

**Created by [Vincent](https://github.com/Vincent-B-Gogh)**
