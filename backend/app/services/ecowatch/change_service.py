"""Multi-date temporal spectral change calculation (ΔI = I_t2 - I_t1)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from app.services.ecowatch.indices_service import EpochIndicators, _write_float_geotiff
from app.services.ecowatch.preprocessing_service import (
    AnalysisGrid,
    PreprocessedEpoch,
    save_mercator_rgba_png,
)

CHANGE_THRESHOLD = 0.05


@dataclass(frozen=True)
class TemporalChangeResult:
    """Aligned two-date spectral difference rasters and summary statistics."""

    d_ndvi_tif_path: Path
    d_ndmi_tif_path: Path
    d_ndvi_png_path: Path
    d_ndmi_png_path: Path
    summary: dict[str, Any]


def _render_change_png(
    delta: np.ndarray, valid_pair: np.ndarray, path: Path, grid: AnalysisGrid | None = None
) -> None:
    """Render diverging spectral difference map: rose-red negative, neutral slate, emerald-teal positive."""
    path.parent.mkdir(parents=True, exist_ok=True)
    rgba = np.zeros((*delta.shape, 4), dtype=np.uint8)
    ok = valid_pair & np.isfinite(delta)
    if ok.any():
        vals = np.nan_to_num(delta, nan=0.0)
        # Scale [-0.30 .. +0.30]
        neg = ok & (vals < -CHANGE_THRESHOLD)
        pos = ok & (vals > CHANGE_THRESHOLD)
        stable = ok & ~neg & ~pos

        rgba[stable] = (148, 163, 184, 95)

        if neg.any():
            strength = np.clip((-vals[neg] - CHANGE_THRESHOLD) / 0.25, 0.2, 1.0)
            rgba[neg, 0] = 225
            rgba[neg, 1] = np.round(120 - 80 * strength).astype(np.uint8)
            rgba[neg, 2] = np.round(110 - 50 * strength).astype(np.uint8)
            rgba[neg, 3] = np.round(150 + 95 * strength).astype(np.uint8)

        if pos.any():
            strength = np.clip((vals[pos] - CHANGE_THRESHOLD) / 0.25, 0.2, 1.0)
            rgba[pos, 0] = np.round(35 - 20 * strength).astype(np.uint8)
            rgba[pos, 1] = np.round(165 + 45 * strength).astype(np.uint8)
            rgba[pos, 2] = np.round(145 - 25 * strength).astype(np.uint8)
            rgba[pos, 3] = np.round(150 + 95 * strength).astype(np.uint8)

    if grid is not None:
        save_mercator_rgba_png(rgba, grid, path)
    else:
        from PIL import Image

        Image.fromarray(rgba, mode="RGBA").save(path)


def _summarize_delta(
    delta: np.ndarray,
    valid_pair: np.ndarray,
    aoi_total_pixels: int,
    resolution_m: int,
) -> dict[str, Any]:
    ok = valid_pair & np.isfinite(delta)
    n_valid = int(ok.sum())
    px_ha = (resolution_m * resolution_m) / 10_000.0
    if n_valid == 0:
        return {
            "compared_valid_pixels": 0,
            "compared_area_ha": 0.0,
            "compared_aoi_fraction": 0.0,
            "mean_delta": None,
            "median_delta": None,
            "p10_delta": None,
            "p90_delta": None,
            "positive_change_area_ha": 0.0,
            "negative_change_area_ha": 0.0,
            "stable_area_ha": 0.0,
        }

    vals = delta[ok]
    pos_px = int((vals > CHANGE_THRESHOLD).sum())
    neg_px = int((vals < -CHANGE_THRESHOLD).sum())
    stable_px = n_valid - pos_px - neg_px
    return {
        "compared_valid_pixels": n_valid,
        "compared_area_ha": round(n_valid * px_ha, 4),
        "compared_aoi_fraction": round(n_valid / aoi_total_pixels, 4) if aoi_total_pixels > 0 else 0.0,
        "mean_delta": round(float(np.mean(vals)), 4),
        "median_delta": round(float(np.median(vals)), 4),
        "p10_delta": round(float(np.percentile(vals, 10)), 4),
        "p90_delta": round(float(np.percentile(vals, 90)), 4),
        "positive_change_area_ha": round(pos_px * px_ha, 4),
        "negative_change_area_ha": round(neg_px * px_ha, 4),
        "stable_area_ha": round(stable_px * px_ha, 4),
    }


def compute_temporal_change(
    epoch_t1: PreprocessedEpoch,
    epoch_t2: PreprocessedEpoch,
    ind_t1: EpochIndicators,
    ind_t2: EpochIndicators,
    grid: AnalysisGrid,
    derived_dir: Path,
) -> TemporalChangeResult:
    """Compute ΔNDVI and ΔNDMI over the intersection of valid pixels across both dates."""
    valid_pair = epoch_t1.valid_mask & epoch_t2.valid_mask

    d_ndvi = np.where(
        valid_pair & np.isfinite(ind_t1.ndvi) & np.isfinite(ind_t2.ndvi),
        ind_t2.ndvi - ind_t1.ndvi,
        np.nan,
    ).astype(np.float32)
    d_ndmi = np.where(
        valid_pair & np.isfinite(ind_t1.ndmi) & np.isfinite(ind_t2.ndmi),
        ind_t2.ndmi - ind_t1.ndmi,
        np.nan,
    ).astype(np.float32)

    d_ndvi_tif = derived_dir / "change_ndvi.tif"
    d_ndmi_tif = derived_dir / "change_ndmi.tif"
    d_ndvi_png = derived_dir / "change_ndvi.png"
    d_ndmi_png = derived_dir / "change_ndmi.png"

    _write_float_geotiff(d_ndvi, grid, d_ndvi_tif)
    _write_float_geotiff(d_ndmi, grid, d_ndmi_tif)
    _render_change_png(d_ndvi, valid_pair, d_ndvi_png, grid)
    _render_change_png(d_ndmi, valid_pair, d_ndmi_png, grid)

    px_ha = (grid.resolution_m * grid.resolution_m) / 10_000.0
    compared_count = int(valid_pair.sum())
    compared_frac = round(compared_count / grid.aoi_mask.sum(), 4) if grid.aoi_mask.any() else 0.0

    return TemporalChangeResult(
        d_ndvi_tif_path=d_ndvi_tif,
        d_ndmi_tif_path=d_ndmi_tif,
        d_ndvi_png_path=d_ndvi_png,
        d_ndmi_png_path=d_ndmi_png,
        summary={
            "provenance_class": "DERIVED",
            "classification_note": "Spectral condition change, not verified mangrove extent change.",
            "change_threshold_convention": CHANGE_THRESHOLD,
            "threshold_convention_note": (
                f"Pixels with |ΔI| > {CHANGE_THRESHOLD} are grouped as positive/negative spectral "
                "condition change as an analytical convention, not an ecological restoration standard."
            ),
            "compared_valid_pixels": compared_count,
            "compared_area_ha": round(compared_count * px_ha, 4),
            "compared_aoi_fraction": compared_frac,
            "ndvi_change": _summarize_delta(d_ndvi, valid_pair, int(grid.aoi_mask.sum()), grid.resolution_m),
            "ndmi_change": _summarize_delta(d_ndmi, valid_pair, int(grid.aoi_mask.sum()), grid.resolution_m),
        },
    )
