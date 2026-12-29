"""Global Mangrove Watch (GMW) v4.1.12 reference data ingestion, alignment, and transition analysis."""

from __future__ import annotations

import gzip
import hashlib
import json
import shutil
import sqlite3
import tempfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol

import numpy as np
import rasterio
from pyproj import Geod
from rasterio.crs import CRS
from rasterio.features import rasterize
from rasterio.mask import mask as rio_mask
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject
from shapely import wkb
from shapely.geometry import box, mapping, shape
from shapely.ops import unary_union

from app.core.security import utc_now
from app.services.ecowatch.acquisition_service import sha256_file
from app.services.ecowatch.preprocessing_service import (
    AnalysisGrid,
    build_common_analysis_grid,
    save_mercator_rgba_png,
)

GMW_DATASET_NAME = "Global Mangrove Watch"
GMW_RELEASE = "v4.1.12"
GMW_PUBLISHER = "Global Mangrove Watch / Aberystwyth University"
GMW_DOI = "10.5281/zenodo.21346457"
GMW_SOURCE_URL = "https://zenodo.org/records/21346457"
GMW_LICENSE = "CC-BY-4.0"
GMW_SOURCE_RESOLUTION_M = 30
GMW_SOURCE_CRS = "EPSG:4326"
GMW_AVAILABLE_YEARS = range(1985, 2026)

# Native GMW v4.1.12 ~30m WGS84 pixel spacing verified from official COG/vector grid
GMW_DEG_STEP = 0.00026946914578280785

# Transition classification codes on common 30 m grid (inside AOI)
TRANSITION_NON_MANGROVE_BOTH = 0
TRANSITION_PERSISTENT_MANGROVE = 1
TRANSITION_2023_ONLY = 2
TRANSITION_2025_ONLY = 3
TRANSITION_NODATA = 255

GMW_DEFAULT_WARNINGS = [
    "GMW mapped extent is an independent external reference product (~30 m), not locally verified ground truth.",
    "Reported global GMW v4.1.12 accuracy (F1=0.9276, omission 6.357%, commission 8.093% across 120 sites) varies locally and is not Ansure Creek site accuracy.",
    "Product-mapped extent gain/loss reflects differences between GMW annual maps (~30 m minimum mapping unit), not confirmed restoration or degradation.",
]


@dataclass(frozen=True)
class GmwAnnualSource:
    """Retrieved AOI-clipped GMW source layer for a single reference year."""

    year: int
    status: str  # AVAILABLE | UNAVAILABLE_OUTSIDE_GMW_EXTENT | UNAVAILABLE_YEAR_OUT_OF_RANGE | UNAVAILABLE_MISSING_DATA
    clipped_raster_path: Path | None
    clipped_vector_path: Path | None
    source_file_identifier: str
    source_checksum_sha256: str | None
    geodesic_vector_area_ha: float | None
    retrieved_at: datetime
    processing_operations: list[str]
    warnings: list[str]


class GmwReferenceProvider(Protocol):
    """Protocol decoupling GMW retrieval so tests can inject synthetic reference data offline."""

    def retrieve_annual_layer(
        self,
        year: int,
        boundary_geojson: dict[str, Any],
        target_dir: Path,
    ) -> GmwAnnualSource: ...


def _geodesic_union_area_ha(geom: Any) -> float:
    if geom is None or geom.is_empty:
        return 0.0
    geod = Geod(ellps="WGS84")
    area_m2, _ = geod.geometry_area_perimeter(geom)
    return round(abs(float(area_m2)) / 10_000.0, 4)


