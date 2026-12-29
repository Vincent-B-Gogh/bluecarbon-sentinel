# BlueCarbon Sentinel — Target Technical Architecture & Vertical Slice Plan

This document defines the modular monolith architecture prepared in Milestone 1 for the 14-day BlueCarbon Sentinel v0.1.0 MVP.

---

## 1. System Topology (Modular Monolith)

1. **Frontend (`apps/web/`)**: React + TypeScript + Vite + Tailwind CSS + shadcn/ui + MapLibre GL JS + Recharts.
   - Deep navy/charcoal navigation chrome (`#0b1620`), neutral analytical surface, sea-green/teal accents (`#1f5f6b`, `#14a3a0`).
   - Strict provenance badges (`OBSERVED`, `DERIVED`, `ILLUSTRATIVE`) on every metric, chart, and map layer.
   - Role-aware navigation (`Overview`, `Projects`, `EcoWatch`, `FieldTrace`, `CarbonCore`, `ChainProof`, `VeriDesk`, `ImpactAtlas`, `Reports`, `Settings`).
2. **Backend (`backend/app/`)**: FastAPI + Pydantic v2 + SQLAlchemy 2.0 + Alembic.
   - Imports `src/bluecarbon/` directly as an installed Python package (`bluecarbon`) without altering its scientific formulas.
   - Handles authentication, RBAC, GeoJSON validation (`shapely`), file upload sanitization/storage, STAC metadata lookup (`pystac-client`), screening calculations, deterministic evidence manifests + Merkle proofs, and `web3.py` smart contract interaction.
3. **Database**: SQLite (`backend/data/bluecarbon_sentinel.db`) for local MVP, structured via SQLAlchemy models + Alembic migrations with GeoJSON text + bbox columns so future migration to PostgreSQL + PostGIS requires only column/dialect adapters.
4. **Smart Contract (`contracts/`)**: Solidity (`MRVEvidenceRegistry.sol`) built with OpenZeppelin `AccessControl`, tested with Foundry (`forge test`), and deployed locally to `anvil` (chain ID `31337`). Only content hashes, Merkle roots, methodology fingerprints, checkpoint pointers, and review events are stored on-chain.

---

## 2. Module Integration Design

### Auth & RBAC (`backend/app/auth/`)
- Password hashing (`pwdlib`/`argon2` or `bcrypt`), HS256 JWT access tokens.
- Four server-enforced roles: `project_developer`, `field_researcher`, `reviewer`, `public_observer`.
- Seed script for local demo accounts (credentials loaded from `.env` or generated at runtime for dev only, never hardcoded secrets in frontend).

### Projects & Geographic Boundaries (`backend/app/projects/`, `apps/web/src/modules/projects/`)
- Create/list/view mangrove MRV projects with validated Polygon/MultiPolygon GeoJSON (`shapely`), computed area (ha), bounding box, ecosystem (`mangrove`), country/region, and demonstration flag (`is_demo`).
- MapLibre GL JS displays boundaries, coordinate readouts, and area metrics.

### Module 01: EcoWatch (`backend/app/geospatial/`, `apps/web/src/modules/ecowatch/`)
- **Observed inputs (`OBSERVED`)**: PySTAC Client search against public Sentinel-2 L2A STAC catalogs (acquisition IDs, dates, cloud cover, spatial resolution) + bundled/local GeoTIFF or Web Mercator PNG composites.
- **Derived outputs (`DERIVED`)**: Wraps `bluecarbon.predictors.load_predictor`, `bluecarbon.features` (`NDVI`, `NDMI`), `bluecarbon.priors`, `bluecarbon.metrics.error_adjusted_area`, and `bluecarbon.viz` to render habitat classification, mangrove mask, confidence overlay, and period-to-period change rasters.
- Exposes model name, version, SHA-256 hash of checkpoint, inference parameters, and held-out accuracy caveats.

### Module 02: FieldTrace (`backend/app/fieldtrace/`, `apps/web/src/modules/fieldtrace/`)
- Register monitoring plots (`plot_code`, WGS84 `lat`/`lon`, `radius_m`, datum) and immutable versioned observations (`observed_at`, `species`, `dbh_cm > 0`, `height_m > 0`, `condition`, optional `soil_soc_t_c_ha`, notes, `supersedes_id`).
- Secure photograph upload: max 10 MB, extension + magic-byte check (`image/jpeg`, `image/png`, `image/webp`), UUID filename, path-traversal guard (`Path.resolve()` confinement), SHA-256 checksum computed on ingestion.

