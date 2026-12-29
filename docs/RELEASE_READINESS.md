# BlueCarbon Sentinel V1.6 — Release Readiness Report

**Release Candidate Date:** 2026-12-24
**Branch:** `feature/bluecarbon-sentinel-mvp`
**Attributed Creator:** Created by Vincent
**Demonstration Site:** Ansure Creek, Ratnagiri, Maharashtra, India (provisional `1,247.18 ha` research AOI)

---

## 1. Component Readiness Matrix

| Area | Status | Notes |
|---|---|---|
| Authentication & RBAC | **PASS** | HttpOnly `SameSite=Lax` DB-backed cookie sessions, Argon2id hashing, `Origin`/`Referer` CSRF guard, narrow CORS, server-side `ADMIN`/`OWNER`/`FIELD_RESEARCHER`/`REVIEWER` checks verified by `backend/tests`. |
| Projects & Versioned Boundaries | **PASS** | Immutable `Polygon`/`MultiPolygon` GeoJSON versions, WGS84 geodesic area/perimeter via `pyproj.Geod`, separate from declared `Project.area_ha`. |
| EcoWatch (Sentinel-2 + GMW v4.1.12) | **PASS** | AWS Earth Search STAC discovery, BOA offset guard, SCL `{4,5,6}` mask, `NDVI`/`NDMI` & temporal deltas, GMW `2023`/`2025` 30 m stratified comparison with exact `1,247.22 ha` partition reconciliation (`difference_ha: 0.0`). |
| Real-Site U-Net Pipeline (25 Features) | **PASS** | Exact `FEATURE_NAMES_ANC_RADAR` contract enforced; real-site live run verified (`S2B_43QCU_20251229_0_L2A` + `S1A...20251228` + `NASADEM_HGT_n16e073` + Murray `twprobabilityEnd` + 8-scene clear-water composite). |
| Model Evaluation & Disagreement | **PASS** | Native `10 m` (`12.10 ha`) vs `30 m` mode grid (`14.94 ha`) explicitly reconciled; pixel-count confusion matrix (`TP=114, FP=52, FN=151, TN=13,437`, `IoU=0.3596`, `F1=0.5290`) labelled exploratory GMW agreement only. |
| FieldTrace Lite | **PASS** | Deterministic stratified `SAMPLE_TARGET` plans (`seed=202604`, `min_distance_m=90 m`), CSV/GeoJSON export, distinct MapLibre pins, manual + bulk `FIELD_REFERENCE` import, self-approval guard, and raster evaluation endpoint. |
| Evidence PDF & Manifest Integrity | **PASS** | ReportLab PDF report, canonical sorted-JSON manifest, SHA-256 tamper/missing detection verified in tests. |
| Database Migrations (`0001`–`0006`) | **PASS** | Verified from scratch on a temporary SQLite DB (`9` tables, `alembic_version=0006_fieldtrace_lite_links`, foreign keys enforced). |
| Local Field Validation Accuracy | **NOT AVAILABLE** | Zero real Ansure Creek field observations exist (`LOCAL_FIELD_VALIDATION_UNAVAILABLE`). No fake data created. |
| Live Browser / WebGL Screenshot QA | **NOT TESTED** | Headless browser automation was not executed in this pass; manual checklist below. |

---

## 2. Exact Regression Test Results (2026-12-24)

| Suite | Command | Result |
|---|---|---|
| Ruff Lint | `.venv\Scripts\ruff.exe check src tests app scripts backend` | `All checks passed!` |
| Backend Tests | `.venv\Scripts\pytest.exe backend\tests -q --tb=short` | **`31 passed`**, `0` failed, `0` skipped (`104` deprecation warnings) |
| Original Scientific Suite | `.venv\Scripts\pytest.exe tests\ -q -rf --tb=short` | **`67 passed, 2 skipped`**, `0` failed (`test_no_paid_services.py` passed) |
| Frontend TypeScript + Build | `cd apps\web ; npx tsc -b ; npm run build` | Passed (`dist/assets/index-DBq9EW2I.js`, `dist/assets/index-C1jHWFMK.css`) |
| Frontend Vitest Suite | `cd apps\web ; npm test -- --run` | **`12 passed`** (`3` test files: `boundary.test.tsx`, `ecowatch.test.tsx`, `app.test.tsx`) |
| Clean SQLite Migrations | `alembic -c backend/alembic.ini upgrade head` (temp DB) | Passed (`0001` → `0006`, 9 tables) |
| Preserved Upstream Files | `git diff --stat src/ models/` | Empty — zero modifications to `src/bluecarbon/` or `models/bluecarbon_v2.pt` |

