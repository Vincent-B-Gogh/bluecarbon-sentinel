"""Reproducible Sentinel-2 L2A spatial alignment, reflectance scaling, and SCL cloud masking."""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from PIL import Image
from pyproj import Transformer
from rasterio.crs import CRS
from rasterio.features import geometry_mask
from rasterio.transform import Affine, array_bounds, from_origin
from rasterio.warp import Resampling, calculate_default_transform, reproject, transform_bounds
from shapely.geometry import shape
from shapely.ops import transform as shapely_transform

from app.services.ecowatch.acquisition_service import AcquiredBandFile

# Sentinel-2 Level-2A Scene Classification Layer (SCL):
# 0: NO_DATA, 1: SATURATED_OR_DEFECTIVE, 2: DARK_AREA_PIXELS (cast shadows),
# 3: CLOUD_SHADOWS, 4: VEGETATION, 5: NOT_VEGETATED, 6: WATER, 7: UNCLASSIFIED,
# 8: CLOUD_MEDIUM_PROBABILITY, 9: CLOUD_HIGH_PROBABILITY, 10: THIN_CIRRUS, 11: SNOW_ICE
# Only surface classes {4, 5, 6} are accepted for coastal/mangrove observation.
SCL_VALID_CLASSES = (4, 5, 6)
SCL_MASK_DESCRIPTION = "Sentinel-2 L2A SCL (valid={4,5,6}; excluded={0,1,2,3,7,8,9,10,11})"


@dataclass(frozen=True)
class AnalysisGrid:
    """Common aligned analysis grid shared by all epochs in a run."""

    crs_epsg: int
    crs_str: str
    resolution_m: int
    width: int
    height: int
    transform: Affine
    aoi_mask: np.ndarray  # True inside AOI polygon


@dataclass(frozen=True)
class PreprocessedEpoch:
    """Aligned reflectance arrays, valid observation masks, and coverage stats for one date."""

    tag: str
    red: np.ndarray
    nir: np.ndarray
    swir16: np.ndarray
    scl: np.ndarray
    valid_mask: np.ndarray
    aoi_total_pixels: int
    valid_pixel_count: int
    masked_pixel_count: int
    aoi_valid_fraction: float
    scl_class_counts: dict[str, int]
    scl_qc: dict[str, Any]
    band_qc: dict[str, Any]
    truecolor_png_path: Path | None
    valid_mask_png_path: Path


def utm_epsg_for_lonlat(lon: float, lat: float) -> int:
    """Compute local WGS84 UTM EPSG code from geographic longitude/latitude."""
    zone = int((lon + 180.0) / 6.0) + 1
    return (32600 if lat >= 0.0 else 32700) + zone


def build_common_analysis_grid(
    boundary_geojson: dict[str, Any],
    resolution_m: int = 20,
) -> AnalysisGrid:
    """Build a deterministic UTM grid snapped to `resolution_m` covering the AOI polygon."""
    aoi_wgs84 = shape(boundary_geojson)
    centroid = aoi_wgs84.centroid
    epsg = utm_epsg_for_lonlat(centroid.x, centroid.y)
    crs_str = f"EPSG:{epsg}"

    transformer = Transformer.from_crs("EPSG:4326", crs_str, always_xy=True)
    aoi_utm = shapely_transform(transformer.transform, aoi_wgs84)
    minx, miny, maxx, maxy = aoi_utm.bounds

    # Snap to common grid multiples of resolution_m
    snap_minx = math.floor(minx / resolution_m) * resolution_m
    snap_miny = math.floor(miny / resolution_m) * resolution_m
    snap_maxx = math.ceil(maxx / resolution_m) * resolution_m
    snap_maxy = math.ceil(maxy / resolution_m) * resolution_m

    width = max(1, int(round((snap_maxx - snap_minx) / resolution_m)))
    height = max(1, int(round((snap_maxy - snap_miny) / resolution_m)))
    transform = from_origin(snap_minx, snap_maxy, resolution_m, resolution_m)

    # geometry_mask returns True where pixels are OUTSIDE geometries when invert=False
    aoi_mask = geometry_mask(
        [aoi_utm],
        out_shape=(height, width),
        transform=transform,
        invert=True,
        all_touched=False,
    )
    if not aoi_mask.any():
        aoi_mask = geometry_mask(
            [aoi_utm],
            out_shape=(height, width),
            transform=transform,
            invert=True,
            all_touched=True,
        )

    return AnalysisGrid(
        crs_epsg=epsg,
        crs_str=crs_str,
        resolution_m=resolution_m,
        width=width,
        height=height,
        transform=transform,
        aoi_mask=aoi_mask,
    )


