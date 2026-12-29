# AGENTS.md — BlueCarbon Sentinel Engineering Guidelines

## 1. Product Mission

**BlueCarbon Sentinel** is a blockchain-powered environmental Measurement, Reporting, and Verification (MRV) platform focused initially on **mangrove restoration and conservation**.

Core philosophy:
> **Measure environmental change. Explain how measurements were obtained. Preserve their provenance. Make evidence independently verifiable.**

BlueCarbon Sentinel is an environmental intelligence and cryptographic evidence-verification platform. It must **never** falsely claim to:
- Issue officially certified carbon credits.
- Perform accredited independent regulatory verification.
- Guarantee carbon sequestration.
- Establish environmental truth solely through blockchain anchoring.
- Produce credit-grade carbon estimates from satellite imagery alone.

## 2. Architectural Direction

- **Modular monolith**: Avoid microservices, Redis, Kubernetes, or premature distributed infrastructure unless a verified technical requirement emerges.
- **Frontend (`apps/web/`)**: React, TypeScript, Vite, Tailwind CSS, shadcn/ui, MapLibre GL JS, Recharts.
- **Backend (`backend/`)**: Python, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic.
- **Database**: SQLite for local MVP development, structured through a clean repository/SQLAlchemy abstraction so migration to PostgreSQL + PostGIS remains straightforward.
- **Geospatial & Scientific Engine (`src/bluecarbon/`)**: Rasterio, Shapely, GeoPandas (optional/where needed), PyProj, NumPy, SciPy, PySTAC Client, and existing verified `bluecarbon` modules.
- **Blockchain (`contracts/`)**: Solidity, Foundry (`forge`, `anvil`), OpenZeppelin Contracts, `web3.py` in backend only.

## 3. Existing Scientific Package Preservation Rules

- Preserve `src/bluecarbon/` (`schema.py`, `config.py`, `features.py`, `model.py`, `predict.py`, `predictors.py`, `spectral.py`, `metrics.py`, `carbon.py`, `priors.py`, `report.py`, `viz.py`, `demo.py`, `tiling.py`, `labels.py`, `sources.py`, `slr.py`, `screen.py`, etc.) intact.
- Do not silently rewrite, delete, or override existing scientific calculations, model weights (`models/`), or datasets (`data/`, `demo_data/`).
- Keep `tests/test_no_paid_services.py` intact and passing; never introduce paid Google Cloud services (`google.cloud.*`, GCS `gs://`, BigQuery, Vertex AI, Maps APIs).
- Keep `app/streamlit_app.py` untouched as an upstream reference until explicitly retired.

## 4. Scientific Data Integrity & Provenance Classes

Every dataset, metric, map layer, and report figure must carry one of three explicit provenance classes:
- **`OBSERVED`**: Directly acquired satellite imagery/metadata, uploaded field measurements, or field photographs.
- **`DERIVED`**: Outputs from documented calculations, ML models, or image-processing pipelines.
- **`ILLUSTRATIVE`**: Example records, non-site defaults, or demonstration values created for interface evaluation.

Required provenance metadata:
- **Datasets**: Original source, license, acquisition date, data version, spatial resolution (where known), processing history, and limitations.
- **Model outputs**: Model name, model version/hash, model source, input data reference, inference parameters, and confidence/uncertainty information.
- **Carbon calculations**: Input measurements, calculation method, methodology version, assumptions, missing inputs, uncertainty intervals, and output units.

Never fabricate satellite observations, field measurements, or model predictions.

## 5. Carbon-Screening & Methodology Versioning Rules

- Keep ecological **screening estimates** (`src/bluecarbon/carbon.py`, `src/bluecarbon/screen.py`) strictly separated from formal methodology-specific carbon accounting.
- Never represent standing carbon stock or Tier 1 screening estimates as additional, baseline-adjusted, or verified net project removals.
- Maintain a **methodology registry** recording source URL, version, effective date, calculation dependencies, and access date.
- For India's **BM FR05.001** (*Afforestation and Reforestation of Degraded Mangrove Habitats*, Bureau of Energy Efficiency): inspect official methodology documents and referenced CDM tools before implementing formal formulas. Never invent allometric equations, emission factors, or default values. Where full equations are not implemented in v0.1, expose eligibility rules, data completeness checks, and explicit limitations.

## 6. Security Requirements

- Use environment-based configuration (`.env`); commit `.env.example` only without real credentials.
- Implement genuine server-side password hashing and API-level role-based authorization (`project_developer`, `field_researcher`, `reviewer`, `public_observer`); never simulate security with frontend-only role switching.
- Validate all inputs with Pydantic; enforce upload size limits, MIME/magic-byte file-type checks, filename sanitization, UUID-based safe storage, and path-traversal protection.
- Restrict private field evidence and personally identifiable information from public endpoints (`ImpactAtlas`) and never store large files or confidential/personal data on-chain.
- Never place private signing keys in frontend code, source control, or public metadata. Handle failed blockchain transactions explicitly.
- Keep `.github/workflows/pages.yml` disabled/inactive and retain Python CI checks in `.github/workflows/ci.yml`.

## 7. Licensing & Attribution

- Preserve the upstream MIT license (`Copyright (c) 2025-2026 Yanick Sanchez`) and maintain `THIRD_PARTY_NOTICES.md`.
- Attribute the product creator as `"Created by Vincent"` without inventing unverified surname, contact details, or affiliations.
- Do not claim external datasets or weights are license-cleared without verifying their individual terms.

## 8. Testing & Git Workflow

- Every milestone must be verified with actual command execution:
  - Python lint: `ruff check src tests app scripts` (and `backend` once created)
  - Python tests: `pytest -q`
  - Frontend build/tests (once scaffolded): `npm run build` / `vitest`
  - Smart contracts (once scaffolded): `forge test`
- Never disable or weaken tests to force a green build.
- Work on `feature/bluecarbon-sentinel-mvp`. Never push to `upstream`, never rewrite history, and never commit or push without explicit user approval.

## 9. Prohibited Shortcuts

- No fake maps, nonfunctional buttons, decorative placeholders, or fabricated metrics.
- No claiming model accuracy without citing actual evaluation scope and held-out limitations.
- No carbon credit marketplace or token-trading functionality.
