"""Mangrove-stratified spectral analysis on the 30 m reference comparison grid."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from rasterio.warp import Resampling

from app.services.ecowatch.acquisition_service import AcquiredBandFile
from app.services.ecowatch.indices_service import (
    _write_float_geotiff,
    normalized_difference,
    render_index_png,
)
from app.services.ecowatch.preprocessing_service import (
    SCL_VALID_CLASSES,
    _reproject_band,
    _scale_reflectance,
)
from app.services.ecowatch.reference_service import (
    TRANSITION_2023_ONLY,
    TRANSITION_2025_ONLY,
    TRANSITION_NON_MANGROVE_BOTH,
    TRANSITION_PERSISTENT_MANGROVE,
    AlignedGmwComparison,
)


@dataclass(frozen=True)
class StratifiedAnalysisOutput:
    """30 m comparison-grid Sentinel-2 indices stratified by GMW mangrove reference classes."""

    layer_paths: dict[str, Path]
    summary: dict[str, Any]


def _summarize_stratum(
    ndvi_t1: np.ndarray,
    ndmi_t1: np.ndarray,
    valid_t1: np.ndarray,
    ndvi_t2: np.ndarray,
    ndmi_t2: np.ndarray,
    valid_t2: np.ndarray,
    stratum_mask: np.ndarray,
    resolution_m: int,
    note: str,
) -> dict[str, Any]:
    px_ha = (resolution_m * resolution_m) / 10_000.0
    total_px = int(stratum_mask.sum())

    def _epoch_stats(ndvi: np.ndarray, ndmi: np.ndarray, valid: np.ndarray) -> dict[str, Any]:
        ok = stratum_mask & valid & np.isfinite(ndvi) & np.isfinite(ndmi)
        cnt = int(ok.sum())
        miss_frac = round((total_px - cnt) / total_px, 4) if total_px > 0 else 1.0
        if cnt == 0:
            return {
                "valid_pixel_count": 0,
                "valid_area_ha": 0.0,
                "missing_observation_fraction": miss_frac,
                "ndvi_mean": None,
                "ndvi_median": None,
                "ndvi_std": None,
                "ndmi_mean": None,
                "ndmi_median": None,
                "ndmi_std": None,
            }
        v_ndvi = ndvi[ok]
        v_ndmi = ndmi[ok]
        return {
            "valid_pixel_count": cnt,
            "valid_area_ha": round(cnt * px_ha, 4),
            "missing_observation_fraction": miss_frac,
            "ndvi_mean": round(float(np.mean(v_ndvi)), 4),
            "ndvi_median": round(float(np.median(v_ndvi)), 4),
            "ndvi_std": round(float(np.std(v_ndvi)), 4),
            "ndmi_mean": round(float(np.mean(v_ndmi)), 4),
            "ndmi_median": round(float(np.median(v_ndmi)), 4),
            "ndmi_std": round(float(np.std(v_ndmi)), 4),
        }

    ok_pair = (
        stratum_mask
        & valid_t1
        & valid_t2
        & np.isfinite(ndvi_t1)
        & np.isfinite(ndvi_t2)
        & np.isfinite(ndmi_t1)
        & np.isfinite(ndmi_t2)
    )
    pair_cnt = int(ok_pair.sum())
    if pair_cnt > 0:
        d_ndvi = ndvi_t2[ok_pair] - ndvi_t1[ok_pair]
        d_ndmi = ndmi_t2[ok_pair] - ndmi_t1[ok_pair]
        temporal = {
            "valid_pixel_count": pair_cnt,
            "valid_area_ha": round(pair_cnt * px_ha, 4),
            "missing_observation_fraction": round((total_px - pair_cnt) / total_px, 4) if total_px > 0 else 1.0,
            "ndvi_mean_delta": round(float(np.mean(d_ndvi)), 4),
            "ndvi_median_delta": round(float(np.median(d_ndvi)), 4),
            "ndvi_std_delta": round(float(np.std(d_ndvi)), 4),
            "ndmi_mean_delta": round(float(np.mean(d_ndmi)), 4),
            "ndmi_median_delta": round(float(np.median(d_ndmi)), 4),
            "ndmi_std_delta": round(float(np.std(d_ndmi)), 4),
        }
    else:
        temporal = {
            "valid_pixel_count": 0,
            "valid_area_ha": 0.0,
            "missing_observation_fraction": 1.0 if total_px > 0 else 0.0,
            "ndvi_mean_delta": None,
            "ndvi_median_delta": None,
            "ndvi_std_delta": None,
            "ndmi_mean_delta": None,
            "ndmi_median_delta": None,
            "ndmi_std_delta": None,
        }

    return {
        "stratum_total_pixels": total_px,
        "stratum_area_ha": round(total_px * px_ha, 4),
        "interpretation_note": note,
        "t1": _epoch_stats(ndvi_t1, ndmi_t1, valid_t1),
        "t2": _epoch_stats(ndvi_t2, ndmi_t2, valid_t2),
        "temporal_delta": temporal,
    }


def _aggregate_epoch_to_30m(
    bands: dict[str, AcquiredBandFile],
    grid_30m: Any,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Aggregate Sentinel-2 reflectance to the 30 m reference-comparison grid and preserve SCL {4,5,6}."""
    red_raw = _reproject_band(bands["red"], grid_30m, Resampling.average, np.dtype(np.float32), np.nan)
    nir_raw = _reproject_band(bands["nir"], grid_30m, Resampling.average, np.dtype(np.float32), np.nan)
    swir_raw = _reproject_band(bands["swir16"], grid_30m, Resampling.average, np.dtype(np.float32), np.nan)
    scl = _reproject_band(bands["scl"], grid_30m, Resampling.nearest, np.dtype(np.uint8), 0)

    red, red_ok = _scale_reflectance(red_raw, bands["red"])
    nir, nir_ok = _scale_reflectance(nir_raw, bands["nir"])
    swir, swir_ok = _scale_reflectance(swir_raw, bands["swir16"])

    scl_ok = np.isin(scl, SCL_VALID_CLASSES)
    valid = grid_30m.aoi_mask & red_ok & nir_ok & swir_ok & scl_ok

    ndvi = normalized_difference(nir, red, valid)
    ndmi = normalized_difference(nir, swir, valid)
    valid_idx = valid & np.isfinite(ndvi) & np.isfinite(ndmi)
    return ndvi, ndmi, scl, valid_idx


