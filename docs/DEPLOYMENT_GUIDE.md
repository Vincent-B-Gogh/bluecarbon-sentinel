# BlueCarbon Sentinel — Deployment Guide

GitHub Pages can host static documentation only — it **cannot** execute the FastAPI backend, SQLite/PostgreSQL database, Rasterio geospatial stack, or PyTorch U-Net inference (`models/bluecarbon_v2.pt`).

## Recommended Architecture
| Component | Role | Recommended Hosting |
| --- | --- | --- |
| `apps/web/` | React + TypeScript + Vite static SPA | Vercel / Netlify / Cloudflare Pages |
| `backend/` + `src/bluecarbon/` | FastAPI + Rasterio + Shapely + CPU PyTorch | Railway / Render / Fly.io / VPS (Docker, >= 2–4 GB RAM) |
| Database | SQLAlchemy 2.0 + Alembic (`0001`–`0006`) | Managed PostgreSQL (PostGIS optional for future scaling) |
| Artifact Storage | Generated GeoTIFFs, PNG overlays, PDF reports, manifests | Durable Object Storage (S3-compatible) or persistent volume |

## Required Production Environment Variables
- `BCS_DATABASE_URL`: PostgreSQL connection string (do **not** expose local SQLite).
- `BCS_SECRET_KEY`: High-entropy random secret for signing/sessions.
- `BCS_CORS_ORIGINS`: Explicit allowlist matching the deployed frontend origin.
- `BCS_COOKIE_SECURE=true`: Enforce HTTPS-only session cookies.
- `BCS_STORAGE_DIR`: Persistent writable path for EcoWatch outputs.
- `VITE_API_BASE_URL`: Deployed FastAPI `/api/v1` base URL.

## Startup & Migration Steps
1. Apply database migrations: `alembic -c backend/alembic.ini upgrade head`
2. Start FastAPI backend: `uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000`
3. Build frontend: `cd apps/web && npm run build` and serve `dist/`.
4. Verify health: `GET /api/v1/health` → `{"status":"ok","database":"ok","app_name":"BlueCarbon Sentinel"}`.

## Security Checklist
- Enforce HTTPS, `Secure` + `HttpOnly` + `SameSite` cookies, and explicit CORS allowlists.
- Never commit `.env`, SQLite databases, backups, or `backend/storage/` rasters.
- Keep inference endpoints behind authentication and project-level RBAC.