def _rasterize_geometries_to_gmw_grid(
    geoms: list[Any],
    aoi_geom: Any,
    out_raster_path: Path,
) -> Path:
    """Rasterize clipped WGS84 GMW polygons onto GMW's native ~30 m snapped degree grid."""
    minx, miny, maxx, maxy = aoi_geom.bounds
    step = GMW_DEG_STEP
    import math

    ix0 = math.floor(minx / step)
    ix1 = math.ceil(maxx / step)
    iy0 = math.floor(miny / step)
    iy1 = math.ceil(maxy / step)

    snap_minx = ix0 * step
    snap_maxy = iy1 * step
    width = max(1, ix1 - ix0)
    height = max(1, iy1 - iy0)
    transform = from_origin(snap_minx, snap_maxy, step, step)

    # Mark pixels outside AOI polygon as nodata=255, inside AOI defaulting to 0 (non-mangrove)
    inside_aoi = rasterize(
        [(aoi_geom, 1)],
        out_shape=(height, width),
        transform=transform,
        fill=0,
        dtype="uint8",
        all_touched=True,
    )
    arr = np.where(inside_aoi == 1, np.uint8(0), np.uint8(255))
    if geoms:
        mng = rasterize(
            [(g, 1) for g in geoms if not g.is_empty],
            out_shape=(height, width),
            transform=transform,
            fill=0,
            dtype="uint8",
            all_touched=False,
        )
        arr = np.where((inside_aoi == 1) & (mng == 1), np.uint8(1), arr)

    out_raster_path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(
        out_raster_path,
        "w",
        driver="GTiff",
        height=height,
        width=width,
        count=1,
        dtype="uint8",
        crs=CRS.from_epsg(4326),
        transform=transform,
        nodata=255,
        compress="deflate",
    ) as dst:
        dst.write(arr, 1)
    return out_raster_path


def _parse_gpkg_geom(blob: bytes) -> Any:
    if blob[:2] != b"GP":
        raise ValueError("Invalid GeoPackage geometry blob.")
    flags = blob[3]
    env_ind = (flags >> 1) & 0x07
    env_bytes = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}[env_ind]
    return wkb.loads(blob[8 + env_bytes :])


def _download_with_range_retries(url: str, dest: Path, workers: int = 8) -> str:
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "BlueCarbonSentinel/1.1"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        total = int(resp.headers["Content-Length"])

    chunk_size = 8 * 1024 * 1024
    spans = [(s, min(s + chunk_size - 1, total - 1)) for s in range(0, total, chunk_size)]
    dest.parent.mkdir(parents=True, exist_ok=True)
    with open(dest, "wb") as handle:
        handle.truncate(total)

    def _fetch(span: tuple[int, int]) -> None:
        start, end = span
        expected_len = end - start + 1
        for attempt in range(4):
            try:
                r = urllib.request.Request(
                    url,
                    headers={"Range": f"bytes={start}-{end}", "User-Agent": "BlueCarbonSentinel/1.1"},
                )
                with urllib.request.urlopen(r, timeout=90) as resp:
                    data = resp.read()
                if len(data) != expected_len:
                    raise OSError(f"Incomplete range chunk {len(data)} != {expected_len}")
                with open(dest, "r+b") as fh:
                    fh.seek(start)
                    fh.write(data)
                return
            except Exception:
                if attempt == 3:
                    raise

    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(_fetch, spans))

    md5 = hashlib.md5()
    with open(dest, "rb") as fh:
        while block := fh.read(1024 * 1024):
            md5.update(block)
    return md5.hexdigest()


