# BlueCarbon Sentinel — Geospatial Integrity Audit (P0)

## Executive Summary
The Myanmar map view was caused **solely** by an erroneous longitude value (`95.3691`) stored in project record `cd2b428b-536f-4035-85b8-4b7901c6ca80`. The original GeoJSON fixture, the upload/validation pipeline, the persisted `v1` boundary geometry, and MapLibre's `[longitude, latitude]` coordinate ordering are all correct.

## 1. Database Backup
- **Source DB:** `backend/data/bluecarbon_sentinel.db`
- **Backup created before correction:** `backend/data/bluecarbon_sentinel.db.bak_p0` (`167,936` bytes)

## 2. Project Records (Before & After)

| Project ID | Created (UTC) | Latitude | Longitude (Before) | Longitude (After) | Site | Boundary Versions |
| --- | --- | ---: | ---: | ---: | --- | --- |
| `73d644b4-b53c-43f3-b1fc-801f8e402976` | `2026-12-26 16:47:13` | `16.5654` | `73.3691` | `73.3691` (unchanged) | Ansure Creek | none |
| `cd2b428b-536f-4035-85b8-4b7901c6ca80` | `2026-12-26 16:57:51` | `16.5654` | **`95.3691`** | **`73.3691`** (corrected) | Ansure Creek | `v1` (preserved) |

## 3. Original Fixture vs. Persisted Boundary `v1`

| Property | Original Fixture (`data/fixtures/ansure_creek_provisional_aoi.geojson`) | Persisted `v1` (`cd2b428b-...`) | Match |
| --- | --- | --- | --- |
| GeoJSON type | `Feature` (`Polygon`) | `Polygon` | Exact |
| CRS | `EPSG:4326` (WGS84) | `EPSG:4326` (WGS84) | Exact |
| Shapely `is_valid` | `True` | `True` | Exact |
| `bounds (min_lon, min_lat, max_lon, max_lat)` | `(73.362, 16.564, 73.406, 16.588)` | `(73.362, 16.564, 73.406, 16.588)` | Exact |
| `centroid (lon, lat)` | `(73.384, 16.576)` | `(73.384, 16.576)` | Exact |
| Geodesic area (`WGS84`) | `1,247.18 ha` | `1,247.1783 ha` | Exact |
| Perimeter (`WGS84`) | `14,703.5 m` | `14,703.47 m` | Exact |

The `v1` boundary is genuinely located at **Ansure Creek, Ratnagiri District, Maharashtra, India** (`provisional_research_aoi`, `is_official_legal_boundary: false`). It is distinct from the separate ~23.22 ha notified Reserved Forest parcel.

## 4. Root Cause
1. No latitude/longitude reversal exists anywhere in the frontend form, API payload, Pydantic schema, SQLAlchemy model, or MapLibre rendering.
2. Project `cd2b428b-536f-4035-85b8-4b7901c6ca80` was saved with `longitude = 95.3691` (Myanmar / Andaman Sea) instead of `73.3691` (Ratnagiri, Maharashtra).
3. `ProjectMap` fits camera bounds across both the polygon (`73.362..73.406`) and the reference marker (`95.3691`), stretching the viewport across India and the Bay of Bengal toward Myanmar.