def _reproject_band(
    band_file: AcquiredBandFile,
    grid: AnalysisGrid,
    resampling: Resampling,
    dst_dtype: np.dtype,
    dst_nodata: float | int,
) -> np.ndarray:
    dst = np.full((grid.height, grid.width), dst_nodata, dtype=dst_dtype)
    with rasterio.open(band_file.local_path) as src:
        reproject(
            source=rasterio.band(src, 1),
            destination=dst,
            src_transform=src.transform,
            src_crs=src.crs,
            dst_transform=grid.transform,
            dst_crs=CRS.from_epsg(grid.crs_epsg),
            resampling=resampling,
            src_nodata=src.nodata if src.nodata is not None else band_file.nodata,
            dst_nodata=dst_nodata,
        )
    return dst


def _scale_reflectance(raw: np.ndarray, band_file: AcquiredBandFile) -> tuple[np.ndarray, np.ndarray]:
    nodata_val = band_file.nodata if band_file.nodata is not None else 0
    raw_valid = np.isfinite(raw) & (raw != nodata_val)
    scale = band_file.scale if band_file.scale is not None else 0.0001
    offset = band_file.offset if band_file.offset is not None else 0.0

    if offset < 0.0 and raw_valid.any():
        raw_vals = raw[raw_valid].astype(np.float32)
        test_scaled = raw_vals * np.float32(scale) + np.float32(offset)
        # Guard against STAC items mis-flagged boa_offset_applied=False whose COG DNs are already zero-based:
        # genuine PB>=04.00 un-offset DNs sit >= ~1000, whereas zero-based visible bands sit ~200..900.
        if float(np.percentile(raw_vals, 10)) < 950.0 and float((test_scaled < -0.01).mean()) > 0.25:
            offset = 0.0

    refl = np.full(raw.shape, np.nan, dtype=np.float32)
    scaled = raw.astype(np.float32) * np.float32(scale) + np.float32(offset)
    # Retain subtle negative atmospheric-correction residuals (down to -0.5) so QC can measure them cleanly
    refl[raw_valid] = np.clip(scaled[raw_valid], -0.5, 1.5)
    return refl, raw_valid


def _summarize_scl_qc(
    scl: np.ndarray,
    aoi_mask: np.ndarray,
    valid_mask: np.ndarray,
) -> tuple[dict[str, int], dict[str, Any]]:
    aoi_total = int(aoi_mask.sum())
    scl_vals, scl_cnts = np.unique(scl[aoi_mask], return_counts=True)
    counts_by_code = {int(k): int(v) for k, v in zip(scl_vals, scl_cnts, strict=True)}
    counts_str = {str(k): v for k, v in sorted(counts_by_code.items())}

    def _frac(codes: tuple[int, ...]) -> float:
        if aoi_total <= 0:
            return 0.0
        return round(sum(counts_by_code.get(c, 0) for c in codes) / aoi_total, 4)

    accepted_scl = sum(counts_by_code.get(c, 0) for c in SCL_VALID_CLASSES)
    scl_qc = {
        "accepted_classes": list(SCL_VALID_CLASSES),
        "coverage_label": "SCL-valid observation coverage (not guaranteed cloud-free)",
        "accepted_scl_fraction": round(accepted_scl / aoi_total, 4) if aoi_total > 0 else 0.0,
        "effective_valid_fraction": round(int(valid_mask.sum()) / aoi_total, 4) if aoi_total > 0 else 0.0,
        "vegetation_fraction": _frac((4,)),
        "non_vegetated_fraction": _frac((5,)),
        "water_fraction": _frac((6,)),
        "cloud_and_cirrus_fraction": _frac((8, 9, 10)),
        "cloud_shadow_fraction": _frac((2, 3)),
        "cast_shadow_fraction": _frac((2,)),
        "invalid_unclassified_fraction": _frac((1, 7, 11)),
        "nodata_fraction": _frac((0,)),
    }
    return counts_str, scl_qc