class ZenodoGmwProvider:
    """Retrieves AOI-intersecting GMW v4.1.12 annual layers from cached local tiles or Zenodo."""

    def __init__(self, reference_root: Path, record_url: str = "https://zenodo.org/api/records/21346457"):
        self.reference_root = reference_root
        self.record_url = record_url.rstrip("/")

    def _load_or_fetch_tiles_index(self) -> dict[str, Any]:
        self.reference_root.mkdir(parents=True, exist_ok=True)
        local_idx = self.reference_root / "gmw_v4112_tiles.geojson"
        if local_idx.exists():
            return json.loads(local_idx.read_text(encoding="utf-8"))

        url = f"{self.record_url}/files/gmw_v4112_tiles.geojson/content"
        req = urllib.request.Request(url, headers={"User-Agent": "BlueCarbonSentinel/1.1"})
        with urllib.request.urlopen(req, timeout=45) as resp:
            raw = resp.read()
        local_idx.write_bytes(raw)
        return json.loads(raw.decode("utf-8"))

    def _ensure_tile_geojson(self, year: int, tile_name: str, tile_geom: Any) -> Path:
        tile_path = self.reference_root / f"gmw_v4112_{year}_{tile_name}.geojson"
        if tile_path.exists():
            return tile_path

        # Query Zenodo record to get exact file URL and expected MD5 checksum
        req = urllib.request.Request(self.record_url, headers={"Accept": "application/json", "User-Agent": "BlueCarbonSentinel/1.1"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            rec = json.loads(resp.read().decode("utf-8"))

        target_key = f"gmw_v4112_{year}_mng_ext_cntry_info_vec.gpkg.gz"
        file_meta = next((f for f in rec.get("files", []) if f.get("key") == target_key), None)
        if file_meta is None:
            raise FileNotFoundError(f"GMW archive '{target_key}' not present in Zenodo record {self.record_url}.")

        expected_md5 = str(file_meta.get("checksum", "")).removeprefix("md5:")
        file_url = file_meta["links"]["self"]
        minx, miny, maxx, maxy = tile_geom.bounds
        clip_box = box(minx, miny, maxx, maxy)

        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            gz_path = td_path / target_key
            actual_md5 = _download_with_range_retries(file_url, gz_path)
            if expected_md5 and actual_md5 != expected_md5:
                raise ValueError(f"MD5 mismatch downloading {target_key}: {actual_md5} != {expected_md5}")

            gpkg_path = td_path / f"gmw_{year}.gpkg"
            with gzip.open(gz_path, "rb") as gz, open(gpkg_path, "wb") as out:
                shutil.copyfileobj(gz, out, length=4 * 1024 * 1024)

            con = sqlite3.connect(str(gpkg_path))
            try:
                cur = con.cursor()
                table_name = cur.execute("SELECT table_name FROM gpkg_contents").fetchone()[0]
                gcol_row = cur.execute(
                    "SELECT column_name FROM gpkg_geometry_columns WHERE table_name = ?",
                    (table_name,),
                ).fetchone()
                gcol = gcol_row[0] if gcol_row else "geom"
                cols = [r[1] for r in cur.execute(f"PRAGMA table_info({table_name})").fetchall() if r[1] != gcol]
                rtree_tbl = f"rtree_{table_name}_{gcol}"
                has_rtree = cur.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name=?", (rtree_tbl,)
                ).fetchone()
                if has_rtree:
                    sql = (
                        f"SELECT t.{gcol}, {', '.join('t.' + c for c in cols)} "
                        f"FROM {table_name} t JOIN {rtree_tbl} r ON t.fid = r.id "
                        f"WHERE r.maxx >= ? AND r.minx <= ? AND r.maxy >= ? AND r.miny <= ?"
                    )
                    rows = cur.execute(sql, (minx, maxx, miny, maxy)).fetchall()
                else:
                    rows = cur.execute(f"SELECT {gcol}, {', '.join(cols)} FROM {table_name}").fetchall()

                features = []
                for row in rows:
                    geom = _parse_gpkg_geom(row[0])
                    if not geom.intersects(clip_box):
                        continue
                    clipped = geom.intersection(clip_box)
                    if clipped.is_empty:
                        continue
                    props = {c: row[i + 1] for i, c in enumerate(cols)}
                    props["reference_year"] = year
                    features.append({"type": "Feature", "properties": props, "geometry": mapping(clipped)})
            finally:
                con.close()

        fc = {
            "type": "FeatureCollection",
            "metadata": {
                "dataset": GMW_DATASET_NAME,
                "version": GMW_RELEASE,
                "doi": GMW_DOI,
                "year": year,
                "tile": tile_name,
                "crs": GMW_SOURCE_CRS,
                "source_md5": expected_md5,
            },
            "features": features,
        }
        tile_path.parent.mkdir(parents=True, exist_ok=True)
        tile_path.write_text(json.dumps(fc), encoding="utf-8")
        return tile_path

    def retrieve_annual_layer(
        self,
        year: int,
        boundary_geojson: dict[str, Any],
        target_dir: Path,
    ) -> GmwAnnualSource:
        """Retrieve or load GMW v4.1.12 annual extent clipped to `boundary_geojson`."""
        now = utc_now()
        if year not in GMW_AVAILABLE_YEARS:
            return GmwAnnualSource(
                year=year,
                status="UNAVAILABLE_YEAR_OUT_OF_RANGE",
                clipped_raster_path=None,
                clipped_vector_path=None,
                source_file_identifier=f"gmw_v4112_{year} (outside 1985-2025)",
                source_checksum_sha256=None,
                geodesic_vector_area_ha=None,
                retrieved_at=now,
                processing_operations=[],
                warnings=[f"Requested year {year} is outside GMW v4.1.12 coverage (1985-2025)."],
            )

        aoi_geom = shape(boundary_geojson)
        tiles_fc = self._load_or_fetch_tiles_index()
        intersecting: list[tuple[str, Any]] = []
        for feat in tiles_fc.get("features", []):
            tg = shape(feat["geometry"])
            if tg.intersects(aoi_geom):
                tname = str(feat["properties"]["tilename"])
                intersecting.append((tname, tg))

        if not intersecting:
            return GmwAnnualSource(
                year=year,
                status="UNAVAILABLE_OUTSIDE_GMW_EXTENT",
                clipped_raster_path=None,
                clipped_vector_path=None,
                source_file_identifier=f"gmw_v4112_{year} (no intersecting GMW tile)",
                source_checksum_sha256=None,
                geodesic_vector_area_ha=0.0,
                retrieved_at=now,
                processing_operations=["Checked GMW v4.1.12 1x1 degree tile index intersection"],
                warnings=["Project AOI falls outside all GMW v4.1.12 global mangrove tiles."],
            )

        target_dir.mkdir(parents=True, exist_ok=True)
        clipped_geoms: list[Any] = []
        clipped_features: list[dict[str, Any]] = []
        tile_names: list[str] = []

        for tname, tgeom in intersecting:
            tile_names.append(tname)
            tile_geojson_path = self._ensure_tile_geojson(year, tname, tgeom)
            tile_fc = json.loads(tile_geojson_path.read_text(encoding="utf-8"))
            for feat in tile_fc.get("features", []):
                fg = shape(feat["geometry"])
                if not fg.intersects(aoi_geom):
                    continue
                inter = fg.intersection(aoi_geom)
                if inter.is_empty:
                    continue
                clipped_geoms.append(inter)
                clipped_features.append(
                    {"type": "Feature", "properties": feat.get("properties", {}), "geometry": mapping(inter)}
                )

        aoi_vec_path = target_dir / f"gmw_v4112_{year}_aoi.geojson"
        aoi_vec_path.write_text(
            json.dumps({"type": "FeatureCollection", "features": clipped_features}),
            encoding="utf-8",
        )
        geodesic_ha = _geodesic_union_area_ha(unary_union(clipped_geoms)) if clipped_geoms else 0.0

        raster_path = target_dir / f"gmw_v4112_{year}_wgs84_30m.tif"
        _rasterize_geometries_to_gmw_grid(clipped_geoms, aoi_geom, raster_path)

        return GmwAnnualSource(
            year=year,
            status="AVAILABLE",
            clipped_raster_path=raster_path,
            clipped_vector_path=aoi_vec_path,
            source_file_identifier=f"gmw_v4112_{year}_mng_ext_cntry_info_vec.gpkg.gz (tiles={','.join(tile_names)})",
            source_checksum_sha256=sha256_file(raster_path),
            geodesic_vector_area_ha=geodesic_ha,
            retrieved_at=now,
            processing_operations=[
                f"Intersected GMW v4.1.12 tile index ({','.join(tile_names)})",
                f"Spatially clipped {year} mangrove polygons to project AOI in EPSG:4326",
                f"Calculated WGS84 geodesic mangrove area ({geodesic_ha:.4f} ha)",
                "Rasterized clipped GMW polygons to native ~30 m WGS84 grid (0=non-mangrove, 1=mangrove, 255=outside AOI)",
            ],
            warnings=list(GMW_DEFAULT_WARNINGS),
        )


@dataclass(frozen=True)
class AlignedGmwComparison:
    """30 m comparison-grid GMW annual masks, transitions, visual overlays, and metadata."""

    grid_30m: AnalysisGrid
    source_t1: GmwAnnualSource
    source_t2: GmwAnnualSource
    mask_2023_grid: np.ndarray  # uint8: 1=mangrove, 0=non-mangrove, 255=nodata/outside
    mask_2025_grid: np.ndarray
    transition_grid: np.ndarray  # uint8: 0=neither, 1=both, 2=2023_only, 3=2025_only, 255=nodata
    layer_paths: dict[str, Path]  # keys -> png/tif paths
    summary: dict[str, Any]
    reference_records: list[dict[str, Any]]


def clip_source_gmw_raster_to_aoi(
    source_raster_path: Path,
    boundary_geojson: dict[str, Any],
    out_path: Path,
) -> Path:
    """Clip an existing ~30 m categorical GMW GeoTIFF to `boundary_geojson` preserving nodata=255."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(source_raster_path) as src:
        clipped, tr = rio_mask(src, [boundary_geojson], crop=True, nodata=255)
        profile = src.profile.copy()
        profile.update(
            driver="GTiff",
            height=clipped.shape[1],
            width=clipped.shape[2],
            count=1,
            transform=tr,
            dtype="uint8",
            nodata=255,
            compress="deflate",
        )
        with rasterio.open(out_path, "w", **profile) as dst:
            dst.write(clipped[0].astype(np.uint8), 1)
    return out_path


def _reproject_categorical_to_grid(raster_path: Path, grid: AnalysisGrid) -> np.ndarray:
    """Strictly categorical nearest-neighbor reprojection of GMW extent raster onto comparison grid."""
    dst = np.full((grid.height, grid.width), 255, dtype=np.uint8)
    with rasterio.open(raster_path) as src:
        reproject(
            source=rasterio.band(src, 1),
            destination=dst,
            src_transform=src.transform,
            src_crs=src.crs,
            dst_transform=grid.transform,
            dst_crs=CRS.from_epsg(grid.crs_epsg),
            resampling=Resampling.nearest,
            src_nodata=src.nodata if src.nodata is not None else 255,
            dst_nodata=255,
        )
    return np.where(grid.aoi_mask, dst, np.uint8(255))


def _write_uint8_geotiff(arr: np.ndarray, grid: AnalysisGrid, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=grid.height,
        width=grid.width,
        count=1,
        dtype="uint8",
        crs=CRS.from_epsg(grid.crs_epsg),
        transform=grid.transform,
        nodata=255,
        compress="deflate",
    ) as dst:
        dst.write(arr.astype(np.uint8), 1)
    return path


def _render_categorical_png(
    mask_bool: np.ndarray,
    rgba_color: tuple[int, int, int, int],
    grid: AnalysisGrid,
    out_path: Path,
) -> Path:
    rgba = np.zeros((grid.height, grid.width, 4), dtype=np.uint8)
    rgba[mask_bool] = rgba_color
    save_mercator_rgba_png(rgba, grid, out_path)
    return out_path


def align_and_compare_gmw_years(
    *,
    boundary_geojson: dict[str, Any],
    provider: GmwReferenceProvider,
    ref_raw_dir: Path,
    ref_derived_dir: Path,
    year_t1: int = 2023,
    year_t2: int = 2025,
    comparison_resolution_m: int = GMW_SOURCE_RESOLUTION_M,
) -> AlignedGmwComparison | None:
    """Retrieve two GMW reference years, align on 30 m UTM grid with nearest-neighbor, and compute extent transitions."""
    src_t1 = provider.retrieve_annual_layer(year_t1, boundary_geojson, ref_raw_dir)
    src_t2 = provider.retrieve_annual_layer(year_t2, boundary_geojson, ref_raw_dir)

    grid_30m = build_common_analysis_grid(boundary_geojson, resolution_m=comparison_resolution_m)

    if src_t1.status != "AVAILABLE" or src_t2.status != "AVAILABLE" or not src_t1.clipped_raster_path or not src_t2.clipped_raster_path:
        return None

    m1 = _reproject_categorical_to_grid(src_t1.clipped_raster_path, grid_30m)
    m2 = _reproject_categorical_to_grid(src_t2.clipped_raster_path, grid_30m)

    # Valid pixel in both annual GMW layers (values 0 or 1 inside AOI)
    valid_both = grid_30m.aoi_mask & np.isin(m1, (0, 1)) & np.isin(m2, (0, 1))

    transition = np.full((grid_30m.height, grid_30m.width), TRANSITION_NODATA, dtype=np.uint8)
    transition[valid_both & (m1 == 0) & (m2 == 0)] = TRANSITION_NON_MANGROVE_BOTH
    transition[valid_both & (m1 == 1) & (m2 == 1)] = TRANSITION_PERSISTENT_MANGROVE
    transition[valid_both & (m1 == 1) & (m2 == 0)] = TRANSITION_2023_ONLY
    transition[valid_both & (m1 == 0) & (m2 == 1)] = TRANSITION_2025_ONLY

    px_ha = (grid_30m.resolution_m * grid_30m.resolution_m) / 10_000.0
    valid_px = int(valid_both.sum())
    px_t1 = int((valid_both & (m1 == 1)).sum())
    px_t2 = int((valid_both & (m2 == 1)).sum())
    px_pers = int((transition == TRANSITION_PERSISTENT_MANGROVE).sum())
    px_loss = int((transition == TRANSITION_2023_ONLY).sum())
    px_gain = int((transition == TRANSITION_2025_ONLY).sum())
    px_non = int((transition == TRANSITION_NON_MANGROVE_BOTH).sum())

    ref_derived_dir.mkdir(parents=True, exist_ok=True)
    tif_2023 = _write_uint8_geotiff(m1, grid_30m, ref_derived_dir / f"gmw_{year_t1}_30m.tif")
    tif_2025 = _write_uint8_geotiff(m2, grid_30m, ref_derived_dir / f"gmw_{year_t2}_30m.tif")
    tif_trans = _write_uint8_geotiff(transition, grid_30m, ref_derived_dir / "gmw_transition_30m.tif")

    png_2023 = _render_categorical_png(
        valid_both & (m1 == 1), (16, 185, 129, 210), grid_30m, ref_derived_dir / "gmw_2023.png"
    )
    png_2025 = _render_categorical_png(
        valid_both & (m2 == 1), (20, 184, 166, 210), grid_30m, ref_derived_dir / "gmw_2025.png"
    )
    png_pers = _render_categorical_png(
        transition == TRANSITION_PERSISTENT_MANGROVE,
        (5, 150, 105, 225),
        grid_30m,
        ref_derived_dir / "gmw_persistent.png",
    )
    png_gain = _render_categorical_png(
        transition == TRANSITION_2025_ONLY,
        (56, 189, 248, 235),
        grid_30m,
        ref_derived_dir / "gmw_gain.png",
    )
    png_loss = _render_categorical_png(
        transition == TRANSITION_2023_ONLY,
        (244, 63, 94, 235),
        grid_30m,
        ref_derived_dir / "gmw_loss.png",
    )

    layer_paths: dict[str, Path] = {
        "gmw_2023_tif": tif_2023,
        "gmw_2025_tif": tif_2025,
        "gmw_transition_tif": tif_trans,
        "gmw_2023_png": png_2023,
        "gmw_2025_png": png_2025,
        "gmw_persistent_png": png_pers,
        "gmw_gain_png": png_gain,
        "gmw_loss_png": png_loss,
    }

    summary = {
        "provenance_class": "REFERENCE_PRODUCT",
        "dataset_name": GMW_DATASET_NAME,
        "dataset_release": GMW_RELEASE,
        "doi": GMW_DOI,
        "license": GMW_LICENSE,
        "source_resolution_m": GMW_SOURCE_RESOLUTION_M,
        "comparison_grid_crs": grid_30m.crs_str,
        "comparison_grid_resolution_m": grid_30m.resolution_m,
        "year_t1": year_t1,
        "year_t2": year_t2,
        "resampling_method": "nearest (categorical GMW preserved; never upscaled as 20 m)",
        "interpretation_label": "GMW-reported mapped extent and mapped extent transitions (not locally verified ground truth or restoration proof).",
        "total_valid_comparison_pixels": valid_px,
        "total_valid_comparison_area_ha": round(valid_px * px_ha, 4),
        "mapped_extent_2023_ha": round(px_t1 * px_ha, 4),
        "mapped_extent_2025_ha": round(px_t2 * px_ha, 4),
        "intersection_persistent_ha": round(px_pers * px_ha, 4),
        "product_mapped_gain_ha": round(px_gain * px_ha, 4),
        "product_mapped_loss_ha": round(px_loss * px_ha, 4),
        "non_mangrove_both_years_ha": round(px_non * px_ha, 4),
        "nodata_unobserved_pixels": int((grid_30m.aoi_mask & ~valid_both).sum()),
        "geodesic_vector_summary": {
            "year_t1_ha": src_t1.geodesic_vector_area_ha,
            "year_t2_ha": src_t2.geodesic_vector_area_ha,
            "net_geodesic_delta_ha": (
                round(src_t2.geodesic_vector_area_ha - src_t1.geodesic_vector_area_ha, 4)
                if src_t1.geodesic_vector_area_ha is not None and src_t2.geodesic_vector_area_ha is not None
                else None
            ),
        },
        "class_pixel_counts": {
            "MANGROVE_IN_BOTH_YEARS": px_pers,
            "MANGROVE_2023_ONLY": px_loss,
            "MANGROVE_2025_ONLY": px_gain,
            "NON_MANGROVE_IN_BOTH_YEARS": px_non,
            "NODATA_OR_UNOBSERVED": int((grid_30m.aoi_mask & ~valid_both).sum()),
        },
        "minimum_mapping_unit_note": (
            "GMW v4.1.12 has an approximate 30 m pixel grid (~0.09 ha/px); narrow creek-fringe "
            "mangroves (<30 m wide) suffer mixed-pixel omission/commission and boundary rasterization sensitivity."
        ),
    }

    reference_records = [
        {
            "year": year_t1,
            "source_file_identifier": src_t1.source_file_identifier,
            "checksum_sha256": src_t1.source_checksum_sha256,
            "retrieved_at": src_t1.retrieved_at.isoformat(),
            "processing_operations": src_t1.processing_operations
            + [f"Reprojected to {grid_30m.crs_str} {grid_30m.resolution_m}m grid using nearest-neighbor"],
            "warnings": src_t1.warnings,
            "spatial_summary": {
                "geodesic_vector_area_ha": src_t1.geodesic_vector_area_ha,
                "grid_30m_mapped_area_ha": round(px_t1 * px_ha, 4),
            },
        },
        {
            "year": year_t2,
            "source_file_identifier": src_t2.source_file_identifier,
            "checksum_sha256": src_t2.source_checksum_sha256,
            "retrieved_at": src_t2.retrieved_at.isoformat(),
            "processing_operations": src_t2.processing_operations
            + [f"Reprojected to {grid_30m.crs_str} {grid_30m.resolution_m}m grid using nearest-neighbor"],
            "warnings": src_t2.warnings,
            "spatial_summary": {
                "geodesic_vector_area_ha": src_t2.geodesic_vector_area_ha,
                "grid_30m_mapped_area_ha": round(px_t2 * px_ha, 4),
            },
        },
    ]

    return AlignedGmwComparison(
        grid_30m=grid_30m,
        source_t1=src_t1,
        source_t2=src_t2,
        mask_2023_grid=m1,
        mask_2025_grid=m2,
        transition_grid=transition,
        layer_paths=layer_paths,
        summary=summary,
        reference_records=reference_records,
    )