def compute_mangrove_stratified_analysis(
    *,
    t1_bands: dict[str, AcquiredBandFile],
    t2_bands: dict[str, AcquiredBandFile],
    gmw: AlignedGmwComparison,
    derived_dir: Path,
) -> StratifiedAnalysisOutput:
    """Compute mangrove-stratified NDVI/NDMI and non-mangrove comparison metrics on the 30 m grid."""
    grid = gmw.grid_30m

    ndvi_t1, ndmi_t1, scl_t1, valid_t1 = _aggregate_epoch_to_30m(t1_bands, grid)
    ndvi_t2, ndmi_t2, scl_t2, valid_t2 = _aggregate_epoch_to_30m(t2_bands, grid)

    # Confirm exact spatial grid alignment
    assert gmw.mask_2023_grid.shape == (grid.height, grid.width)
    assert gmw.mask_2025_grid.shape == (grid.height, grid.width)
    assert ndvi_t1.shape == (grid.height, grid.width)
    assert ndvi_t2.shape == (grid.height, grid.width)

    m23 = grid.aoi_mask & (gmw.mask_2023_grid == 1)
    m25 = grid.aoi_mask & (gmw.mask_2025_grid == 1)
    m_union = m23 | m25
    persistent = grid.aoi_mask & (gmw.transition_grid == TRANSITION_PERSISTENT_MANGROVE)
    gain = grid.aoi_mask & (gmw.transition_grid == TRANSITION_2025_ONLY)
    loss = grid.aoi_mask & (gmw.transition_grid == TRANSITION_2023_ONLY)

    # Mutually exclusive AOI partition at 30 m grid (sums to grid.aoi_mask area):
    # (1) persistent_mangrove, (2) gmw_mapped_gain, (3) gmw_mapped_loss,
    # (4) non_mangrove_terrestrial (both dates valid & SCL 4/5),
    # (5) open_water (both dates valid, outside GMW, water SCL 6 on either date),
    # (6) unmapped_or_invalid (remainder of AOI: GMW nodata or non-mangrove pixels invalid in SCL/radiometry).
    non_mng_both = grid.aoi_mask & (gmw.transition_grid == TRANSITION_NON_MANGROVE_BOTH)
    pair_valid = valid_t1 & valid_t2
    non_mng_terrestrial = non_mng_both & pair_valid & np.isin(scl_t1, (4, 5)) & np.isin(scl_t2, (4, 5))
    open_water = non_mng_both & pair_valid & ((scl_t1 == 6) | (scl_t2 == 6))
    partitioned = persistent | gain | loss | non_mng_terrestrial | open_water
    unmapped_or_invalid = grid.aoi_mask & ~partitioned

    px_ha = (grid.resolution_m * grid.resolution_m) / 10_000.0
    aoi_total_px = int(grid.aoi_mask.sum())
    partition_counts = {
        "persistent_mangrove": int(persistent.sum()),
        "gmw_mapped_gain": int(gain.sum()),
        "gmw_mapped_loss": int(loss.sum()),
        "non_mangrove_terrestrial": int(non_mng_terrestrial.sum()),
        "open_water": int(open_water.sum()),
        "unmapped_or_invalid": int(unmapped_or_invalid.sum()),
    }
    partition_sum_ha = round(sum(partition_counts.values()) * px_ha, 4)
    aoi_grid_area_ha = round(aoi_total_px * px_ha, 4)

    # Render Sentinel-2 NDVI and NDMI masked strictly to GMW mapped mangrove union for MapLibre overlays
    mangrove_valid_t1 = m23 & valid_t1
    mangrove_valid_t2 = m25 & valid_t2

    mng_ndvi_t1 = np.where(mangrove_valid_t1, ndvi_t1, np.nan).astype(np.float32)
    mng_ndvi_t2 = np.where(mangrove_valid_t2, ndvi_t2, np.nan).astype(np.float32)
    mng_ndmi_t1 = np.where(mangrove_valid_t1, ndmi_t1, np.nan).astype(np.float32)
    mng_ndmi_t2 = np.where(mangrove_valid_t2, ndmi_t2, np.nan).astype(np.float32)

    derived_dir.mkdir(parents=True, exist_ok=True)
    p_ndvi_t1_tif = derived_dir / "mangrove_t1_ndvi_30m.tif"
    p_ndvi_t2_tif = derived_dir / "mangrove_t2_ndvi_30m.tif"
    p_ndmi_t1_tif = derived_dir / "mangrove_t1_ndmi_30m.tif"
    p_ndmi_t2_tif = derived_dir / "mangrove_t2_ndmi_30m.tif"

    _write_float_geotiff(mng_ndvi_t1, grid, p_ndvi_t1_tif)
    _write_float_geotiff(mng_ndvi_t2, grid, p_ndvi_t2_tif)
    _write_float_geotiff(mng_ndmi_t1, grid, p_ndmi_t1_tif)
    _write_float_geotiff(mng_ndmi_t2, grid, p_ndmi_t2_tif)

    p_ndvi_t1_png = derived_dir / "mangrove_t1_ndvi.png"
    p_ndvi_t2_png = derived_dir / "mangrove_t2_ndvi.png"
    p_ndmi_t1_png = derived_dir / "mangrove_t1_ndmi.png"
    p_ndmi_t2_png = derived_dir / "mangrove_t2_ndmi.png"

    render_index_png(mng_ndvi_t1, mangrove_valid_t1, "ndvi", p_ndvi_t1_png, grid)
    render_index_png(mng_ndvi_t2, mangrove_valid_t2, "ndvi", p_ndvi_t2_png, grid)
    render_index_png(mng_ndmi_t1, mangrove_valid_t1, "ndmi", p_ndmi_t1_png, grid)
    render_index_png(mng_ndmi_t2, mangrove_valid_t2, "ndmi", p_ndmi_t2_png, grid)

    layer_paths: dict[str, Path] = {
        "mangrove_t1_ndvi_tif": p_ndvi_t1_tif,
        "mangrove_t2_ndvi_tif": p_ndvi_t2_tif,
        "mangrove_t1_ndmi_tif": p_ndmi_t1_tif,
        "mangrove_t2_ndmi_tif": p_ndmi_t2_tif,
        "mangrove_t1_ndvi_png": p_ndvi_t1_png,
        "mangrove_t2_ndvi_png": p_ndvi_t2_png,
        "mangrove_t1_ndmi_png": p_ndmi_t1_png,
        "mangrove_t2_ndmi_png": p_ndmi_t2_png,
    }

    summary = {
        "provenance_class": "DERIVED",
        "comparison_grid_crs": grid.crs_str,
        "comparison_grid_resolution_m": grid.resolution_m,
        "partition_reconciliation": {
            "aoi_grid_pixels": aoi_total_px,
            "aoi_grid_area_ha": aoi_grid_area_ha,
            "partition_sum_ha": partition_sum_ha,
            "difference_ha": round(partition_sum_ha - aoi_grid_area_ha, 6),
            "reconciled": sum(partition_counts.values()) == aoi_total_px,
            "partition_strata_keys": list(partition_counts.keys()),
            "overlapping_year_view_keys": ["gmw_mangrove_union", "gmw_2023_mangrove", "gmw_2025_mangrove"],
            "note": (
                "Only partition_strata_keys form a mutually exclusive partition of the AOI grid "
                "(do not sum overlapping_year_view_keys alongside partition_strata_keys)."
            ),
        },
        "resampling_details": {
            "sentinel2_reflectance": "Resampling.average from native 10m/20m onto 30m UTM grid; single-offset BOA scaling",
            "sentinel2_scl": "Resampling.nearest onto 30m UTM grid; valid classes {4, 5, 6}",
            "gmw_reference": "Resampling.nearest onto 30m UTM grid (never upscaled as 20m)",
        },
        "strata": {
            "gmw_mangrove_union": _summarize_stratum(
                ndvi_t1,
                ndmi_t1,
                valid_t1,
                ndvi_t2,
                ndmi_t2,
                valid_t2,
                m_union,
                grid.resolution_m,
                "Pixels mapped as mangrove in GMW 2023 and/or 2025.",
            ),
            "gmw_2023_mangrove": _summarize_stratum(
                ndvi_t1,
                ndmi_t1,
                valid_t1,
                ndvi_t2,
                ndmi_t2,
                valid_t2,
                m23,
                grid.resolution_m,
                "Pixels mapped as mangrove in GMW 2023.",
            ),
            "gmw_2025_mangrove": _summarize_stratum(
                ndvi_t1,
                ndmi_t1,
                valid_t1,
                ndvi_t2,
                ndmi_t2,
                valid_t2,
                m25,
                grid.resolution_m,
                "Pixels mapped as mangrove in GMW 2025.",
            ),
            "persistent_mangrove": _summarize_stratum(
                ndvi_t1,
                ndmi_t1,
                valid_t1,
                ndvi_t2,
                ndmi_t2,
                valid_t2,
                persistent,
                grid.resolution_m,
                "Persistent GMW mapped mangrove (2023 and 2025 intersection); isolates condition shifts without transition mixing.",
            ),
            "gmw_mapped_gain": _summarize_stratum(
                ndvi_t1,
                ndmi_t1,
                valid_t1,
                ndvi_t2,
                ndmi_t2,
                valid_t2,
                gain,
                grid.resolution_m,
                "Descriptive Sentinel-2 spectral response for pixels mapped as gain (2025 only) by GMW; does not independently verify gain.",
            ),
            "gmw_mapped_loss": _summarize_stratum(
                ndvi_t1,
                ndmi_t1,
                valid_t1,
                ndvi_t2,
                ndmi_t2,
                valid_t2,
                loss,
                grid.resolution_m,
                "Descriptive Sentinel-2 spectral response for pixels mapped as loss (2023 only) by GMW; does not independently verify loss.",
            ),
            "non_mangrove_terrestrial": _summarize_stratum(
                ndvi_t1,
                ndmi_t1,
                valid_t1,
                ndvi_t2,
                ndmi_t2,
                valid_t2,
                non_mng_terrestrial,
                grid.resolution_m,
                "Non-mangrove terrestrial pixels (SCL 4/5 outside GMW mangrove extent; excludes water).",
            ),
            "open_water": _summarize_stratum(
                ndvi_t1,
                ndmi_t1,
                valid_t1,
                ndvi_t2,
                ndmi_t2,
                valid_t2,
                open_water,
                grid.resolution_m,
                "Non-mangrove water pixels (SCL 6 outside GMW mangrove extent).",
            ),
            "unmapped_or_invalid": _summarize_stratum(
                ndvi_t1,
                ndmi_t1,
                valid_t1,
                ndvi_t2,
                ndmi_t2,
                valid_t2,
                unmapped_or_invalid,
                grid.resolution_m,
                "AOI pixels outside GMW habitat mask or failing SCL {4,5,6} validity on either date.",
            ),
        },
    }

    return StratifiedAnalysisOutput(layer_paths=layer_paths, summary=summary)