def _summarize_band_qc(
    raw_arr: np.ndarray,
    refl_unmasked: np.ndarray,
    band_file: AcquiredBandFile,
    aoi_mask: np.ndarray,
    scl_ok_mask: np.ndarray,
) -> dict[str, Any]:
    nodata_val = band_file.nodata if band_file.nodata is not None else 0
    raw_aoi = raw_arr[aoi_mask]
    nodata_cnt = int((~np.isfinite(raw_aoi) | (raw_aoi == nodata_val)).sum())

    eval_mask = aoi_mask & scl_ok_mask & np.isfinite(raw_arr) & (raw_arr != nodata_val) & np.isfinite(refl_unmasked)
    raw_vals = raw_arr[eval_mask]
    refl_vals = refl_unmasked[eval_mask]

    def _dist(arr: np.ndarray, digits: int) -> dict[str, float | int] | None:
        if arr.size == 0:
            return None
        return {
            "count": int(arr.size),
            "min": round(float(np.min(arr)), digits),
            "p5": round(float(np.percentile(arr, 5)), digits),
            "p25": round(float(np.percentile(arr, 25)), digits),
            "median": round(float(np.median(arr)), digits),
            "mean": round(float(np.mean(arr)), digits),
            "p75": round(float(np.percentile(arr, 75)), digits),
            "p95": round(float(np.percentile(arr, 95)), digits),
            "max": round(float(np.max(arr)), digits),
        }

    return {
        "scale": band_file.scale,
        "offset": band_file.offset,
        "nodata_value": nodata_val,
        "aoi_nodata_pixels": nodata_cnt,
        "zero_reflectance_pixels": int((refl_vals == 0.0).sum()),
        "negative_reflectance_pixels": int((refl_vals < 0.0).sum()),
        "raw_dn": _dist(raw_vals, 2),
        "reflectance": _dist(refl_vals, 5),
    }


def save_mercator_rgba_png(rgba: np.ndarray, grid: AnalysisGrid, path: Path) -> list[list[float]]:
    """Warp an RGBA overlay from the analysis UTM grid to EPSG:3857 for MapLibre alignment."""
    path.parent.mkdir(parents=True, exist_ok=True)
    src_crs = CRS.from_epsg(grid.crs_epsg)
    dst_crs = "EPSG:3857"
    src_bounds = array_bounds(grid.height, grid.width, grid.transform)
    dst_tr, dst_w, dst_h = calculate_default_transform(
        src_crs, dst_crs, grid.width, grid.height, *src_bounds
    )
    dst_w = max(1, min(1600, int(dst_w)))
    dst_h = max(1, min(1600, int(dst_h)))
    dst_rgba = np.zeros((dst_h, dst_w, 4), dtype=np.uint8)
    for band_idx in range(4):
        reproject(
            source=rgba[..., band_idx],
            destination=dst_rgba[..., band_idx],
            src_transform=grid.transform,
            src_crs=src_crs,
            dst_transform=dst_tr,
            dst_crs=dst_crs,
            resampling=Resampling.nearest,
            src_nodata=0,
            dst_nodata=0,
        )
    Image.fromarray(dst_rgba, mode="RGBA").save(path)
    west, south, east, north = transform_bounds(
        dst_crs, "EPSG:4326", *array_bounds(dst_h, dst_w, dst_tr)
    )
    return [
        [round(float(west), 6), round(float(north), 6)],
        [round(float(east), 6), round(float(north), 6)],
        [round(float(east), 6), round(float(south), 6)],
        [round(float(west), 6), round(float(south), 6)],
    ]


