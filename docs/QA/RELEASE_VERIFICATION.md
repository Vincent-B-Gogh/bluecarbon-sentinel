# BlueCarbon Sentinel V1.0 — Release Verification

## 1. Completed Scientific Run (Ansure Creek)
- **Project ID:** `cd2b428b-536f-4035-85b8-4b7901c6ca80` (`v1` provisional research AOI, `1,247.18 ha`)
- **Monitoring Run ID:** `ec96286d-2c0a-48f4-a953-e39be41c0c7f` (`COMPLETED`, `model_status: COMPLETED`)
- **Observations:** `S2B_43QCU_20231230_0_L2A` (2023-12-30) → `S2B_43QCU_20251229_0_L2A` (2025-12-29)
- **Model:** `models/bluecarbon_v2.pt` (SHA-256 `b486a9f010ef6a2431220a5e0fe053978aab265c7b127d614dbae28d5729ae69`)
- **Native 10 m Mangrove:** `12.10 ha` (`1,210` px); valid `1,217.66 ha`; excluded `29.52 ha`
- **Exploratory GMW v4.1.12 Agreement (30 m):** `IoU 0.3596`, `Dice/F1 0.5290`, `Precision 0.6867`, `Recall 0.4302`, `Balanced Accuracy 0.7131`, `Overall 0.9852` (non-mangrove dominated)
- **Manifest Verification:** `74 / 74` artifacts `VALID` (`manifest_sha256: 4d78ba9471d9d39ea85f18262c01c9f429d6bdb2d6f91515b76663a611f0b9a0`)
- **Field Validation:** `LOCAL_FIELD_VALIDATION_UNAVAILABLE`
- **Carbon Screening:** IPCC Tier 1 global default only (`source: "ipcc"`; `< 8` measured cores within 300 km)

## 2. Automated Verification Summary
- **Ruff (`backend`, `src`, `tests`, `app`, `scripts`):** Passing (fixed E402 in `test_findings_service.py`)
- **Findings Service (`test_findings_service.py`):** Deterministic findings, prioritized investigation queue, and IPCC Tier 1 screening verified
- **Frontend (`tsc -b`, `vitest run`, `vite build`):** `4` test files passed, `13` tests passed; production build succeeded
- **Scientific package (`tests/`):** `67 passed, 2 skipped` (`src/bluecarbon/` and `models/bluecarbon_v2.pt` untouched)

## 3. Git & Hygiene Checks
- `.gitignore` excludes `*.db`, `backend/data/`, `backend/storage/`, `.env`, `node_modules/`, `dist/`, `.venv/`.
- Upstream MIT attribution (`Copyright (c) 2025–2026 Yanick Sanchez`) and `THIRD_PARTY_NOTICES.md` preserved.
- Browser screenshots not fabricated (Chrome `DevToolsActivePort` unavailable on this machine).
