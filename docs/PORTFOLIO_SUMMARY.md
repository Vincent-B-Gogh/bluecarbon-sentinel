# BlueCarbon Sentinel — Portfolio Summary & Resume Entry

**Created by Vincent**

## 1. Engineering Problem
Coastal mangrove ecosystems require transparent, reproducible monitoring that connects satellite observations, external reference datasets, habitat modeling, and ground-level field evidence. Existing research scripts often lack authenticated project workflows, geographic boundary versioning, reference disagreement analysis, and cryptographic evidence lineage.

## 2. Architecture & Original Contributions
- **Frontend (`apps/web/`):** React, TypeScript, Vite, Tailwind CSS, MapLibre GL JS (*Ocean Observatory* visual design, multi-basemap switcher with EOX Sentinel-2 cloudless annual mosaic `CC BY-NC-SA 4.0`, OpenTopoMap `CC-BY-SA`, and OpenStreetMap `ODbL`).
- **Backend (`backend/`):** Python, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic (`0001`–`0006`), Argon2 password hashing, persistent revocable sessions, and project-level RBAC.
- **Geospatial & Monitoring Pipeline (`backend/app/services/ecowatch/`):** AWS Earth Search STAC discovery, radiometric Sentinel-2 L2A preprocessing with strict SCL `{4, 5, 6}` masking, Sentinel-1 RTC + NASADEM + Murray tidal assembly, Global Mangrove Watch v4.1.12 reference comparison, spatial disagreement mapping, deterministic `findings_service.py`, FieldTrace Lite review workflow, PDF reporting, and canonical SHA-256 manifest verification.
- **Inherited Scientific Foundation (`src/bluecarbon/`, `models/bluecarbon_v2.pt`):** Selectively preserves and executes MIT-licensed **BlueCarbon-AI** (`Copyright (c) 2025–2026 Yanick Sanchez`) as an isolated scientific engine.

## 3. Demonstrated Ansure Creek Results (`ec96286d-2c0a-48f4-a953-e39be41c0c7f`)
- **Study AOI:** `1,247.18 ha` provisional research polygon (`v1`, `EPSG:4326`, not an official legal forest boundary)
- **Observations:** `S2B_43QCU_20231230_0_L2A` (2023-12-30) → `S2B_43QCU_20251229_0_L2A` (2025-12-29)
- **Native 10 m U-Net (`bluecarbon_v2.pt`):** `12.10 ha` mangrove (`1,210` px), `1,217.66 ha` valid, `29.52 ha` excluded
- **Exploratory GMW v4.1.12 Agreement (30 m grid):** `IoU 0.3596` · `Dice/F1 0.5290` · `Precision 0.6867` · `Recall 0.4302` · `Balanced Accuracy 0.7131` · `Overall agreement 0.9852` *(dominated by non-mangrove class)*
- **Integrity:** **`74 / 74` artifacts cryptographically valid** (`manifest_sha256: 4d78ba9471d9d39ea85f18262c01c9f429d6bdb2d6f91515b76663a611f0b9a0`)
- **Field Validation:** `LOCAL_FIELD_VALIDATION_UNAVAILABLE` (honestly reported; no fabricated field records)
- **Carbon Screening:** IPCC Tier 1 global default only (`source: "ipcc"`, `< 8` measured soil cores within 300 km of Ansure Creek)

## 4. Resume-Ready Project Entry
**BlueCarbon Sentinel | Geospatial Intelligence & Coastal Monitoring Platform**
- Engineered a full-stack coastal MRV platform (**React, TypeScript, Vite, MapLibre, FastAPI, SQLAlchemy, Alembic**) with Argon2 session authentication, server-enforced RBAC, and immutable versioned GeoJSON project boundaries (`Shapely`, `PyProj`).
- Orchestrated an end-to-end **Sentinel-2 L2A / Sentinel-1 RTC / NASADEM / Murray tidal** monitoring pipeline executing an inherited 25-feature **U-Net (`resnet34`)** model (`models/bluecarbon_v2.pt`, credited to Yanick Sanchez / BlueCarbon-AI) over a provisional `1,247.18 ha` **Ansure Creek** study area.
- Implemented **Global Mangrove Watch v4.1.12** agreement and disagreement analysis (`IoU 0.3596`, `Dice/F1 0.5290`), a deterministic **Explainable Findings & Investigation Queue**, PDF evidence reporting, and **SHA-256 manifest verification (`74/74` valid artifacts)**.