def _save_rgba_png(rgba: np.ndarray, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(rgba, mode="RGBA").save(path)


def _render_truecolor_png(
    red: np.ndarray,
    green: np.ndarray,
    blue: np.ndarray,
    aoi_mask: np.ndarray,
    grid: AnalysisGrid,
    out_path: Path,
) -> None:
    valid = aoi_mask & np.isfinite(red) & np.isfinite(green) & np.isfinite(blue)
    rgba = np.zeros((*red.shape, 4), dtype=np.uint8)
    if valid.any():
        stack = np.stack([red, green, blue], axis=0)
        lo = float(np.nanpercentile(stack[:, valid], 2))
        hi = float(np.nanpercentile(stack[:, valid], 98))
        span = max(hi - lo, 1e-4)
        for ch_idx, arr in enumerate((red, green, blue)):
            norm = np.clip((np.nan_to_num(arr, nan=lo) - lo) / span, 0.0, 1.0) ** 0.85
            rgba[..., ch_idx] = (norm * 255.0).astype(np.uint8)
        rgba[..., 3] = np.where(valid, 255, 0)
    save_mercator_rgba_png(rgba, grid, out_path)


def _render_valid_mask_png(
    valid_mask: np.ndarray, aoi_mask: np.ndarray, grid: AnalysisGrid, out_path: Path
) -> None:
    rgba = np.zeros((*aoi_mask.shape, 4), dtype=np.uint8)
    rgba[aoi_mask & valid_mask] = (20, 163, 160, 190)
    rgba[aoi_mask & ~valid_mask] = (225, 29, 72, 200)
    save_mercator_rgba_png(rgba, grid, out_path)


def preprocess_epoch(
    tag: str,
    bands: dict[str, AcquiredBandFile],
    grid: AnalysisGrid,
    derived_dir: Path,
) -> PreprocessedEpoch:
    """Align bands to the common analysis grid, apply reflectance scaling and SCL masking."""
    derived_dir.mkdir(parents=True, exist_ok=True)

    # Resample 10m continuous bands down to common 20m grid with average; 20m SWIR with bilinear; SCL strictly nearest
    red_resamp = Resampling.average if bands["red"].source_resolution_m < grid.resolution_m else Resampling.bilinear
    nir_resamp = Resampling.average if bands["nir"].source_resolution_m < grid.resolution_m else Resampling.bilinear

    red_raw = _reproject_band(bands["red"], grid, red_resamp, np.dtype(np.float32), np.nan)
    nir_raw = _reproject_band(bands["nir"], grid, nir_resamp, np.dtype(np.float32), np.nan)
    swir_raw = _reproject_band(bands["swir16"], grid, Resampling.bilinear, np.dtype(np.float32), np.nan)
    scl = _reproject_band(bands["scl"], grid, Resampling.nearest, np.dtype(np.uint8), 0)

    red_unmasked, red_ok = _scale_reflectance(red_raw, bands["red"])
    nir_unmasked, nir_ok = _scale_reflectance(nir_raw, bands["nir"])
    swir16_unmasked, swir_ok = _scale_reflectance(swir_raw, bands["swir16"])

    scl_ok = np.isin(scl, SCL_VALID_CLASSES)
    valid_mask = grid.aoi_mask & red_ok & nir_ok & swir_ok & scl_ok

    scl_counts, scl_qc = _summarize_scl_qc(scl, grid.aoi_mask, valid_mask)
    band_qc = {
        "B04_red": _summarize_band_qc(red_raw, red_unmasked, bands["red"], grid.aoi_mask, scl_ok),
        "B08_nir": _summarize_band_qc(nir_raw, nir_unmasked, bands["nir"], grid.aoi_mask, scl_ok),
        "B11_swir16": _summarize_band_qc(swir_raw, swir16_unmasked, bands["swir16"], grid.aoi_mask, scl_ok),
    }

    # Mask invalid/outside-AOI reflectance pixels cleanly to NaN
    red = np.where(valid_mask, red_unmasked, np.nan).astype(np.float32)
    nir = np.where(valid_mask, nir_unmasked, np.nan).astype(np.float32)
    swir16 = np.where(valid_mask, swir16_unmasked, np.nan).astype(np.float32)

    aoi_total = int(grid.aoi_mask.sum())
    valid_count = int(valid_mask.sum())
    masked_count = max(0, aoi_total - valid_count)
    valid_frac = round(valid_count / aoi_total, 4) if aoi_total > 0 else 0.0

    truecolor_path: Path | None = None
    if "green" in bands and "blue" in bands:
        grn_resamp = Resampling.average if bands["green"].source_resolution_m < grid.resolution_m else Resampling.bilinear
        blu_resamp = Resampling.average if bands["blue"].source_resolution_m < grid.resolution_m else Resampling.bilinear
        grn_raw = _reproject_band(bands["green"], grid, grn_resamp, np.dtype(np.float32), np.nan)
        blu_raw = _reproject_band(bands["blue"], grid, blu_resamp, np.dtype(np.float32), np.nan)
        grn, grn_ok = _scale_reflectance(grn_raw, bands["green"])
        blu, blu_ok = _scale_reflectance(blu_raw, bands["blue"])
        tc_valid = grid.aoi_mask & red_ok & grn_ok & blu_ok & scl_ok
        truecolor_path = derived_dir / f"{tag}_truecolor.png"
        _render_truecolor_png(
            np.where(tc_valid, red, np.nan),
            np.where(tc_valid, grn, np.nan),
            np.where(tc_valid, blu, np.nan),
            grid.aoi_mask,
            grid,
            truecolor_path,
        )

    valid_mask_png_path = derived_dir / f"{tag}_valid_mask.png"
    _render_valid_mask_png(valid_mask, grid.aoi_mask, grid, valid_mask_png_path)

    valid_tif_path = derived_dir / f"{tag}_valid_mask.tif"
    with rasterio.open(
        valid_tif_path,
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
        mask_arr = np.where(grid.aoi_mask, np.where(valid_mask, 1, 0), 255).astype(np.uint8)
        dst.write(mask_arr, 1)

    return PreprocessedEpoch(
        tag=tag,
        red=red,
        nir=nir,
        swir16=swir16,
        scl=scl,
        valid_mask=valid_mask,
        aoi_total_pixels=aoi_total,
        valid_pixel_count=valid_count,
        masked_pixel_count=masked_count,
        aoi_valid_fraction=valid_frac,
        scl_class_counts=scl_counts,
        scl_qc=scl_qc,
        band_qc=band_qc,
        truecolor_png_path=truecolor_path,
        valid_mask_png_path=valid_mask_png_path,
    )