---

## 3. Security & Scientific Integrity Review

- **Secrets & `.gitignore`:** `.env`, `.env.*` (except `.env.example`), `*.db`, `*.sqlite*`, `backend/data/`, `backend/storage/`, `.venv/`, `apps/web/node_modules/`, `apps/web/dist/`, and `*.tsbuildinfo` are ignored cleanly.
- **No Paid Cloud Services:** `tests/test_no_paid_services.py` passed; zero `google.cloud.*` or `gs://` URLs in application code.
- **Authorization & Integrity:** All private project boundaries, monitoring runs, raster layers, PDF reports, manifests, sample plans, and field-reference records enforce server-side authentication and project-level RBAC. Self-approval of field observations is blocked (`403`) except explicit `ADMIN` override.
- **Provenance Discipline:** Outputs strictly separate `OBSERVED`, `DERIVED`, `REFERENCE_PRODUCT`, `MODEL_DERIVED`, `SAMPLE_TARGET`, and `FIELD_REFERENCE`. No carbon-credit, certified sequestration, or false local-accuracy claims are made.
- **Minor Non-Blocking Notes:** Deprecation warnings exist for `shapely.ops.transform` and affine `*` (cosmetic upstream warnings only).

---

## 4. Manual Browser QA Checklist (`1440×900` Desktop & `390×844` Mobile)

1. Register a disposable account, log in, refresh page (confirm HttpOnly session persists), log out, confirm protected routes redirect to `/login`.
2. Create a project, upload `data/fixtures/ansure_creek_provisional_aoi.geojson`, verify MapLibre polygon rendering and `Zoom to area` control.
3. Open EcoWatch tabs (`Overview (All)`, `Observations`, `Indices`, `Mangrove Reference`, `Model Analysis`, `FieldTrace`, `Evidence`) and verify no horizontal overflow at `390×844`.
4. Confirm MapLibre raster resolution badge (`10m` / `20m` / `30m`), opacity slider, `◇ SAMPLE_TARGET` vs `● FIELD_REFERENCE` markers, and mobile navigation drawer (`Escape` closes).
5. Download PDF report, JSON manifest, CSV/GeoJSON sample plan, and trigger `Verify Evidence Integrity`.

---

## 5. Safe Git Checkpoint Recommendation (Do Not Commit Without Approval)

**Safe to stage after review:**
- Modified tracked files: `.env.example`, `.gitignore`, `README.md`, `pyproject.toml`, `docs/architecture/IMPLEMENTATION_STATUS.md`
- Untracked source/docs: `apps/web/` (excluding `node_modules/`, `dist/`, `.vite/`), `backend/app/`, `backend/alembic/`, `backend/tests/`, `backend/alembic.ini`, `data/fixtures/ansure_creek_provisional_aoi.geojson`, `docs/DEMO_GUIDE.md`, `docs/PROJECT_OVERVIEW.md`, `docs/architecture/ECOWATCH_V1.md`, `docs/architecture/FIELDTRACE_LITE.md`, `docs/research/`, `docs/RELEASE_READINESS.md`

**Never commit:** `.env`, `backend/data/*.db`, `backend/storage/`, `apps/web/node_modules/`, `apps/web/dist/`, `.venv/`.

---

## 6. Release Recommendation

**READY FOR INTERNAL / PORTFOLIO DEMO RELEASE CANDIDATE** — all automated suites, clean migrations, security checks, and scientific integrity audits pass. Remaining prerequisites for a *public production* deployment are HTTPS/reverse-proxy hardening (`BCS_COOKIE_SECURE=true`), live browser WebGL visual inspection, and collection of genuine field-visit observations at Ansure Creek.
