"""Environmental spectral indicators: NDVI and NDMI calculation, stats, and map rendering."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from rasterio.crs import CRS

from app.services.ecowatch.preprocessing_service import (
    AnalysisGrid,
    PreprocessedEpoch,
    save_mercator_rgba_png,
)

# Reject normalized-difference denominators below 0.005 (0.5% combined reflectance)
# or negative band reflectances to prevent unstable division or spurious +/-1 saturation.
MIN_INDEX_DENOMINATOR = 0.005


@dataclass(frozen=True)
class EpochIndicators:
    """Derived NDVI and NDMI rasters and summary statistics for one acquisition date."""

    tag: str
    ndvi: np.ndarray
    ndmi: np.ndarray
    ndvi_tif_path: Path
    ndmi_tif_path: Path
    ndvi_png_path: Path
    ndmi_png_path: Path
    summary: dict[str, Any]


def normalized_difference(band_a: np.ndarray, band_b: np.ndarray, valid_mask: np.ndarray) -> np.ndarray:
    """Compute (A - B) / (A + B) with non-negative reflectance and denominator stability guard."""
    a = band_a.astype(np.float32)
    b = band_b.astype(np.float32)
    num = a - b
    den = a + b
    safe = (
        valid_mask
        & np.isfinite(num)
        & np.isfinite(den)
        & (a >= 0.0)
        & (b >= 0.0)
        & (den >= MIN_INDEX_DENOMINATOR)
    )
    out = np.full(band_a.shape, np.nan, dtype=np.float32)
    np.divide(num, den, out=out, where=safe)
    return np.where(safe, np.clip(out, -1.0, 1.0), np.nan).astype(np.float32)


def _write_float_geotiff(arr: np.ndarray, grid: AnalysisGrid, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=grid.height,
        width=grid.width,
        count=1,
        dtype="float32",
        crs=CRS.from_epsg(grid.crs_epsg),
        transform=grid.transform,
        nodata=float("nan"),
        compress="deflate",
    ) as dst:
        dst.write(arr.astype(np.float32), 1)


def _interpolate_ramp(t: np.ndarray, stops: list[tuple[float, tuple[int, int, int]]]) -> np.ndarray:
    """Piecewise linear RGB color ramp for normalized t in [0, 1]."""
    rgb = np.zeros((*t.shape, 3), dtype=np.uint8)
    for idx in range(len(stops) - 1):
        t0, c0 = stops[idx]
        t1, c1 = stops[idx + 1]
        seg = (t >= t0) & (t <= t1 if idx == len(stops) - 2 else t < t1)
        if not seg.any():
            continue
        frac = np.clip((t[seg] - t0) / max(t1 - t0, 1e-6), 0.0, 1.0)
        for ch in range(3):
            rgb[seg, ch] = np.round(c0[ch] + (c1[ch] - c0[ch]) * frac).astype(np.uint8)
    return rgb


def render_index_png(
    arr: np.ndarray, valid_mask: np.ndarray, mode: str, path: Path, grid: AnalysisGrid | None = None
) -> None:
    """Render NDVI or NDMI float raster to an RGBA PNG with transparent nodata."""
    path.parent.mkdir(parents=True, exist_ok=True)
    rgba = np.zeros((*arr.shape, 4), dtype=np.uint8)
    ok = valid_mask & np.isfinite(arr)
    if ok.any():
        if mode == "ndvi":
            # [-0.2 .. 0.9] -> blue-slate water -> tan bare -> light green -> deep mangrove green
            t = np.clip((np.nan_to_num(arr, nan=0.0) + 0.2) / 1.1, 0.0, 1.0)
            stops = [
                (0.00, (31, 95, 191)),
                (0.22, (176, 152, 108)),
                (0.45, (145, 190, 82)),
                (0.75, (28, 138, 74)),
                (1.00, (7, 79, 44)),
            ]
        else:
            # NDMI [-0.5 .. 0.6] -> amber dry -> neutral -> teal moist -> deep cyan water/canopy moisture
            t = np.clip((np.nan_to_num(arr, nan=0.0) + 0.5) / 1.1, 0.0, 1.0)
            stops = [
                (0.00, (194, 104, 42)),
                (0.35, (214, 189, 134)),
                (0.60, (86, 180, 165)),
                (0.82, (20, 140, 150)),
                (1.00, (15, 76, 129)),
            ]
        rgb = _interpolate_ramp(t, stops)
        rgba[ok, :3] = rgb[ok]
        rgba[ok, 3] = 230
    if grid is not None:
        save_mercator_rgba_png(rgba, grid, path)
    else:
        from PIL import Image

        Image.fromarray(rgba, mode="RGBA").save(path)


def summarize_index(
    arr: np.ndarray,
    valid_mask: np.ndarray,
    aoi_total_pixels: int,
    resolution_m: int,
    denom: np.ndarray | None = None,
    scl: np.ndarray | None = None,
) -> dict[str, Any]:
    """Compute AOI statistics, denominator diagnostics, and per-SCL-class breakdown."""
    ok = valid_mask & np.isfinite(arr)
    valid_count = int(ok.sum())
    masked_count = max(0, aoi_total_pixels - valid_count)
    pixel_area_ha = (resolution_m * resolution_m) / 10_000.0
    valid_area_ha = round(valid_count * pixel_area_ha, 4)
    aoi_valid_fraction = round(valid_count / aoi_total_pixels, 4) if aoi_total_pixels > 0 else 0.0

    denom_near_zero = 0
    denom_lt_0_02 = 0
    denom_min: float | None = None
    if denom is not None:
        d_eval = denom[valid_mask & np.isfinite(denom)]
        if d_eval.size > 0:
            denom_min = round(float(np.min(d_eval)), 5)
            denom_near_zero = int((d_eval < MIN_INDEX_DENOMINATOR).sum())
            denom_lt_0_02 = int((d_eval < 0.02).sum())

    if valid_count == 0:
        return {
            "valid_pixel_count": 0,
            "masked_pixel_count": masked_count,
            "invalid_output_count": masked_count,
            "aoi_total_pixels": aoi_total_pixels,
            "aoi_valid_fraction": aoi_valid_fraction,
            "valid_area_ha": 0.0,
            "zero_or_near_zero_denominator_count": denom_near_zero,
            "low_radiance_denominator_lt_0_02_count": denom_lt_0_02,
            "denominator_min": denom_min,
            "min": None,
            "max": None,
            "mean": None,
            "median": None,
            "p5": None,
            "p10": None,
            "p25": None,
            "p75": None,
            "p90": None,
            "p95": None,
            "std": None,
            "by_scl_class": {},
        }

    vals = arr[ok]
    by_scl_class: dict[str, dict[str, Any]] = {}
    if scl is not None:
        for code, key_name in ((4, "4_vegetation"), (5, "5_not_vegetated"), (6, "6_water")):
            cls_ok = ok & (scl == code)
            if cls_ok.any():
                cvals = arr[cls_ok]
                by_scl_class[key_name] = {
                    "pixel_count": int(cvals.size),
                    "area_ha": round(int(cvals.size) * pixel_area_ha, 4),
                    "mean": round(float(np.mean(cvals)), 4),
                    "median": round(float(np.median(cvals)), 4),
                    "p25": round(float(np.percentile(cvals, 25)), 4),
                    "p75": round(float(np.percentile(cvals, 75)), 4),
                }

    return {
        "valid_pixel_count": valid_count,
        "masked_pixel_count": masked_count,
        "invalid_output_count": masked_count,
        "aoi_total_pixels": aoi_total_pixels,
        "aoi_valid_fraction": aoi_valid_fraction,
        "valid_area_ha": valid_area_ha,
        "zero_or_near_zero_denominator_count": denom_near_zero,
        "low_radiance_denominator_lt_0_02_count": denom_lt_0_02,
        "denominator_min": denom_min,
        "min": round(float(np.min(vals)), 4),
        "max": round(float(np.max(vals)), 4),
        "mean": round(float(np.mean(vals)), 4),
        "median": round(float(np.median(vals)), 4),
        "p5": round(float(np.percentile(vals, 5)), 4),
        "p10": round(float(np.percentile(vals, 10)), 4),
        "p25": round(float(np.percentile(vals, 25)), 4),
        "p75": round(float(np.percentile(vals, 75)), 4),
        "p90": round(float(np.percentile(vals, 90)), 4),
        "p95": round(float(np.percentile(vals, 95)), 4),
        "std": round(float(np.std(vals)), 4),
        "analytical_distribution": {
            "lt_neg0_2": int((vals < -0.2).sum()),
            "neg0_2_to_0": int(((vals >= -0.2) & (vals < 0.0)).sum()),
            "0_to_0_3": int(((vals >= 0.0) & (vals < 0.3)).sum()),
            "0_3_to_0_6": int(((vals >= 0.3) & (vals < 0.6)).sum()),
            "gte_0_6": int((vals >= 0.6).sum()),
            "note": "Histogram bins are descriptive spectral intervals, not ecological habitat classes.",
        },
        "by_scl_class": by_scl_class,
    }


def compute_epoch_indicators(
    epoch: PreprocessedEpoch,
    grid: AnalysisGrid,
    derived_dir: Path,
) -> EpochIndicators:
    """Compute NDVI and NDMI GeoTIFFs, PNG overlays, and AOI statistics for an epoch."""
    ndvi = normalized_difference(epoch.nir, epoch.red, epoch.valid_mask)
    ndmi = normalized_difference(epoch.nir, epoch.swir16, epoch.valid_mask)
    ndvi_denom = epoch.nir.astype(np.float32) + epoch.red.astype(np.float32)
    ndmi_denom = epoch.nir.astype(np.float32) + epoch.swir16.astype(np.float32)

    ndvi_tif = derived_dir / f"{epoch.tag}_ndvi.tif"
    ndmi_tif = derived_dir / f"{epoch.tag}_ndmi.tif"
    ndvi_png = derived_dir / f"{epoch.tag}_ndvi.png"
    ndmi_png = derived_dir / f"{epoch.tag}_ndmi.png"

    _write_float_geotiff(ndvi, grid, ndvi_tif)
    _write_float_geotiff(ndmi, grid, ndmi_tif)
    render_index_png(ndvi, epoch.valid_mask, "ndvi", ndvi_png, grid)
    render_index_png(ndmi, epoch.valid_mask, "ndmi", ndmi_png, grid)

    return EpochIndicators(
        tag=epoch.tag,
        ndvi=ndvi,
        ndmi=ndmi,
        ndvi_tif_path=ndvi_tif,
        ndmi_tif_path=ndmi_tif,
        ndvi_png_path=ndvi_png,
        ndmi_png_path=ndmi_png,
        summary={
            "provenance_class": "DERIVED",
            "aoi_valid_fraction": epoch.aoi_valid_fraction,
            "aoi_total_pixels": epoch.aoi_total_pixels,
            "valid_pixel_count": epoch.valid_pixel_count,
            "masked_pixel_count": epoch.masked_pixel_count,
            "scl_class_counts": epoch.scl_class_counts,
            "scl_qc": epoch.scl_qc,
            "band_qc": epoch.band_qc,
            "ndvi": summarize_index(
                ndvi,
                epoch.valid_mask,
                epoch.aoi_total_pixels,
                grid.resolution_m,
                denom=ndvi_denom,
                scl=epoch.scl,
            ),
            "ndmi": summarize_index(
                ndmi,
                epoch.valid_mask,
                epoch.aoi_total_pixels,
                grid.resolution_m,
                denom=ndmi_denom,
                scl=epoch.scl,
            ),
        },
    )
