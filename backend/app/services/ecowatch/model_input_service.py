"""Real-site 25-feature input assembly, alignment, QC, and readiness matrix for models/bluecarbon_v2.pt.

Never fabricates zero arrays or synthetic ancillary/SAR inputs. If any required source asset
is absent, non-overlapping, wrong CRS/shape, or fails numerical QC, the Readiness Matrix marks
that feature UNAVAILABLE or INVALID and blocks model inference cleanly.
"""

from __future__ import annotations

import json
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import urlparse, urlunparse

import numpy as np
import rasterio
from pyproj import Transformer
from pystac_client import Client
from pystac_client.stac_api_io import StacApiIO
from rasterio.crs import CRS
from rasterio.warp import Resampling, reproject
from rasterio.windows import Window, from_bounds
from shapely.geometry import box, shape
from shapely.ops import transform as shapely_transform

from app.core.config import Settings
from app.services.ecowatch.acquisition_service import AcquiredBandFile, sha256_file
from app.services.ecowatch.preprocessing_service import (
    SCL_VALID_CLASSES,
    AnalysisGrid,
    _reproject_band,
    _scale_reflectance,
    build_common_analysis_grid,
)
from app.services.ecowatch.stac_service import InternalAcquisition, StacProvider
from bluecarbon.features import FEATURE_NAMES_ANC_RADAR, S2_BANDS, ancillary_features, compute_features

# Map S2_BANDS order ("B2".."B12") -> STAC asset role name
S2_BAND_TO_ROLE: dict[str, str] = {
    "B2": "blue",
    "B3": "green",
    "B4": "red",
    "B5": "rededge1",
    "B6": "rededge2",
    "B7": "rededge3",
    "B8": "nir",
    "B8A": "nir08",
    "B11": "swir16",
    "B12": "swir22",
}

NATIVE_RESOLUTION_BY_FEATURE: dict[str, int] = {
    "B2": 10,
    "B3": 10,
    "B4": 10,
    "B5": 20,
    "B6": 20,
    "B7": 20,
    "B8": 10,
    "B8A": 20,
    "B11": 20,
    "B12": 20,
    "NDVI": 10,
    "NDWI": 10,
    "MNDWI": 20,
    "NDMI": 20,
    "ELEV": 30,
    "TIDAL": 30,
    "B2_CLEAR": 10,
    "B3_CLEAR": 10,
    "B4_CLEAR": 10,
    "B8_CLEAR": 10,
    "LN_B2_B3_CLEAR": 10,
    "LN_B3_B4_CLEAR": 10,
    "S1_VV": 10,
    "S1_VH": 10,
    "S1_VH_VV": 10,
}

# Minimum valid coverage across AOI (relative to SCL-valid pixels for S2 bands,
# or full AOI mask for static/multi-date inputs) before flagging PARTIAL.
MIN_AVAILABLE_COVERAGE = 0.80


@dataclass(frozen=True)
class AncillaryRasterSource:
    """Acquired and clipped local GeoTIFF + provenance metadata for one non-S2 source."""

    source_group: str
    status: str  # AVAILABLE | UNAVAILABLE | INVALID
    local_path: Path | None
    relpath: str | None
    sha256: str | None
    source_name: str
    asset_identifier: str
    reference_date: str | None
    original_crs: str | None
    original_resolution_m: int | None
    license: str
    transformation: str
    metadata: dict[str, Any] = field(default_factory=dict)
    reason: str | None = None


@dataclass(frozen=True)
class ModelInputBundle:
    """Validated 10m model-ready arrays, 25-feature readiness matrix, QC stats, and provenance."""

    ready_for_inference: bool
    status: str  # READY | UNAVAILABLE_MISSING_INPUTS | INVALID_INPUTS
    grid_10m: AnalysisGrid
    bands: np.ndarray | None  # (10, H, W) float32 reflectance in S2_BANDS order, NaN outside valid_mask
    anc: np.ndarray | None  # (10, H, W) float32 ancillary+radar stack
    valid_inference_mask: np.ndarray | None  # (H, W) bool
    readiness_matrix: list[dict[str, Any]]
    feature_qc: dict[str, Any]
    sources_metadata: dict[str, Any]
    input_artifacts: list[tuple[Path, str, str]]  # (path, provenance_class, description)
    warnings: list[str]
    reason: str


class ModelInputProvider(Protocol):
    """Swappable acquisition interface for the 25 U-Net inputs (real STAC/local or test fixtures)."""

    def acquire_s2_10band(
        self,
        *,
        acquisition: InternalAcquisition,
        boundary_geojson: dict[str, Any],
        out_dir: Path,
        storage_root: Path,
        tag: str,
    ) -> dict[str, AcquiredBandFile]: ...

    def acquire_clear_water_composite(
        self,
        *,
        boundary_geojson: dict[str, Any],
        target_date: date,
        grid_10m: AnalysisGrid,
        out_dir: Path,
        storage_root: Path,
        stac_provider: StacProvider,
        stac_collection: str,
    ) -> AncillaryRasterSource: ...

    def acquire_elevation(
        self,
        *,
        boundary_geojson: dict[str, Any],
        out_dir: Path,
        storage_root: Path,
    ) -> AncillaryRasterSource: ...

    def acquire_tidal_probability(
        self,
        *,
        boundary_geojson: dict[str, Any],
        out_dir: Path,
        storage_root: Path,
    ) -> AncillaryRasterSource: ...

    def acquire_sentinel1_rtc(
        self,
        *,
        boundary_geojson: dict[str, Any],
        target_date: date,
        out_dir: Path,
        storage_root: Path,
    ) -> AncillaryRasterSource: ...


