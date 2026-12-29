# BlueCarbon Sentinel — Manual Browser Test Guide

Use this checklist when inspecting the running app at `http://127.0.0.1:5173/` (backend at `http://127.0.0.1:8000`).

## 1. Authentication
- Open `http://127.0.0.1:5173/login`.
- Verify invalid credentials show a visible error alert and keep the entered email.
- Sign in (or register a new account at `/register`) and confirm redirect to Overview (`/`).
- Refresh the page and verify session persistence.

## 2. Project Registration (Ansure Creek)
- Navigate to **Projects** → **New project**.
- Enter:
  - **Project name:** `Ansure Creek Mangrove Monitoring Pilot`
  - **Description:** `Research and development project for geospatial monitoring of mangrove ecosystems at Ansure Creek, Ratnagiri, Maharashtra.`
  - **Ecosystem:** `MANGROVE`
  - **Status:** `DRAFT`
  - **Country code:** `IN`
  - **State:** `Maharashtra`
  - **District:** `Ratnagiri`
  - **Site name:** `Ansure Creek`
  - **Latitude:** `16.5654`
  - **Longitude:** `73.3691`
  - **Declared area:** *(leave blank)*
- Submit and confirm the project appears in the Projects list and persists after refresh.

## 3. Project Geography & Boundary Upload
- Open the project workspace → **Project Geography**.
- Upload `data/fixtures/ansure_creek_provisional_aoi.geojson`.
- Confirm version `v1` is saved, geodesic area (~1,247 ha) is displayed, and the polygon renders on MapLibre.
- Refresh and verify the boundary remains visible.

## 4. EcoWatch, Model Assessment & FieldTrace
- Open **EcoWatch** and verify acquisition search, raster layer toggles, legends, and provenance badges.
- Open **Model Assessment** and confirm 10 m vs. 30 m grid metrics and exploratory GMW agreement label.
- Open **FieldTrace** and verify `SAMPLE_TARGET` (`◇`) vs. `FIELD_REFERENCE` (`●`) pins, manual observation creation, CSV/GeoJSON import, and review workflow.

## 5. Responsive Checks
- **Desktop (`1440×900`):** Sidebar visible, MapLibre controls unclipped, tables readable.
- **Mobile (`390×844`):** Sidebar collapses to drawer, no horizontal overflow on forms or tables.
