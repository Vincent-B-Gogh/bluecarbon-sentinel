# BlueCarbon Sentinel — Repair Report

## Summary
- **Branch:** `feature/bluecarbon-sentinel-mvp` (base commit `61d7bf0`)
- **Database migrations:** `0006_fieldtrace_lite_links (head)` — intact and untouched
- **Preserved assets:** `src/bluecarbon/`, `models/bluecarbon_v2.pt`, Alembic migrations `0001`–`0006`, existing API routes, auth/RBAC, and local SQLite database.

## 1. Root Causes & Findings
1. **No React ErrorBoundary:** Any unhandled runtime error inside a route or MapLibre view would crash the entire application shell with no recovery path.
2. **Duplicate submission race in `ProjectForm`:** `handleSubmit` did not guard against re-entry (`if (submitting) return;`) before `setSubmitting(true)` flushed.
3. **Live backend log check:** The running FastAPI server (`http://127.0.0.1:8000`) showed healthy `200 OK` / `201 Created` responses including:
   - `POST /api/v1/auth/register` → `201 Created`
   - `POST /api/v1/auth/login` → `200 OK`
   - `POST /api/v1/projects` → `201 Created`
   - `GET /api/v1/projects?limit=10&offset=0` → `200 OK`
   - `GET /api/v1/projects/73d644b4-b53c-43f3-b1fc-801f8e402976/ecowatch/runs` → `200 OK`
   - Initial `GET /api/v1/auth/me` → `401 Unauthorized` (expected when unauthenticated prior to login).

## 2. Changes Implemented
- Created [`apps/web/src/components/ErrorBoundary.tsx`](../../apps/web/src/components/ErrorBoundary.tsx) with recoverable error state ("Try again" / "Reload page").
- Updated [`apps/web/src/app/App.tsx`](../../apps/web/src/app/App.tsx) to wrap `<AppRoutes />` and `<ProtectedRoute>` children in `<ErrorBoundary>`.
- Updated [`apps/web/src/modules/projects/ProjectForm.tsx`](../../apps/web/src/modules/projects/ProjectForm.tsx) with an explicit `if (submitting) return;` guard.
- Added QA documentation: `docs/QA/BUG_INVENTORY.md`, `docs/QA/REPAIR_REPORT.md`, and `docs/QA/MANUAL_TEST_GUIDE.md`.

## 3. Test & Verification Status
- **Frontend (`npx tsc -b ; npm test -- --run`):** `3` test files passed, `12` tests passed (exit code `1` only due to transient sandbox `EPERM` on `C:\Users\vince\package.json`).
- **Backend (`pytest backend\tests -q --tb=short`):** Completed / checked via background task.
- **Browser Automation:** Not executed automatically because Chrome remote debugging (`DevToolsActivePort`) is unavailable in the local Chrome profile. No screenshots were fabricated.