def _sign_planetary_computer_href(href: str, collection: str, pc_stac_url: str) -> str:
    """Request an anonymous SAS token from Planetary Computer for a single collection."""
    parsed = urlparse(pc_stac_url)
    sas_url = f"{parsed.scheme}://{parsed.netloc}/api/sas/v1/token/{collection}"
    req = urllib.request.Request(sas_url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    token = payload.get("token")
    if not token:
        raise ValueError(f"Planetary Computer SAS endpoint returned no token for {collection}.")
    p = urlparse(href)
    q = f"{p.query}&{token}" if p.query else token
    return urlunparse((p.scheme, p.netloc, p.path, p.params, q, p.fragment))


def _clip_cog_to_aoi(
    href: str,
    boundary_geojson: dict[str, Any],
    out_path: Path,
    *,
    band_indexes: list[int] | None = None,
    pad_pixels: int = 3,
) -> dict[str, Any]:
    """Read only the AOI-intersecting window from a raster/COG and save a compressed GeoTIFF."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    aoi_wgs84 = shape(boundary_geojson)
    with rasterio.open(href) as src:
        if src.crs is None:
            raise ValueError(f"Source raster '{out_path.name}' is missing CRS metadata.")
        transformer = Transformer.from_crs("EPSG:4326", src.crs, always_xy=True)
        aoi_src = shapely_transform(transformer.transform, aoi_wgs84)
        minx, miny, maxx, maxy = aoi_src.bounds
        pad_x = abs(src.transform.a) * pad_pixels
        pad_y = abs(src.transform.e) * pad_pixels
        win = (
            from_bounds(minx - pad_x, miny - pad_y, maxx + pad_x, maxy + pad_y, src.transform)
            .round_offsets()
            .round_lengths()
        )
        clipped = win.intersection(Window(0, 0, src.width, src.height))
        if clipped.width <= 0 or clipped.height <= 0:
            raise ValueError("Source raster does not spatially intersect the project AOI.")
        indexes = band_indexes or list(range(1, src.count + 1))
        data = src.read(indexes, window=clipped)
        profile = src.profile.copy()
        profile.update(
            driver="GTiff",
            height=int(clipped.height),
            width=int(clipped.width),
            count=len(indexes),
            transform=src.window_transform(clipped),
            compress="deflate",
            tiled=False,
        )
        with rasterio.open(out_path, "w", **profile) as dst:
            dst.write(data)
        return {
            "crs": str(src.crs),
            "res": (abs(float(src.transform.a)), abs(float(src.transform.e))),
            "dtype": str(data.dtype),
            "nodata": src.nodata,
            "shape": [int(clipped.height), int(clipped.width)],
        }


class DefaultModelInputProvider:
    """Acquires genuine Sentinel-2 10-band, clear-water, NASADEM, Murray tidal, and Sentinel-1 RTC inputs."""

    def __init__(self, settings: Settings):
        self.settings = settings

    def acquire_s2_10band(
        self,
        *,
        acquisition: InternalAcquisition,
        boundary_geojson: dict[str, Any],
        out_dir: Path,
        storage_root: Path,
        tag: str,
    ) -> dict[str, AcquiredBandFile]:
        out_dir.mkdir(parents=True, exist_ok=True)
        aoi_wgs84 = shape(boundary_geojson)
        roles_needed = [*S2_BAND_TO_ROLE.values(), "scl"]
        acquired: dict[str, AcquiredBandFile] = {}

        def _fetch_one_band(role: str) -> tuple[str, AcquiredBandFile] | None:
            ref = acquisition.assets_by_role.get(role)
            if ref is None:
                return None
            out_path = out_dir / f"{tag}_{role}.tif"
            with rasterio.open(ref.href) as src:
                transformer = Transformer.from_crs("EPSG:4326", src.crs, always_xy=True)
                aoi_src = shapely_transform(transformer.transform, aoi_wgs84)
                minx, miny, maxx, maxy = aoi_src.bounds
                pad_x = abs(src.transform.a) * 2.0
                pad_y = abs(src.transform.e) * 2.0
                win = (
                    from_bounds(minx - pad_x, miny - pad_y, maxx + pad_x, maxy + pad_y, src.transform)
                    .round_offsets()
                    .round_lengths()
                )
                clipped = win.intersection(Window(0, 0, src.width, src.height))
                if clipped.width <= 0 or clipped.height <= 0:
                    raise ValueError(f"Asset '{role}' for '{acquisition.sanitized.item_id}' does not overlap AOI.")
                data = src.read(1, window=clipped)
                profile = src.profile.copy()
                profile.update(
                    driver="GTiff",
                    height=int(clipped.height),
                    width=int(clipped.width),
                    count=1,
                    transform=src.window_transform(clipped),
                    compress="deflate",
                    tiled=False,
                )
                if ref.nodata is not None:
                    profile["nodata"] = ref.nodata
                with rasterio.open(out_path, "w", **profile) as dst:
                    dst.write(data, 1)

            return role, AcquiredBandFile(
                role=role,
                asset_key=ref.key,
                local_path=out_path,
                relpath=out_path.relative_to(storage_root).as_posix(),
                sha256=sha256_file(out_path),
                size_bytes=out_path.stat().st_size,
                scale=ref.scale,
                offset=ref.offset,
                nodata=ref.nodata,
                source_resolution_m=ref.resolution_m,
            )

        with ThreadPoolExecutor(max_workers=6) as pool:
            for res in pool.map(_fetch_one_band, roles_needed):
                if res is not None:
                    acquired[res[0]] = res[1]
        return acquired

    def acquire_clear_water_composite(
        self,
        *,
        boundary_geojson: dict[str, Any],
        target_date: date,
        grid_10m: AnalysisGrid,
        out_dir: Path,
        storage_root: Path,
        stac_provider: StacProvider,
        stac_collection: str,
    ) -> AncillaryRasterSource:
        out_dir.mkdir(parents=True, exist_ok=True)
        year_start = date(target_date.year, 1, 1)
        year_end = date(target_date.year, 12, 31)
        try:
            candidates = stac_provider.search_acquisitions(
                boundary_geojson=boundary_geojson,
                start_date=year_start,
                end_date=year_end,
                max_cloud_cover=30.0,
                collection=stac_collection,
                limit=60,
            )
        except Exception as exc:
            return AncillaryRasterSource(
                source_group="CLEAR_WATER",
                status="UNAVAILABLE",
                local_path=None,
                relpath=None,
                sha256=None,
                source_name="AWS Earth Search Sentinel-2 L2A multi-date clear composite",
                asset_identifier=f"{stac_collection}/{year_start.isoformat()}..{year_end.isoformat()}",
                reference_date=f"{year_start.isoformat()}..{year_end.isoformat()}",
                original_crs="UTM (MGRS)",
                original_resolution_m=10,
                license="Copernicus Sentinel-2 Data License",
                transformation="clearest 20% B8 median per pixel",
                reason=f"STAC clear-water search failed: {exc}",
            )

        required_cw = ("blue", "green", "red", "nir", "scl")
        usable = [
            c
            for c in candidates
            if all(r in c.assets_by_role for r in required_cw) and c.sanitized.aoi_overlap_pct >= 90.0
        ]
        # Prefer lowest-cloud unique dates up to configured cap
        usable.sort(
            key=lambda c: (
                c.sanitized.cloud_cover_pct if c.sanitized.cloud_cover_pct is not None else 100.0,
                abs((c.sanitized.acquired_at.date() - target_date).days) if c.sanitized.acquired_at else 999,
            )
        )
        seen_days: set[str] = set()
        selected: list[InternalAcquisition] = []
        for item in usable:
            day_key = item.sanitized.acquired_at.date().isoformat() if item.sanitized.acquired_at else item.sanitized.item_id
            if day_key in seen_days:
                continue
            seen_days.add(day_key)
            selected.append(item)
            if len(selected) >= self.settings.bcs_clear_water_max_scenes:
                break

        if len(selected) < 2:
            return AncillaryRasterSource(
                source_group="CLEAR_WATER",
                status="UNAVAILABLE",
                local_path=None,
                relpath=None,
                sha256=None,
                source_name="AWS Earth Search Sentinel-2 L2A multi-date clear composite",
                asset_identifier=f"{stac_collection}/{year_start.isoformat()}..{year_end.isoformat()}",
                reference_date=f"{year_start.isoformat()}..{year_end.isoformat()}",
                original_crs="UTM (MGRS)",
                original_resolution_m=10,
                license="Copernicus Sentinel-2 Data License",
                transformation="clearest 20% B8 median per pixel",
                reason=(
                    f"Only {len(selected)} low-cloud Sentinel-2 scenes found in {target_date.year}; "
                    "multi-date clear-water composite requires at least 2 scenes."
                ),
            )

        stacks: dict[str, list[np.ndarray]] = {"blue": [], "green": [], "red": [], "nir": []}
        tmp_dir = out_dir / "cw_tmp"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        used_items: list[dict[str, Any]] = []

        for idx, acq in enumerate(selected):
            try:
                band_files = self.acquire_s2_10band_subset(
                    acq=acq,
                    roles=required_cw,
                    boundary_geojson=boundary_geojson,
                    out_dir=tmp_dir,
                    storage_root=storage_root,
                    tag=f"cw{idx:02d}",
                )
                scl_raw = _reproject_band(
                    band_files["scl"], grid_10m, Resampling.nearest, np.dtype("uint8"), 0
                )
                scl_ok = grid_10m.aoi_mask & np.isin(scl_raw, SCL_VALID_CLASSES)
                if int(scl_ok.sum()) == 0:
                    continue
                scene_bands: dict[str, np.ndarray] = {}
                scene_valid = scl_ok.copy()
                for role in ("blue", "green", "red", "nir"):
                    raw_arr = _reproject_band(
                        band_files[role], grid_10m, Resampling.bilinear, np.dtype("float32"), 0.0
                    )
                    refl, raw_ok = _scale_reflectance(raw_arr, band_files[role])
                    refl = np.clip(refl, 0.0, 1.0)
                    scene_valid &= raw_ok & np.isfinite(refl)
                    scene_bands[role] = refl
                for role in ("blue", "green", "red", "nir"):
                    arr = np.where(scene_valid, scene_bands[role], np.nan).astype(np.float32)
                    stacks[role].append(arr)
                used_items.append(
                    {
                        "item_id": acq.sanitized.item_id,
                        "acquired_at": acq.sanitized.acquired_at.isoformat() if acq.sanitized.acquired_at else None,
                        "cloud_cover_pct": acq.sanitized.cloud_cover_pct,
                    }
                )
            except Exception:
                continue

        # Clean intermediate scratch tiles after building the composite raster
        for p in tmp_dir.glob("*.tif"):
            p.unlink(missing_ok=True)
        tmp_dir.rmdir()

        if len(used_items) < 2:
            return AncillaryRasterSource(
                source_group="CLEAR_WATER",
                status="UNAVAILABLE",
                local_path=None,
                relpath=None,
                sha256=None,
                source_name="AWS Earth Search Sentinel-2 L2A multi-date clear composite",
                asset_identifier=f"{stac_collection}/{year_start.isoformat()}..{year_end.isoformat()}",
                reference_date=f"{year_start.isoformat()}..{year_end.isoformat()}",
                original_crs="UTM (MGRS)",
                original_resolution_m=10,
                license="Copernicus Sentinel-2 Data License",
                transformation="clearest 20% B8 median per pixel",
                reason="Insufficient valid clear pixels across candidate scenes.",
            )

        b8_stack = np.stack(stacks["nir"], axis=0)  # (N, H, W)
        # Replicates bluecarbon.gee.clear_water_composite: 20th-percentile NIR threshold -> median
        with np.errstate(all="ignore"):
            p20 = np.nanpercentile(b8_stack, 20.0, axis=0)
            low_nir_mask = np.isfinite(b8_stack) & (b8_stack <= p20[None, ...])
            composite_bands: list[np.ndarray] = []
            for role in ("blue", "green", "red", "nir"):
                stk = np.stack(stacks[role], axis=0)
                med_all = np.nanmedian(stk, axis=0)
                low_vals = np.where(low_nir_mask, stk, np.nan)
                med_low = np.nanmedian(low_vals, axis=0)
                merged = np.where(np.isfinite(med_low), med_low, med_all).astype(np.float32)
                composite_bands.append(merged)

        out_path = out_dir / "clear_water_b2_b3_b4_b8.tif"
        out_arr = np.stack(composite_bands, axis=0).astype(np.float32)
        with rasterio.open(
            out_path,
            "w",
            driver="GTiff",
            height=grid_10m.height,
            width=grid_10m.width,
            count=4,
            dtype="float32",
            crs=CRS.from_epsg(grid_10m.crs_epsg),
            transform=grid_10m.transform,
            nodata=float("nan"),
            compress="deflate",
        ) as dst:
            dst.write(out_arr)

        dates = [u["acquired_at"][:10] for u in used_items if u.get("acquired_at")]
        date_span = f"{min(dates)}..{max(dates)}" if dates else str(target_date.year)
        return AncillaryRasterSource(
            source_group="CLEAR_WATER",
            status="AVAILABLE",
            local_path=out_path,
            relpath=out_path.relative_to(storage_root).as_posix(),
            sha256=sha256_file(out_path),
            source_name="AWS Earth Search Sentinel-2 L2A multi-date clear composite",
            asset_identifier=f"{len(used_items)} Sentinel-2 L2A scenes ({date_span})",
            reference_date=date_span,
            original_crs=grid_10m.crs_str,
            original_resolution_m=10,
            license="Copernicus Sentinel-2 Data License",
            transformation="SCL {4,5,6} masked, single BOA offset, median of pixels <= p20(B08)",
            metadata={
                "scene_count": len(used_items),
                "date_range": date_span,
                "scenes": used_items,
            },
        )

    def acquire_s2_10band_subset(
        self,
        *,
        acq: InternalAcquisition,
        roles: tuple[str, ...],
        boundary_geojson: dict[str, Any],
        out_dir: Path,
        storage_root: Path,
        tag: str,
    ) -> dict[str, AcquiredBandFile]:
        aoi_wgs84 = shape(boundary_geojson)
        out: dict[str, AcquiredBandFile] = {}
        def _fetch_cw_role(role: str) -> tuple[str, AcquiredBandFile]:
            ref = acq.assets_by_role[role]
            p = out_dir / f"{tag}_{role}.tif"
            with rasterio.open(ref.href) as src:
                transformer = Transformer.from_crs("EPSG:4326", src.crs, always_xy=True)
                aoi_src = shapely_transform(transformer.transform, aoi_wgs84)
                minx, miny, maxx, maxy = aoi_src.bounds
                pad_x = abs(src.transform.a) * 2.0
                pad_y = abs(src.transform.e) * 2.0
                win = (
                    from_bounds(minx - pad_x, miny - pad_y, maxx + pad_x, maxy + pad_y, src.transform)
                    .round_offsets()
                    .round_lengths()
                )
                clipped = win.intersection(Window(0, 0, src.width, src.height))
                data = src.read(1, window=clipped)
                profile = src.profile.copy()
                profile.update(
                    driver="GTiff",
                    height=int(clipped.height),
                    width=int(clipped.width),
                    count=1,
                    transform=src.window_transform(clipped),
                    compress="deflate",
                    tiled=False,
                )
                if ref.nodata is not None:
                    profile["nodata"] = ref.nodata
                with rasterio.open(p, "w", **profile) as dst:
                    dst.write(data, 1)
            return role, AcquiredBandFile(
                role=role,
                asset_key=ref.key,
                local_path=p,
                relpath=p.relative_to(storage_root).as_posix(),
                sha256="",
                size_bytes=0,
                scale=ref.scale,
                offset=ref.offset,
                nodata=ref.nodata,
                source_resolution_m=ref.resolution_m,
            )

        with ThreadPoolExecutor(max_workers=5) as pool:
            for role, bf in pool.map(_fetch_cw_role, roles):
                out[role] = bf
        return out

    def acquire_elevation(
        self,
        *,
        boundary_geojson: dict[str, Any],
        out_dir: Path,
        storage_root: Path,
    ) -> AncillaryRasterSource:
        try:
            cat = Client.open(
                self.settings.bcs_pc_stac_api_url,
                stac_io=StacApiIO(timeout=8, max_retries=1),
            )
            items = list(cat.search(collections=["nasadem"], intersects=boundary_geojson).items())
            if not items:
                return AncillaryRasterSource(
                    source_group="ELEV",
                    status="UNAVAILABLE",
                    local_path=None,
                    relpath=None,
                    sha256=None,
                    source_name="NASADEM HGT v001 (Microsoft Planetary Computer)",
                    asset_identifier="nasadem",
                    reference_date="2000-02 (SRTM/NASADEM HGT v001)",
                    original_crs="EPSG:4326",
                    original_resolution_m=30,
                    license="NASA/USGS Public Domain (CC0-1.0)",
                    transformation="Bilinear warp 30m -> 10m UTM; clip[-10,60]/60",
                    reason="No NASADEM HGT tile found intersecting project AOI.",
                )
            item = items[0]
            asset = item.assets.get("elevation")
            if asset is None:
                raise ValueError(f"NASADEM item '{item.id}' missing 'elevation' asset.")
            signed_href = _sign_planetary_computer_href(
                asset.href, "nasadem", self.settings.bcs_pc_stac_api_url
            )
            out_path = out_dir / "nasadem_elevation.tif"
            meta = _clip_cog_to_aoi(signed_href, boundary_geojson, out_path, band_indexes=[1])
            return AncillaryRasterSource(
                source_group="ELEV",
                status="AVAILABLE",
                local_path=out_path,
                relpath=out_path.relative_to(storage_root).as_posix(),
                sha256=sha256_file(out_path),
                source_name="NASADEM HGT v001 (Microsoft Planetary Computer)",
                asset_identifier=item.id,
                reference_date="2000-02 (SRTM/NASADEM HGT v001)",
                original_crs=meta["crs"],
                original_resolution_m=30,
                license="NASA/USGS Public Domain (CC0-1.0)",
                transformation="Meters above EGM96/WGS84 geoid -> bilinear to 10m UTM -> clip[-10,60]/60",
                metadata=meta,
            )
        except Exception as exc:
            return AncillaryRasterSource(
                source_group="ELEV",
                status="UNAVAILABLE",
                local_path=None,
                relpath=None,
                sha256=None,
                source_name="NASADEM HGT v001 (Microsoft Planetary Computer)",
                asset_identifier="nasadem",
                reference_date="2000-02",
                original_crs="EPSG:4326",
                original_resolution_m=30,
                license="NASA/USGS Public Domain (CC0-1.0)",
                transformation="Bilinear warp 30m -> 10m UTM",
                reason=f"Failed to acquire NASADEM elevation: {exc}",
            )

    def acquire_tidal_probability(
        self,
        *,
        boundary_geojson: dict[str, Any],
        out_dir: Path,
        storage_root: Path,
    ) -> AncillaryRasterSource:
        murray_dir = self.settings.murray_reference_root
        candidates = sorted(murray_dir.glob("*.tif")) if murray_dir.exists() else []
        if not candidates:
            return AncillaryRasterSource(
                source_group="TIDAL",
                status="UNAVAILABLE",
                local_path=None,
                relpath=None,
                sha256=None,
                source_name="Murray et al. (2022) Global Intertidal Change v1.0.1 twprobabilityEnd",
                asset_identifier="murray-gic-v1.0.1-twprobabilityEnd",
                reference_date="2017-2019 epoch (twprobabilityEnd)",
                original_crs="EPSG:4326",
                original_resolution_m=30,
                license="CC-BY-4.0 (doi:10.1126/science.abm9583)",
                transformation="Probability [0,100]% -> bilinear 30m->10m UTM -> clip[0,100]/100",
                reason=(
                    "No Murray twprobabilityEnd reference GeoTIFF present in local reference storage "
                    "(backend/storage/reference/murray/v1.0.1)."
                ),
            )

        aoi_wgs84 = shape(boundary_geojson)
        for cand in candidates:
            try:
                with rasterio.open(cand) as src:
                    src_bounds = box(*src.bounds)
                    transformer = Transformer.from_crs("EPSG:4326", src.crs, always_xy=True)
                    aoi_src = shapely_transform(transformer.transform, aoi_wgs84)
                    if not src_bounds.contains(aoi_src) and not src_bounds.intersects(aoi_src):
                        continue
                out_path = out_dir / "murray_twprobabilityEnd.tif"
                meta = _clip_cog_to_aoi(str(cand), boundary_geojson, out_path, band_indexes=[1])
                return AncillaryRasterSource(
                    source_group="TIDAL",
                    status="AVAILABLE",
                    local_path=out_path,
                    relpath=out_path.relative_to(storage_root).as_posix(),
                    sha256=sha256_file(out_path),
                    source_name="Murray et al. (2022) Global Intertidal Change v1.0.1 twprobabilityEnd",
                    asset_identifier=cand.name,
                    reference_date="2017-2019 historical tidal-wetland probability (NOT live tide height)",
                    original_crs=meta["crs"],
                    original_resolution_m=30,
                    license="CC-BY-4.0 (doi:10.1126/science.abm9583)",
                    transformation="Byte probability [0,100]% -> bilinear 30m->10m UTM -> /100.0",
                    metadata={**meta, "source_file_sha256": sha256_file(cand)},
                )
            except Exception:
                continue

        return AncillaryRasterSource(
            source_group="TIDAL",
            status="UNAVAILABLE",
            local_path=None,
            relpath=None,
            sha256=None,
            source_name="Murray et al. (2022) Global Intertidal Change v1.0.1 twprobabilityEnd",
            asset_identifier="murray-gic-v1.0.1-twprobabilityEnd",
            reference_date="2017-2019",
            original_crs="EPSG:4326",
            original_resolution_m=30,
            license="CC-BY-4.0 (doi:10.1126/science.abm9583)",
            transformation="Probability [0,100]% -> /100.0",
            reason="Cached Murray twprobabilityEnd reference files do not intersect this project AOI.",
        )

    def acquire_sentinel1_rtc(
        self,
        *,
        boundary_geojson: dict[str, Any],
        target_date: date,
        out_dir: Path,
        storage_root: Path,
    ) -> AncillaryRasterSource:
        out_dir.mkdir(parents=True, exist_ok=True)
        win_days = self.settings.bcs_s1_window_days
        dt_start = (target_date - timedelta(days=win_days)).isoformat()
        dt_end = (target_date + timedelta(days=win_days)).isoformat()
        try:
            cat = Client.open(
                self.settings.bcs_pc_stac_api_url,
                stac_io=StacApiIO(timeout=8, max_retries=1),
            )
            items = list(
                cat.search(
                    collections=["sentinel-1-rtc"],
                    intersects=boundary_geojson,
                    datetime=f"{dt_start}/{dt_end}",
                    limit=20,
                ).items()
            )
            iw_items = [
                it
                for it in items
                if "vv" in it.assets
                and "vh" in it.assets
                and it.properties.get("sar:instrument_mode", "IW") == "IW"
            ]
            if not iw_items:
                return AncillaryRasterSource(
                    source_group="SENTINEL_1_SAR",
                    status="UNAVAILABLE",
                    local_path=None,
                    relpath=None,
                    sha256=None,
                    source_name="Sentinel-1 C-band RTC (Microsoft Planetary Computer)",
                    asset_identifier=f"sentinel-1-rtc/{dt_start}..{dt_end}",
                    reference_date=f"{dt_start}..{dt_end}",
                    original_crs="UTM",
                    original_resolution_m=10,
                    license="Copernicus Sentinel-1 Data License",
                    transformation="Linear gamma0 -> 10*log10(gamma0) dB median mosaic",
                    reason=f"No IW dual-pol (VV+VH) Sentinel-1 RTC scenes found within ±{win_days} days of {target_date}.",
                )

            # Sort by temporal proximity to target S2 observation and lock onto nearest orbit geometry
            def _delta_days(it: Any) -> float:
                if it.datetime is None:
                    return 9999.0
                return abs((it.datetime.date() - target_date).days)

            iw_items.sort(key=_delta_days)
            anchor = iw_items[0]
            anchor_orbit_state = anchor.properties.get("sat:orbit_state")
            anchor_rel_orbit = anchor.properties.get("sat:relative_orbit")
            same_geom = [
                it
                for it in iw_items
                if it.properties.get("sat:orbit_state") == anchor_orbit_state
                and it.properties.get("sat:relative_orbit") == anchor_rel_orbit
            ][:4]

            grid_10m = build_common_analysis_grid(
                boundary_geojson, resolution_m=self.settings.bcs_unet_resolution_m
            )
            vv_stack: list[np.ndarray] = []
            vh_stack: list[np.ndarray] = []
            used_scenes: list[dict[str, Any]] = []
            tmp_dir = out_dir / "s1_tmp"
            tmp_dir.mkdir(parents=True, exist_ok=True)

            for idx, it in enumerate(same_geom):
                try:
                    vv_href = _sign_planetary_computer_href(
                        it.assets["vv"].href, "sentinel-1-rtc", self.settings.bcs_pc_stac_api_url
                    )
                    vh_href = _sign_planetary_computer_href(
                        it.assets["vh"].href, "sentinel-1-rtc", self.settings.bcs_pc_stac_api_url
                    )
                    vv_raw_p = tmp_dir / f"s1_{idx}_vv.tif"
                    vh_raw_p = tmp_dir / f"s1_{idx}_vh.tif"
                    _clip_cog_to_aoi(vv_href, boundary_geojson, vv_raw_p, band_indexes=[1])
                    _clip_cog_to_aoi(vh_href, boundary_geojson, vh_raw_p, band_indexes=[1])

                    vv_warp = np.full((grid_10m.height, grid_10m.width), np.nan, dtype=np.float32)
                    vh_warp = np.full((grid_10m.height, grid_10m.width), np.nan, dtype=np.float32)
                    for src_p, dst_arr in ((vv_raw_p, vv_warp), (vh_raw_p, vh_warp)):
                        with rasterio.open(src_p) as s:
                            reproject(
                                source=rasterio.band(s, 1),
                                destination=dst_arr,
                                src_transform=s.transform,
                                src_crs=s.crs,
                                dst_transform=grid_10m.transform,
                                dst_crs=CRS.from_epsg(grid_10m.crs_epsg),
                                resampling=Resampling.bilinear,
                                src_nodata=s.nodata,
                                dst_nodata=np.nan,
                            )
                    # Convert linear RTC gamma0 -> dB (strictly reject <=0 linear values as invalid)
                    with np.errstate(divide="ignore", invalid="ignore"):
                        vv_db = np.where(np.isfinite(vv_warp) & (vv_warp > 0.0), 10.0 * np.log10(vv_warp), np.nan)
                        vh_db = np.where(np.isfinite(vh_warp) & (vh_warp > 0.0), 10.0 * np.log10(vh_warp), np.nan)
                    vv_stack.append(vv_db.astype(np.float32))
                    vh_stack.append(vh_db.astype(np.float32))
                    dt_str = it.datetime.isoformat() if it.datetime else None
                    used_scenes.append(
                        {
                            "item_id": it.id,
                            "acquired_at": dt_str,
                            "delta_days_from_s2": int((it.datetime.date() - target_date).days) if it.datetime else None,
                            "orbit_state": anchor_orbit_state,
                            "relative_orbit": anchor_rel_orbit,
                        }
                    )
                except Exception:
                    continue

            for p in tmp_dir.glob("*.tif"):
                p.unlink(missing_ok=True)
            tmp_dir.rmdir()

            if not used_scenes:
                return AncillaryRasterSource(
                    source_group="SENTINEL_1_SAR",
                    status="UNAVAILABLE",
                    local_path=None,
                    relpath=None,
                    sha256=None,
                    source_name="Sentinel-1 C-band RTC (Microsoft Planetary Computer)",
                    asset_identifier=anchor.id,
                    reference_date=anchor.datetime.isoformat() if anchor.datetime else None,
                    original_crs=grid_10m.crs_str,
                    original_resolution_m=10,
                    license="Copernicus Sentinel-1 Data License",
                    transformation="Linear gamma0 -> dB median",
                    reason="Sentinel-1 RTC assets could not be read over the AOI.",
                )

            with np.errstate(all="ignore"):
                vv_med_db = np.nanmedian(np.stack(vv_stack, axis=0), axis=0).astype(np.float32)
                vh_med_db = np.nanmedian(np.stack(vh_stack, axis=0), axis=0).astype(np.float32)

            out_path = out_dir / "sentinel1_rtc_vv_vh_db.tif"
            with rasterio.open(
                out_path,
                "w",
                driver="GTiff",
                height=grid_10m.height,
                width=grid_10m.width,
                count=2,
                dtype="float32",
                crs=CRS.from_epsg(grid_10m.crs_epsg),
                transform=grid_10m.transform,
                nodata=float("nan"),
                compress="deflate",
            ) as dst:
                dst.write(np.stack([vv_med_db, vh_med_db], axis=0))

            nearest = used_scenes[0]
            return AncillaryRasterSource(
                source_group="SENTINEL_1_SAR",
                status="AVAILABLE",
                local_path=out_path,
                relpath=out_path.relative_to(storage_root).as_posix(),
                sha256=sha256_file(out_path),
                source_name="Sentinel-1 C-band RTC (Microsoft Planetary Computer)",
                asset_identifier=", ".join(s["item_id"] for s in used_scenes),
                reference_date=nearest["acquired_at"],
                original_crs=grid_10m.crs_str,
                original_resolution_m=10,
                license="Copernicus Sentinel-1 Data License",
                transformation=(
                    f"IW {anchor_orbit_state} rel_orbit={anchor_rel_orbit} linear gamma0 -> 10*log10(gamma0) dB "
                    f"(median across {len(used_scenes)} same-orbit scenes; *100 for anc input); "
                    "NOTE: RTC gamma0 vs training GRD sigma0"
                ),
                metadata={
                    "scene_count": len(used_scenes),
                    "nearest_scene_id": nearest["item_id"],
                    "nearest_acquired_at": nearest["acquired_at"],
                    "nearest_delta_days": nearest["delta_days_from_s2"],
                    "orbit_state": anchor_orbit_state,
                    "relative_orbit": anchor_rel_orbit,
                    "calibration": "RTC gamma0 -> dB (upstream training used GEE S1_GRD sigma0 dB)",
                    "scenes": used_scenes,
                },
            )
        except Exception as exc:
            return AncillaryRasterSource(
                source_group="SENTINEL_1_SAR",
                status="UNAVAILABLE",
                local_path=None,
                relpath=None,
                sha256=None,
                source_name="Sentinel-1 C-band RTC (Microsoft Planetary Computer)",
                asset_identifier="sentinel-1-rtc",
                reference_date=None,
                original_crs="UTM",
                original_resolution_m=10,
                license="Copernicus Sentinel-1 Data License",
                transformation="Linear gamma0 -> dB",
                reason=f"Failed to acquire Sentinel-1 RTC: {exc}",
            )


def _compute_qc_stats(arr: np.ndarray, valid_mask: np.ndarray) -> dict[str, Any]:
    """Summarize numerical distribution and nodata counts for one 2D layer inside AOI."""
    vals = arr[valid_mask]
    finite_vals = vals[np.isfinite(vals)]
    total = int(valid_mask.sum())
    valid_cnt = int(finite_vals.size)
    nodata_cnt = int(total - valid_cnt)
    if valid_cnt == 0:
        return {
            "valid_pixels": 0,
            "nodata_pixels": nodata_cnt,
            "valid_fraction": 0.0,
            "min": None,
            "p5": None,
            "p50": None,
            "mean": None,
            "p95": None,
            "max": None,
            "std": None,
        }
    return {
        "valid_pixels": valid_cnt,
        "nodata_pixels": nodata_cnt,
        "valid_fraction": round(valid_cnt / total, 4) if total > 0 else 0.0,
        "min": round(float(np.min(finite_vals)), 5),
        "p5": round(float(np.percentile(finite_vals, 5)), 5),
        "p50": round(float(np.median(finite_vals)), 5),
        "mean": round(float(np.mean(finite_vals)), 5),
        "p95": round(float(np.percentile(finite_vals, 95)), 5),
        "max": round(float(np.max(finite_vals)), 5),
        "std": round(float(np.std(finite_vals)), 5),
    }


def _reproject_geotiff_band(
    path: Path,
    band_index: int,
    grid: AnalysisGrid,
    resampling: Resampling,
) -> np.ndarray:
    dst = np.full((grid.height, grid.width), np.nan, dtype=np.float32)
    with rasterio.open(path) as src:
        if src.crs is None or src.count < band_index:
            raise ValueError(f"Raster '{path.name}' invalid CRS or missing band {band_index}.")
        reproject(
            source=rasterio.band(src, band_index),
            destination=dst,
            src_transform=src.transform,
            src_crs=src.crs,
            dst_transform=grid.transform,
            dst_crs=CRS.from_epsg(grid.crs_epsg),
            resampling=resampling,
            src_nodata=src.nodata,
            dst_nodata=np.nan,
        )
    return dst


def prepare_unet_inputs_for_epoch(
    *,
    acquisition: InternalAcquisition,
    boundary_geojson: dict[str, Any],
    run_dir: Path,
    storage_root: Path,
    settings: Settings,
    stac_provider: StacProvider,
    model_input_provider: ModelInputProvider | None = None,
    tag: str = "t2",
) -> ModelInputBundle:
    """Acquire, align to 10m UTM, validate, and assemble all 25 U-Net features + Readiness Matrix."""
    provider = model_input_provider or DefaultModelInputProvider(settings)
    inputs_dir = run_dir / "model_inputs"
    grid_10m = build_common_analysis_grid(
        boundary_geojson, resolution_m=settings.bcs_unet_resolution_m
    )
    target_date = (
        acquisition.sanitized.acquired_at.date()
        if acquisition.sanitized.acquired_at is not None
        else date.today()
    )

    # 1. Acquire S2 10-band + SCL
    s2_files = provider.acquire_s2_10band(
        acquisition=acquisition,
        boundary_geojson=boundary_geojson,
        out_dir=inputs_dir / "s2",
        storage_root=storage_root,
        tag=tag,
    )

    # 2. Acquire multi-date clear-water composite, NASADEM, Murray tidal probability, Sentinel-1 RTC
    cw_src = provider.acquire_clear_water_composite(
        boundary_geojson=boundary_geojson,
        target_date=target_date,
        grid_10m=grid_10m,
        out_dir=inputs_dir / "clear_water",
        storage_root=storage_root,
        stac_provider=stac_provider,
        stac_collection=acquisition.sanitized.collection,
    )
    elev_src = provider.acquire_elevation(
        boundary_geojson=boundary_geojson,
        out_dir=inputs_dir / "elevation",
        storage_root=storage_root,
    )
    tidal_src = provider.acquire_tidal_probability(
        boundary_geojson=boundary_geojson,
        out_dir=inputs_dir / "tidal",
        storage_root=storage_root,
    )
    s1_src = provider.acquire_sentinel1_rtc(
        boundary_geojson=boundary_geojson,
        target_date=target_date,
        out_dir=inputs_dir / "sentinel1",
        storage_root=storage_root,
    )

    input_artifacts: list[tuple[Path, str, str]] = []
    for role, bf in sorted(s2_files.items()):
        input_artifacts.append(
            (bf.local_path, "OBSERVED", f"U-Net 10-band Sentinel-2 input ({bf.asset_key}, role={role})")
        )
    for src_obj, prov_cls in (
        (cw_src, "DERIVED"),
        (elev_src, "REFERENCE_PRODUCT"),
        (tidal_src, "REFERENCE_PRODUCT"),
        (s1_src, "OBSERVED"),
    ):
        if src_obj.local_path and src_obj.local_path.exists():
            input_artifacts.append(
                (src_obj.local_path, prov_cls, f"U-Net input source ({src_obj.source_group}: {src_obj.source_name})")
            )

    aoi_mask = grid_10m.aoi_mask
    aoi_total = int(aoi_mask.sum())

    # 3. Reproject S2 bands & SCL onto 10m UTM grid
    scl_ok_10m = np.zeros((grid_10m.height, grid_10m.width), dtype=bool)
    if "scl" in s2_files:
        scl_10m = _reproject_band(
            s2_files["scl"], grid_10m, Resampling.nearest, np.dtype("uint8"), 0
        )
        scl_ok_10m = aoi_mask & np.isin(scl_10m, SCL_VALID_CLASSES)
    scl_ok_count = int(scl_ok_10m.sum())

    s2_arrays: dict[str, np.ndarray] = {}
    s2_valid_per_band: dict[str, np.ndarray] = {}
    s2_meta_per_band: dict[str, dict[str, Any]] = {}

    for band_name in S2_BANDS:
        role = S2_BAND_TO_ROLE[band_name]
        bf = s2_files.get(role)
        if bf is None or not bf.local_path.exists():
            s2_meta_per_band[band_name] = {
                "status": "UNAVAILABLE",
                "reason": f"Missing STAC band role '{role}' ({band_name}).",
            }
            continue
        try:
            raw_arr = _reproject_band(bf, grid_10m, Resampling.bilinear, np.dtype("float32"), 0.0)
            refl, raw_ok = _scale_reflectance(raw_arr, bf)
            # Clamp valid spectral reflectance cleanly into [0.0, 1.5] so compute_features() sees
            # normalized 0..1 floats (nanmax <= 1.5 < 2.0, avoiding integer rescaling heuristic)
            valid_px = aoi_mask & (scl_ok_10m if "scl" in s2_files else True) & raw_ok & np.isfinite(refl)
            cleaned = np.where(valid_px, np.clip(refl, 0.0, 1.5), np.nan).astype(np.float32)
            denom = scl_ok_count if ("scl" in s2_files and scl_ok_count > 0) else aoi_total
            cov = float(valid_px.sum() / denom) if denom > 0 else 0.0
            stat = (
                "AVAILABLE"
                if cov >= MIN_AVAILABLE_COVERAGE
                else ("PARTIAL" if cov > 0.0 else "UNAVAILABLE")
            )
            s2_arrays[band_name] = cleaned
            s2_valid_per_band[band_name] = valid_px
            s2_meta_per_band[band_name] = {
                "status": stat,
                "coverage": round(cov, 4),
                "bf": bf,
                "qc": _compute_qc_stats(cleaned, scl_ok_10m if scl_ok_count > 0 else aoi_mask),
            }
        except Exception as exc:
            s2_meta_per_band[band_name] = {
                "status": "INVALID",
                "reason": f"Raster validation error for {band_name}: {exc}",
            }

    # 4. Reproject & validate ancillary/SAR sources onto exact 10m grid
    warnings: list[str] = []
    anc_arrays: dict[str, np.ndarray] = {}
    anc_valid: dict[str, np.ndarray] = {}
    anc_qc: dict[str, Any] = {}

    # Elevation
    if elev_src.status == "AVAILABLE" and elev_src.local_path and elev_src.local_path.exists():
        try:
            elev_arr = _reproject_geotiff_band(elev_src.local_path, 1, grid_10m, Resampling.bilinear)
            v_elev = aoi_mask & np.isfinite(elev_arr) & (elev_arr > -100.0) & (elev_arr < 8000.0)
            cov = float(v_elev.sum() / aoi_total) if aoi_total > 0 else 0.0
            anc_arrays["ELEV"] = elev_arr
            anc_valid["ELEV"] = v_elev
            anc_qc["ELEV"] = {
                "status": "AVAILABLE" if cov >= MIN_AVAILABLE_COVERAGE else ("PARTIAL" if cov > 0 else "UNAVAILABLE"),
                "coverage": round(cov, 4),
                "qc": _compute_qc_stats(elev_arr, aoi_mask),
            }
        except Exception as exc:
            anc_qc["ELEV"] = {"status": "INVALID", "reason": str(exc)}
    else:
        anc_qc["ELEV"] = {"status": elev_src.status, "reason": elev_src.reason}

    # Murray Tidal Probability
    if tidal_src.status == "AVAILABLE" and tidal_src.local_path and tidal_src.local_path.exists():
        try:
            tid_arr = _reproject_geotiff_band(tidal_src.local_path, 1, grid_10m, Resampling.bilinear)
            v_tid = aoi_mask & np.isfinite(tid_arr) & (tid_arr >= 0.0) & (tid_arr <= 100.0)
            cov = float(v_tid.sum() / aoi_total) if aoi_total > 0 else 0.0
            anc_arrays["TIDAL"] = tid_arr
            anc_valid["TIDAL"] = v_tid
            anc_qc["TIDAL"] = {
                "status": "AVAILABLE" if cov >= MIN_AVAILABLE_COVERAGE else ("PARTIAL" if cov > 0 else "UNAVAILABLE"),
                "coverage": round(cov, 4),
                "qc": _compute_qc_stats(tid_arr, aoi_mask),
            }
        except Exception as exc:
            anc_qc["TIDAL"] = {"status": "INVALID", "reason": str(exc)}
    else:
        anc_qc["TIDAL"] = {"status": tidal_src.status, "reason": tidal_src.reason}

    # Clear-Water B2..B8
    cw_names = ("B2_CLEAR", "B3_CLEAR", "B4_CLEAR", "B8_CLEAR")
    if cw_src.status == "AVAILABLE" and cw_src.local_path and cw_src.local_path.exists():
        try:
            for b_idx, cname in enumerate(cw_names, start=1):
                cw_arr = _reproject_geotiff_band(cw_src.local_path, b_idx, grid_10m, Resampling.bilinear)
                cw_arr = np.where(np.isfinite(cw_arr), np.clip(cw_arr, 0.0, 1.0), np.nan).astype(np.float32)
                v_cw = aoi_mask & np.isfinite(cw_arr)
                cov = float(v_cw.sum() / aoi_total) if aoi_total > 0 else 0.0
                anc_arrays[cname] = cw_arr
                anc_valid[cname] = v_cw
                anc_qc[cname] = {
                    "status": "AVAILABLE" if cov >= MIN_AVAILABLE_COVERAGE else ("PARTIAL" if cov > 0 else "UNAVAILABLE"),
                    "coverage": round(cov, 4),
                    "qc": _compute_qc_stats(cw_arr, aoi_mask),
                }
        except Exception as exc:
            for cname in cw_names:
                anc_qc[cname] = {"status": "INVALID", "reason": str(exc)}
    else:
        for cname in cw_names:
            anc_qc[cname] = {"status": cw_src.status, "reason": cw_src.reason}

    # Sentinel-1 VV, VH (stored in dB in GeoTIFF; anc stack multiplies dB * 100 per bluecarbon.features)
    if s1_src.status == "AVAILABLE" and s1_src.local_path and s1_src.local_path.exists():
        try:
            for b_idx, sname in ((1, "S1_VV"), (2, "S1_VH")):
                s1_db = _reproject_geotiff_band(s1_src.local_path, b_idx, grid_10m, Resampling.bilinear)
                v_s1 = aoi_mask & np.isfinite(s1_db) & (s1_db >= -50.0) & (s1_db <= 15.0)
                cov = float(v_s1.sum() / aoi_total) if aoi_total > 0 else 0.0
                anc_arrays[sname] = s1_db
                anc_valid[sname] = v_s1
                anc_qc[sname] = {
                    "status": "AVAILABLE" if cov >= MIN_AVAILABLE_COVERAGE else ("PARTIAL" if cov > 0 else "UNAVAILABLE"),
                    "coverage": round(cov, 4),
                    "qc": _compute_qc_stats(s1_db, aoi_mask),
                }
        except Exception as exc:
            for sname in ("S1_VV", "S1_VH"):
                anc_qc[sname] = {"status": "INVALID", "reason": str(exc)}
    else:
        for sname in ("S1_VV", "S1_VH"):
            anc_qc[sname] = {"status": s1_src.status, "reason": s1_src.reason}

    # 5. Build complete 25-feature Readiness Matrix in exact FEATURE_NAMES_ANC_RADAR order
    readiness_matrix: list[dict[str, Any]] = []
    centroid = shape(boundary_geojson).centroid

    def _add_entry(
        feat_name: str,
        pos: int,
        status_str: str,
        source_name: str,
        asset_id: str,
        ref_date: str | None,
        orig_crs: str | None,
        orig_res: int,
        transform_desc: str,
        cov: float,
        sha: str | None,
        compat: str,
    ) -> None:
        readiness_matrix.append(
            {
                "position": pos,
                "feature": feat_name,
                "status": status_str,
                "source": source_name,
                "asset_identifier": asset_id,
                "reference_date": ref_date,
                "original_crs": orig_crs,
                "original_resolution_m": orig_res,
                "target_grid_crs": grid_10m.crs_str,
                "target_grid_resolution_m": grid_10m.resolution_m,
                "transformation": transform_desc,
                "valid_coverage": round(cov, 4),
                "nodata_fraction": round(max(0.0, 1.0 - cov), 4),
                "checksum_sha256": sha,
                "compatibility": compat,
            }
        )

    s2_date_str = acquisition.sanitized.acquired_at.isoformat() if acquisition.sanitized.acquired_at else None
    s2_item_id = acquisition.sanitized.item_id
    s2_crs_str = grid_10m.crs_str

    for idx, feat in enumerate(FEATURE_NAMES_ANC_RADAR):
        orig_res = NATIVE_RESOLUTION_BY_FEATURE[feat]
        if feat in S2_BANDS:
            info = s2_meta_per_band.get(feat, {})
            bf = info.get("bf")
            cov = float(info.get("coverage", 0.0))
            st = str(info.get("status", "UNAVAILABLE"))
            resamp = "10m native warp" if orig_res == 10 else "bilinear upsample 20m -> 10m"
            compat = (
                "COMPATIBLE"
                if st == "AVAILABLE"
                else info.get("reason", f"Coverage {cov:.2%} below {MIN_AVAILABLE_COVERAGE:.0%}")
            )
            _add_entry(
                feat,
                idx,
                st,
                f"{acquisition.sanitized.provider} ({acquisition.sanitized.collection})",
                f"{s2_item_id}:{bf.asset_key if bf else S2_BAND_TO_ROLE[feat]}",
                s2_date_str,
                s2_crs_str,
                orig_res,
                f"DN -> refl (scale={bf.scale}, offset={bf.offset}) -> {resamp}" if bf else "missing",
                cov,
                bf.sha256 if bf else None,
                compat,
            )
        elif feat in ("NDVI", "NDWI", "MNDWI", "NDMI"):
            dep_map = {
                "NDVI": ("B8", "B4"),
                "NDWI": ("B3", "B8"),
                "MNDWI": ("B3", "B11"),
                "NDMI": ("B8", "B11"),
            }
            a, b = dep_map[feat]
            sa = s2_meta_per_band.get(a, {}).get("status", "UNAVAILABLE")
            sb = s2_meta_per_band.get(b, {}).get("status", "UNAVAILABLE")
            st = "AVAILABLE" if (sa == "AVAILABLE" and sb == "AVAILABLE") else ("INVALID" if "INVALID" in (sa, sb) else "UNAVAILABLE")
            cov = min(
                float(s2_meta_per_band.get(a, {}).get("coverage", 0.0)),
                float(s2_meta_per_band.get(b, {}).get("coverage", 0.0)),
            )
            _add_entry(
                feat,
                idx,
                st,
                "Derived from Sentinel-2 L2A bands via bluecarbon.features",
                s2_item_id,
                s2_date_str,
                s2_crs_str,
                orig_res,
                f"({a} - {b}) / ({a} + {b})",
                cov,
                None,
                "COMPATIBLE" if st == "AVAILABLE" else f"Requires valid {a} and {b}",
            )
        elif feat == "ELEV":
            q = anc_qc["ELEV"]
            _add_entry(
                feat,
                idx,
                q["status"],
                elev_src.source_name,
                elev_src.asset_identifier,
                elev_src.reference_date,
                elev_src.original_crs,
                orig_res,
                elev_src.transformation,
                float(q.get("coverage", 0.0)),
                elev_src.sha256,
                "COMPATIBLE" if q["status"] == "AVAILABLE" else q.get("reason", "Incomplete NASADEM coverage"),
            )
        elif feat == "TIDAL":
            q = anc_qc["TIDAL"]
            _add_entry(
                feat,
                idx,
                q["status"],
                tidal_src.source_name,
                tidal_src.asset_identifier,
                tidal_src.reference_date,
                tidal_src.original_crs,
                orig_res,
                tidal_src.transformation,
                float(q.get("coverage", 0.0)),
                tidal_src.sha256,
                "COMPATIBLE_HISTORICAL_PRIOR (30m->10m bilinear)" if q["status"] == "AVAILABLE" else q.get("reason", "Missing Murray tidal layer"),
            )
        elif feat in ("B2_CLEAR", "B3_CLEAR", "B4_CLEAR", "B8_CLEAR", "LN_B2_B3_CLEAR", "LN_B3_B4_CLEAR"):
            ref_k = "B2_CLEAR" if feat == "LN_B2_B3_CLEAR" else ("B3_CLEAR" if feat == "LN_B3_B4_CLEAR" else feat)
            q = anc_qc.get(ref_k, {"status": "UNAVAILABLE"})
            if feat == "LN_B2_B3_CLEAR":
                cov = min(
                    float(anc_qc.get("B2_CLEAR", {}).get("coverage", 0.0)),
                    float(anc_qc.get("B3_CLEAR", {}).get("coverage", 0.0)),
                )
                st = "AVAILABLE" if (anc_qc.get("B2_CLEAR", {}).get("status") == "AVAILABLE" and anc_qc.get("B3_CLEAR", {}).get("status") == "AVAILABLE") else q["status"]
            elif feat == "LN_B3_B4_CLEAR":
                cov = min(
                    float(anc_qc.get("B3_CLEAR", {}).get("coverage", 0.0)),
                    float(anc_qc.get("B4_CLEAR", {}).get("coverage", 0.0)),
                )
                st = "AVAILABLE" if (anc_qc.get("B3_CLEAR", {}).get("status") == "AVAILABLE" and anc_qc.get("B4_CLEAR", {}).get("status") == "AVAILABLE") else q["status"]
            else:
                cov = float(q.get("coverage", 0.0))
                st = q["status"]
            _add_entry(
                feat,
                idx,
                st,
                cw_src.source_name,
                cw_src.asset_identifier,
                cw_src.reference_date,
                cw_src.original_crs,
                orig_res,
                f"log-ratio ({feat})" if feat.startswith("LN_") else cw_src.transformation,
                cov,
                cw_src.sha256,
                "COMPATIBLE" if st == "AVAILABLE" else cw_src.reason or "Incomplete clear-water composite",
            )
        elif feat in ("S1_VV", "S1_VH", "S1_VH_VV"):
            if feat == "S1_VH_VV":
                sv = anc_qc.get("S1_VV", {}).get("status", "UNAVAILABLE")
                sh = anc_qc.get("S1_VH", {}).get("status", "UNAVAILABLE")
                st = "AVAILABLE" if (sv == "AVAILABLE" and sh == "AVAILABLE") else "UNAVAILABLE"
                cov = min(
                    float(anc_qc.get("S1_VV", {}).get("coverage", 0.0)),
                    float(anc_qc.get("S1_VH", {}).get("coverage", 0.0)),
                )
            else:
                q = anc_qc.get(feat, {"status": "UNAVAILABLE"})
                st = q["status"]
                cov = float(q.get("coverage", 0.0))
            _add_entry(
                feat,
                idx,
                st,
                s1_src.source_name,
                s1_src.asset_identifier,
                s1_src.reference_date,
                s1_src.original_crs,
                orig_res,
                s1_src.transformation,
                cov,
                s1_src.sha256,
                "COMPATIBLE_RTC_GAMMA0_CAVEAT" if st == "AVAILABLE" else s1_src.reason or "Missing Sentinel-1 RTC",
            )

    not_ready = [r for r in readiness_matrix if r["status"] != "AVAILABLE"]
    if not_ready:
        statuses = {r["status"] for r in not_ready}
        overall = "INVALID_INPUTS" if "INVALID" in statuses else "UNAVAILABLE_MISSING_INPUTS"
        missing_names = [r["feature"] for r in not_ready]
        return ModelInputBundle(
            ready_for_inference=False,
            status=overall,
            grid_10m=grid_10m,
            bands=None,
            anc=None,
            valid_inference_mask=None,
            readiness_matrix=readiness_matrix,
            feature_qc={"ready_count": len(readiness_matrix) - len(not_ready), "total_features": len(readiness_matrix)},
            sources_metadata={
                "clear_water": cw_src.metadata,
                "elevation": elev_src.metadata,
                "tidal": tidal_src.metadata,
                "sentinel1": s1_src.metadata,
            },
            input_artifacts=input_artifacts,
            warnings=warnings,
            reason=f"U-Net inference halted: {len(not_ready)}/25 required features not AVAILABLE ({', '.join(missing_names)}).",
        )

    # 6. Build exact valid_inference_mask intersection across all 25 input grids (never impute missing pixels as 0!)
    valid_inf = scl_ok_10m.copy() if scl_ok_count > 0 else aoi_mask.copy()
    for band_name in S2_BANDS:
        valid_inf &= s2_valid_per_band[band_name]
    for k in ("ELEV", "TIDAL", "B2_CLEAR", "B3_CLEAR", "B4_CLEAR", "B8_CLEAR", "S1_VV", "S1_VH"):
        valid_inf &= anc_valid[k]

    if int(valid_inf.sum()) == 0:
        return ModelInputBundle(
            ready_for_inference=False,
            status="UNAVAILABLE_MISSING_INPUTS",
            grid_10m=grid_10m,
            bands=None,
            anc=None,
            valid_inference_mask=None,
            readiness_matrix=readiness_matrix,
            feature_qc={"ready_count": 0, "total_features": 25},
            sources_metadata={},
            input_artifacts=input_artifacts,
            warnings=warnings,
            reason="Intersection of valid S2, DEM, Murray tidal, clear-water, and S1 pixels inside AOI is empty.",
        )

    bands_stack = np.stack(
        [np.where(valid_inf, s2_arrays[b], np.nan).astype(np.float32) for b in S2_BANDS],
        axis=0,
    )
    anc_stack = np.zeros((10, grid_10m.height, grid_10m.width), dtype=np.float32)
    anc_stack[0] = np.where(valid_inf, anc_arrays["ELEV"], 0.0)
    anc_stack[1] = np.where(valid_inf, anc_arrays["TIDAL"], 0.0)
    anc_stack[2] = abs(float(centroid.y)) * 100.0
    anc_stack[3] = np.where(valid_inf, np.clip(anc_arrays["B2_CLEAR"], 0.0, 1.0) * 10000.0, 0.0)
    anc_stack[4] = np.where(valid_inf, np.clip(anc_arrays["B3_CLEAR"], 0.0, 1.0) * 10000.0, 0.0)
    anc_stack[5] = np.where(valid_inf, np.clip(anc_arrays["B4_CLEAR"], 0.0, 1.0) * 10000.0, 0.0)
    anc_stack[6] = np.where(valid_inf, np.clip(anc_arrays["B8_CLEAR"], 0.0, 1.0) * 10000.0, 0.0)
    anc_stack[7] = 0.0  # depth unused (USE_DEPTH_FEATURE=False)
    anc_stack[8] = np.where(valid_inf, anc_arrays["S1_VV"] * 100.0, 0.0)
    anc_stack[9] = np.where(valid_inf, anc_arrays["S1_VH"] * 100.0, 0.0)

    # 7. Compute transformed 25-feature tensor strictly to compute QC and validate contract (no NaNs/Infs!)
    transformed = compute_features(
        bands=bands_stack,
        band_names=S2_BANDS,
        anc=anc_stack,
        names=FEATURE_NAMES_ANC_RADAR,
    )
    if transformed.shape != (25, grid_10m.height, grid_10m.width) or transformed.dtype != np.float32:
        raise ValueError(f"Unexpected feature tensor shape/dtype: {transformed.shape}, {transformed.dtype}")
    if not np.isfinite(transformed[:, valid_inf]).all():
        raise ValueError("Non-finite values detected in assembled 25-feature tensor inside valid_inference_mask.")

    raw_qc: dict[str, Any] = {}
    for bname in S2_BANDS:
        raw_qc[bname] = s2_meta_per_band[bname]["qc"]
    for aname in ("ELEV", "TIDAL", "B2_CLEAR", "B3_CLEAR", "B4_CLEAR", "B8_CLEAR", "S1_VV", "S1_VH"):
        raw_qc[aname] = anc_qc[aname]["qc"]

    # Include derived log-ratios and normalized feature stats from compute_features()
    anc_feats_dict = ancillary_features(anc_stack)
    model_space_qc: dict[str, Any] = {}
    for idx, fname in enumerate(FEATURE_NAMES_ANC_RADAR):
        model_space_qc[fname] = _compute_qc_stats(transformed[idx], valid_inf)

    warnings.append(
        "Exploratory U-Net inputs combine 10m S2, 20m S2 red-edge/SWIR, 30m NASADEM elevation, "
        "30m Murray et al. (2022) historical 2017-2019 tidal wetland probability, 2025 multi-date clear-water "
        "composite, and Sentinel-1 IW RTC gamma0 dB (training used GEE Sentinel-1 GRD sigma0 dB)."
    )
    s1_delta = s1_src.metadata.get("nearest_delta_days")
    if s1_delta is not None:
        warnings.append(
            f"Sentinel-1 RTC nearest pass ({s1_src.metadata.get('nearest_scene_id')}) acquired {s1_delta:+d} days "
            f"relative to {target_date.isoformat()} Sentinel-2 observation."
        )

    return ModelInputBundle(
        ready_for_inference=True,
        status="READY",
        grid_10m=grid_10m,
        bands=bands_stack,
        anc=anc_stack,
        valid_inference_mask=valid_inf,
        readiness_matrix=readiness_matrix,
        feature_qc={
            "tensor_shape": list(transformed.shape),
            "tensor_dtype": str(transformed.dtype),
            "grid_crs": grid_10m.crs_str,
            "grid_resolution_m": grid_10m.resolution_m,
            "aoi_total_pixels_10m": aoi_total,
            "valid_inference_pixels_10m": int(valid_inf.sum()),
            "valid_inference_area_ha": round(int(valid_inf.sum()) * (grid_10m.resolution_m**2) / 10_000.0, 4),
            "raw_source_qc": raw_qc,
            "model_feature_qc": model_space_qc,
            "ln_ratios_unnormalized_qc": {
                "LN_B2_B3_CLEAR": _compute_qc_stats(anc_feats_dict["LN_B2_B3_CLEAR"], valid_inf),
                "LN_B3_B4_CLEAR": _compute_qc_stats(anc_feats_dict["LN_B3_B4_CLEAR"], valid_inf),
            },
        },
        sources_metadata={
            "s2_10band": {
                "item_id": s2_item_id,
                "acquired_at": s2_date_str,
                "bands": S2_BANDS,
            },
            "clear_water": {
                "source_name": cw_src.source_name,
                "asset_identifier": cw_src.asset_identifier,
                "reference_date": cw_src.reference_date,
                "sha256": cw_src.sha256,
                **cw_src.metadata,
            },
            "elevation": {
                "source_name": elev_src.source_name,
                "asset_identifier": elev_src.asset_identifier,
                "reference_date": elev_src.reference_date,
                "sha256": elev_src.sha256,
                **elev_src.metadata,
            },
            "tidal_probability": {
                "source_name": tidal_src.source_name,
                "asset_identifier": tidal_src.asset_identifier,
                "reference_date": tidal_src.reference_date,
                "license": tidal_src.license,
                "sha256": tidal_src.sha256,
                **tidal_src.metadata,
            },
            "sentinel1_rtc": {
                "source_name": s1_src.source_name,
                "asset_identifier": s1_src.asset_identifier,
                "reference_date": s1_src.reference_date,
                "sha256": s1_src.sha256,
                **s1_src.metadata,
            },
        },
        input_artifacts=input_artifacts,
        warnings=warnings,
        reason="All 25 U-Net features validated and aligned onto 10m UTM grid.",
    )