### Module 03: CarbonCore (`backend/app/methodology/`, `backend/app/carbon_accounting/`, `apps/web/src/modules/carboncore/`)
- **Methodology Registry**: Stores `BM FR05.001` (*Afforestation and Reforestation of Degraded Mangrove Habitats*, BEE, effective 27 March 2025, adapted from CDM `AR-AM0014`) with source URL, version, access date, eligibility conditions, required pools (AGB/BGB mandatory; SOC/dead wood optional; litter excluded), and explicit gaps/limitations.
- **Assessment Runs**: Evaluates methodology eligibility & input completeness checklists separately from `bluecarbon.carbon.carbon_report()` ecological screening. Every `CalculationRun` persists exact input measurements, methodology version, assumptions, missing inputs, and 90% Monte Carlo intervals marked `DERIVED` (and never labeled as verified credits).

### Module 04: ChainProof (`backend/app/evidence/`, `backend/app/verification/`, `contracts/`, `apps/web/src/modules/chainproof/`)
- **Canonical Evidence Manifest**: Deterministic UTF-8 sorted JSON (`separators=(",", ":")`) referencing project ID, checkpoint ID, monitoring period, boundary SHA-256, satellite item IDs, processing params/software version, field observation IDs, methodology ID/version, calculation run ID, sorted evidence file records (`path`, `sha256`, `size_bytes`), submitter ID, and timestamp.
- **Merkle Tree**: Sorted-pair SHA-256 Merkle tree (`merkle_root`, inclusion proofs per artifact, tamper verification endpoint).
- **`MRVEvidenceRegistry.sol`**:
  - Roles: `ADMIN_ROLE`, `SUBMITTER_ROLE`, `REVIEWER_ROLE`.
  - Struct `Checkpoint`: `projectIdHash`, `checkpointIndex`, `manifestHash`, `merkleRoot`, `methodologyFingerprint`, `submittedBy`, `timestamp`, `supersedesCheckpointId`, `reviewStatus`.
  - Functions: `anchorCheckpoint`, `supersedeCheckpoint`, `recordReviewDecision`, `getCheckpoint`, `getProjectCheckpoints`.

### Module 05: VeriDesk (`backend/app/verification/`, `apps/web/src/modules/veridesk/`)
- State machine: `DRAFT` → `SUBMITTED` → `UNDER_REVIEW` → `NEEDS_CORRECTION` | `ACCEPTED` | `REJECTED`.
- Reviewer inspects EcoWatch layers, FieldTrace records, CarbonCore inputs/completeness, ChainProof Merkle verification, and on-chain tx details, then records signed review rationale (mirrored on-chain via `recordReviewDecision`).

### Module 06: ImpactAtlas (`backend/app/verification/` public views, `apps/web/src/modules/impactatlas/`)
- Public read-only view stripping PII and private field photos/coordinates.
- Standalone **Evidence Verifier** page: accepts a downloaded evidence manifest JSON / file bundle, recomputes SHA-256 & Merkle root client/server-side, and verifies against the anchored root in `MRVEvidenceRegistry.sol`.

---

## 3. Minimum Requirements for the First Working Vertical Slice (Milestones 2–3)

To stand up the end-to-end skeleton before expanding each module:

### Minimum Database Tables (Alembic `001_initial`)
1. `users` (`id`, `email`, `full_name`, `password_hash`, `role`, `created_at`)
2. `projects` (`id`, `slug`, `name`, `ecosystem`, `country`, `region`, `boundary_geojson`, `area_ha`, `bbox_json`, `is_demo`, `is_public`, `created_by`, `created_at`)
3. `monitoring_runs` (`id`, `project_id`, `period_start`, `period_end`, `evidence_class`, `source_metadata_json`, `model_name`, `model_hash`, `artifacts_dir`, `summary_json`, `created_by`, `created_at`)

### Minimum API Endpoints (`/api/v1`)
- `GET /health` → service & model availability check
- `POST /auth/login`, `GET /auth/me`
- `GET /projects`, `POST /projects`, `GET /projects/{id}`
- `POST /ecowatch/projects/{id}/runs`, `GET /ecowatch/runs/{run_id}`, `GET /ecowatch/runs/{run_id}/layers/{layer}.png`
- `GET /public/projects` (read-only ImpactAtlas preview)

### Minimum Frontend Views
- Authenticated `AppShell` + `Overview` dashboard + `Projects` (MapLibre polygon viewer & registration form) + `EcoWatch` single-site layer inspector.
