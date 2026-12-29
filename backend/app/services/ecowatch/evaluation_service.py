"""Quantitative model evaluation, area reconciliation, confidence analysis, and spatial disagreement.

All GMW-based metrics are explicitly labelled as exploratory agreement against an independent
external mapping reference (~30 m GMW v4.1.12), NEVER locally validated ground-truth accuracy.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from pyproj import Transformer
from rasterio.crs import CRS
from rasterio.warp import Resampling, reproject
from scipy.ndimage import label as nd_label

from app.services.ecowatch.preprocessing_service import AnalysisGrid, save_mercator_rgba_png
from bluecarbon.schema import CLASSES, IGNORE_INDEX

# Categorical codes for the 30 m spatial disagreement raster
DISAGREE_NON_MANGROVE = 0
DISAGREE_AGREEMENT_MANGROVE = 1
DISAGREE_UNET_ONLY = 2
DISAGREE_GMW_ONLY = 3
DISAGREE_INVALID = 255

DISAGREE_LABELS: dict[int, str] = {
    DISAGREE_NON_MANGROVE: "AGREEMENT_NON_MANGROVE",
    DISAGREE_AGREEMENT_MANGROVE: "AGREEMENT_MANGROVE",
    DISAGREE_UNET_ONLY: "UNET_MANGROVE_ONLY",
    DISAGREE_GMW_ONLY: "GMW_MANGROVE_ONLY",
    DISAGREE_INVALID: "INVALID_OR_UNOBSERVED",
}

DISAGREE_COLORS_RGBA: dict[int, tuple[int, int, int, int]] = {
    DISAGREE_NON_MANGROVE: (100, 116, 139, 75),  # muted translucent slate
    DISAGREE_AGREEMENT_MANGROVE: (16, 185, 129, 235),  # emerald
    DISAGREE_UNET_ONLY: (14, 165, 233, 235),  # sky blue
    DISAGREE_GMW_ONLY: (244, 63, 94, 235),  # rose/coral
    DISAGREE_INVALID: (0, 0, 0, 0),  # transparent
}


@dataclass(frozen=True)
class ModelEvaluationOutputs:
    """Artifacts and structured evaluation payload produced from U-Net + GMW comparison."""

    disagreement_grid: np.ndarray  # uint8 on 30 m grid
    unet_30m_grid: np.ndarray  # uint8 on 30 m grid
    conf_30m_grid: np.ndarray  # float32 (0..100) on 30 m grid
    disagreement_tif_path: Path
    disagreement_png_path: Path
    overlay_coordinates: list[list[float]]
    summary: dict[str, Any]


def compute_binary_confusion_metrics(
    *,
    unet_positive: np.ndarray,
    reference_positive: np.ndarray,
    valid_mask: np.ndarray,
    pixel_area_ha: float,
    comparison_label: str = "Exploratory agreement with GMW reference product",
) -> dict[str, Any]:
    """Compute exact pixel-count binary confusion matrix and agreement metrics on `valid_mask`."""
    v = valid_mask.astype(bool)
    up = unet_positive.astype(bool)
    rp = reference_positive.astype(bool)

    tp = int((v & up & rp).sum())
    fp = int((v & up & ~rp).sum())
    fn = int((v & ~up & rp).sum())
    tn = int((v & ~up & ~rp).sum())
    total = int(v.sum())

    union = tp + fp + fn
    iou = round(tp / union, 4) if union > 0 else None
    dice_f1 = round((2 * tp) / (2 * tp + fp + fn), 4) if (2 * tp + fp + fn) > 0 else None
    precision = round(tp / (tp + fp), 4) if (tp + fp) > 0 else None
    recall = round(tp / (tp + fn), 4) if (tp + fn) > 0 else None
    specificity = round(tn / (tn + fp), 4) if (tn + fp) > 0 else None
    balanced_acc = (
        round(0.5 * (recall + specificity), 4)
        if (recall is not None and specificity is not None)
        else None
    )
    overall = round((tp + tn) / total, 4) if total > 0 else None
    pos_share_pct = round(((tp + fn) / total) * 100.0, 2) if total > 0 else 0.0

    return {
        "label": comparison_label,
        "is_ground_truth_accuracy": False,
        "valid_pixel_count": total,
        "valid_area_ha": round(total * pixel_area_ha, 4),
        "reconciled": (tp + fp + fn + tn) == total,
        "counts": {
            "true_positive_px": tp,
            "false_positive_px": fp,
            "false_negative_px": fn,
            "true_negative_px": tn,
        },
        "areas_ha": {
            "true_positive_ha": round(tp * pixel_area_ha, 4),
            "false_positive_ha": round(fp * pixel_area_ha, 4),
            "false_negative_ha": round(fn * pixel_area_ha, 4),
            "true_negative_ha": round(tn * pixel_area_ha, 4),
        },
        "metrics": {
            "iou": iou,
            "dice_f1": dice_f1,
            "reference_positive_precision": precision,
            "reference_positive_recall": recall,
            "specificity": specificity,
            "balanced_accuracy": balanced_acc,
            "overall_pixel_agreement": overall,
        },
        "class_imbalance": {
            "reference_positive_share_pct": pos_share_pct,
            "warning": (
                "Non-mangrove dominates the study area; overall pixel agreement is heavily inflated "
                "by true negatives and must NOT be used as the principal performance metric. "
                "Prioritize IoU, Dice/F1, precision, recall, and balanced accuracy."
            ),
        },
    }


def _summarize_conf_values(vals: np.ndarray) -> dict[str, Any]:
    finite = vals[np.isfinite(vals)]
    if finite.size == 0:
        return {
            "count": 0,
            "mean_pct": None,
            "median_pct": None,
            "std_pct": None,
            "p5_pct": None,
            "p10_pct": None,
            "p25_pct": None,
            "p75_pct": None,
            "p90_pct": None,
            "p95_pct": None,
            "histogram_10pct_bins": {},
        }
    bins = np.arange(0, 110, 10)
    hist, _ = np.histogram(np.clip(finite, 0.0, 100.0), bins=bins)
    hist_dict = {f"{int(bins[i])}-{int(bins[i + 1])}%": int(hist[i]) for i in range(len(hist))}
    return {
        "count": int(finite.size),
        "mean_pct": round(float(np.mean(finite)), 2),
        "median_pct": round(float(np.median(finite)), 2),
        "std_pct": round(float(np.std(finite)), 2),
        "p5_pct": round(float(np.percentile(finite, 5)), 2),
        "p10_pct": round(float(np.percentile(finite, 10)), 2),
        "p25_pct": round(float(np.percentile(finite, 25)), 2),
        "p75_pct": round(float(np.percentile(finite, 75)), 2),
        "p90_pct": round(float(np.percentile(finite, 90)), 2),
        "p95_pct": round(float(np.percentile(finite, 95)), 2),
        "histogram_10pct_bins": hist_dict,
    }


def _extract_disagreement_clusters(
    disagree_grid: np.ndarray,
    conf_30m: np.ndarray,
    grid_30m: AnalysisGrid,
    *,
    min_cluster_pixels: int = 2,
    max_clusters_per_category: int = 10,
) -> list[dict[str, Any]]:
    """Identify spatially coherent disagreement/agreement clusters using 8-connected components."""
    structure = np.ones((3, 3), dtype=np.int32)
    px_ha = (grid_30m.resolution_m**2) / 10_000.0
    to_wgs = Transformer.from_crs(f"EPSG:{grid_30m.crs_epsg}", "EPSG:4326", always_xy=True)
    clusters: list[dict[str, Any]] = []

    category_context = {
        DISAGREE_UNET_ONLY: "Predicted mangrove outside GMW mask (possible narrow fringe, mixed pixel, or false positive).",
        DISAGREE_GMW_ONLY: "GMW-mapped mangrove not predicted as class=1 by U-Net (possible tidal stage, SAR gamma0/sigma0 shift, or omission).",
        DISAGREE_AGREEMENT_MANGROVE: "Both U-Net and GMW agree on mangrove presence (not independently verified ground truth).",
    }

    for code, context_note in category_context.items():
        mask = disagree_grid == code
        if not mask.any():
            continue
        labeled, num_features = nd_label(mask, structure=structure)
        cat_clusters: list[dict[str, Any]] = []
        for comp_id in range(1, num_features + 1):
            cmask = labeled == comp_id
            cnt = int(cmask.sum())
            if cnt < min_cluster_pixels:
                continue
            ys, xs = np.nonzero(cmask)
            cy = float(np.mean(ys))
            cx = float(np.mean(xs))
            # Convert pixel center coordinates to WGS84 lon/lat
            x_utm, y_utm = grid_30m.transform * (cx + 0.5, cy + 0.5)
            lon, lat = to_wgs.transform(x_utm, y_utm)
            x0, y0 = grid_30m.transform * (float(xs.min()), float(ys.max() + 1))
            x1, y1 = grid_30m.transform * (float(xs.max() + 1), float(ys.min()))
            west, south = to_wgs.transform(x0, y0)
            east, north = to_wgs.transform(x1, y1)
            cvals = conf_30m[cmask]
            finite_c = cvals[np.isfinite(cvals)]
            cat_clusters.append(
                {
                    "category_code": code,
                    "category": DISAGREE_LABELS[code],
                    "pixel_count": cnt,
                    "area_ha": round(cnt * px_ha, 2),
                    "centroid_lon": round(float(lon), 6),
                    "centroid_lat": round(float(lat), 6),
                    "bbox_wgs84": [
                        round(float(west), 6),
                        round(float(south), 6),
                        round(float(east), 6),
                        round(float(north), 6),
                    ],
                    "mean_confidence_score_pct": round(float(np.mean(finite_c)), 2) if finite_c.size else None,
                    "reference_context": context_note,
                }
            )
        cat_clusters.sort(key=lambda item: (-item["pixel_count"], item["centroid_lat"]))
        clusters.extend(cat_clusters[:max_clusters_per_category])

    clusters.sort(key=lambda item: (-item["pixel_count"], item["category"]))
    return clusters


def _write_disagreement_geotiff(arr: np.ndarray, grid: AnalysisGrid, path: Path) -> None:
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
        nodata=DISAGREE_INVALID,
        compress="deflate",
    ) as dst:
        dst.write(arr.astype(np.uint8), 1)


def _render_disagreement_png(arr: np.ndarray, grid: AnalysisGrid, path: Path) -> list[list[float]]:
    rgba = np.zeros((*arr.shape, 4), dtype=np.uint8)
    for code, col in DISAGREE_COLORS_RGBA.items():
        if code == DISAGREE_INVALID:
            continue
        m = arr == code
        if m.any():
            rgba[m] = col
    return save_mercator_rgba_png(rgba, grid, path)


def run_model_evaluation_and_disagreement(
    *,
    cls_10m: np.ndarray,
    conf_10m: np.ndarray,
    grid_10m: AnalysisGrid,
    gmw_comparison: Any,
    derived_dir: Path,
    checkpoint_sha256: str | None = None,
    checkpoint_config: dict[str, Any] | None = None,
    min_cluster_pixels: int = 2,
) -> ModelEvaluationOutputs:
    """Reconcile native 10 m vs 30 m grid areas, compute confusion matrix, confidence & disagreement outputs."""
    grid_30m = gmw_comparison.grid_30m
    gmw_2025 = gmw_comparison.mask_2025_grid
    gmw_2023 = gmw_comparison.mask_2023_grid
    gmw_year = gmw_comparison.source_t2.year

    # Mode-aggregate 10 m class predictions and mean-aggregate 10 m confidence scores to 30 m grid
    unet_30m = np.full((grid_30m.height, grid_30m.width), IGNORE_INDEX, dtype=np.uint8)
    reproject(
        source=cls_10m,
        destination=unet_30m,
        src_transform=grid_10m.transform,
        src_crs=CRS.from_epsg(grid_10m.crs_epsg),
        dst_transform=grid_30m.transform,
        dst_crs=CRS.from_epsg(grid_30m.crs_epsg),
        resampling=Resampling.mode,
        src_nodata=IGNORE_INDEX,
        dst_nodata=IGNORE_INDEX,
    )

    conf_30m = np.full((grid_30m.height, grid_30m.width), np.nan, dtype=np.float32)
    reproject(
        source=conf_10m,
        destination=conf_30m,
        src_transform=grid_10m.transform,
        src_crs=CRS.from_epsg(grid_10m.crs_epsg),
        dst_transform=grid_30m.transform,
        dst_crs=CRS.from_epsg(grid_30m.crs_epsg),
        resampling=Resampling.average,
        src_nodata=np.nan,
        dst_nodata=np.nan,
    )

    # Native 10 m vs 30 m comparison grid area reconciliation
    px_ha_10 = (grid_10m.resolution_m**2) / 10_000.0
    px_ha_30 = (grid_30m.resolution_m**2) / 10_000.0

    valid_10m = grid_10m.aoi_mask & (cls_10m != IGNORE_INDEX)
    mng_10m = valid_10m & (cls_10m == 1)

    valid_30m = grid_30m.aoi_mask & (unet_30m != IGNORE_INDEX) & (gmw_2025 != 255)
    unet_mng_30m = valid_30m & (unet_30m == 1)
    gmw_mng_30m = valid_30m & (gmw_2025 == 1)
    gmw_pers_30m = valid_30m & (gmw_2023 == 1) & (gmw_2025 == 1)

    area_10m_ha = round(int(mng_10m.sum()) * px_ha_10, 4)
    area_30m_ha = round(int(unet_mng_30m.sum()) * px_ha_30, 4)
    area_diff_ha = round(area_30m_ha - area_10m_ha, 4)

    area_reconciliation = {
        "native_10m_grid": {
            "crs": grid_10m.crs_str,
            "resolution_m": grid_10m.resolution_m,
            "pixel_area_ha": px_ha_10,
            "aoi_pixels": int(grid_10m.aoi_mask.sum()),
            "aoi_area_ha": round(int(grid_10m.aoi_mask.sum()) * px_ha_10, 4),
            "valid_predicted_pixels": int(valid_10m.sum()),
            "valid_predicted_area_ha": round(int(valid_10m.sum()) * px_ha_10, 4),
            "mangrove_pixels": int(mng_10m.sum()),
            "mangrove_area_ha": area_10m_ha,
        },
        "comparison_30m_grid": {
            "crs": grid_30m.crs_str,
            "resolution_m": grid_30m.resolution_m,
            "pixel_area_ha": px_ha_30,
            "aoi_pixels": int(grid_30m.aoi_mask.sum()),
            "aoi_area_ha": round(int(grid_30m.aoi_mask.sum()) * px_ha_30, 4),
            "valid_compared_pixels": int(valid_30m.sum()),
            "valid_compared_area_ha": round(int(valid_30m.sum()) * px_ha_30, 4),
            "unet_mangrove_pixels": int(unet_mng_30m.sum()),
            "unet_mangrove_area_ha": area_30m_ha,
            "gmw_reference_pixels": int(gmw_mng_30m.sum()),
            "gmw_reference_area_ha": round(int(gmw_mng_30m.sum()) * px_ha_30, 4),
            "gmw_persistent_pixels": int(gmw_pers_30m.sum()),
            "gmw_persistent_area_ha": round(int(gmw_pers_30m.sum()) * px_ha_30, 4),
            "gmw_full_aoi_30m_area_ha": round(int((grid_30m.aoi_mask & (gmw_2025 == 1)).sum()) * px_ha_30, 4),
        },
        "difference_30m_minus_10m_ha": area_diff_ha,
        "explanation": (
            "Native 10 m mangrove area sums 0.01 ha pixels directly from predict_array(). "
            "Comparison 30 m mangrove area applies Resampling.mode across 3x3 blocks (0.09 ha/px) "
            "and intersects with valid GMW cells inside the 30 m AOI mask. Mode aggregation over "
            "mixed coastal fringes and nodata boundaries shifts total area without altering native 10 m predictions."
        ),
    }

    # Exact pixel-count confusion matrix on common 30 m mask
    confusion = compute_binary_confusion_metrics(
        unet_positive=unet_mng_30m,
        reference_positive=gmw_mng_30m,
        valid_mask=valid_30m,
        pixel_area_ha=px_ha_30,
        comparison_label=f"Exploratory agreement with GMW v4.1.12 ({gmw_year}, ~30 m reference product)",
    )

    # Spatial disagreement categorical raster
    disagree = np.full((grid_30m.height, grid_30m.width), DISAGREE_INVALID, dtype=np.uint8)
    disagree[valid_30m & ~unet_mng_30m & ~gmw_mng_30m] = DISAGREE_NON_MANGROVE
    disagree[valid_30m & unet_mng_30m & gmw_mng_30m] = DISAGREE_AGREEMENT_MANGROVE
    disagree[valid_30m & unet_mng_30m & ~gmw_mng_30m] = DISAGREE_UNET_ONLY
    disagree[valid_30m & ~unet_mng_30m & gmw_mng_30m] = DISAGREE_GMW_ONLY

    disagree_tif = derived_dir / "model_disagreement_30m.tif"
    disagree_png = derived_dir / "model_disagreement.png"
    _write_disagreement_geotiff(disagree, grid_30m, disagree_tif)
    overlay_coords = _render_disagreement_png(disagree, grid_30m, disagree_png)

    # Category totals check
    category_counts: dict[str, dict[str, Any]] = {}
    for code, lbl in DISAGREE_LABELS.items():
        if code == DISAGREE_INVALID:
            cnt = int((grid_30m.aoi_mask & (disagree == code)).sum())
        else:
            cnt = int((disagree == code).sum())
        category_counts[lbl] = {
            "code": code,
            "pixel_count": cnt,
            "area_ha": round(cnt * px_ha_30, 4),
        }

    clusters = _extract_disagreement_clusters(
        disagree, conf_30m, grid_30m, min_cluster_pixels=min_cluster_pixels
    )

    # Confidence analysis (uncalibrated softmax scores — NOT calibrated probabilities!)
    conf_by_class: dict[str, Any] = {}
    for hcls in CLASSES:
        cm = valid_10m & (cls_10m == hcls.id)
        if cm.any():
            conf_by_class[hcls.key] = {
                "name": hcls.name,
                **_summarize_conf_values(conf_10m[cm]),
            }

    conf_by_stratum: dict[str, Any] = {}
    for code in (
        DISAGREE_AGREEMENT_MANGROVE,
        DISAGREE_UNET_ONLY,
        DISAGREE_GMW_ONLY,
        DISAGREE_NON_MANGROVE,
    ):
        sm = disagree == code
        conf_by_stratum[DISAGREE_LABELS[code]] = _summarize_conf_values(conf_30m[sm])

    # Confidence threshold sensitivity sweep for predicted-mangrove agreement (does not modify weights/outputs)
    threshold_sweep: list[dict[str, Any]] = []
    for thr in (50, 60, 70, 80, 90):
        high_conf_mng = unet_mng_30m & np.isfinite(conf_30m) & (conf_30m >= float(thr))
        abstained_mng = int((unet_mng_30m & (~np.isfinite(conf_30m) | (conf_30m < float(thr)))).sum())
        m = compute_binary_confusion_metrics(
            unet_positive=high_conf_mng,
            reference_positive=gmw_mng_30m,
            valid_mask=valid_30m,
            pixel_area_ha=px_ha_30,
        )
        threshold_sweep.append(
            {
                "confidence_threshold_pct": thr,
                "retained_unet_mangrove_px": int(high_conf_mng.sum()),
                "abstained_unet_mangrove_px": abstained_mng,
                "iou": m["metrics"]["iou"],
                "dice_f1": m["metrics"]["dice_f1"],
                "precision": m["metrics"]["reference_positive_precision"],
                "recall": m["metrics"]["reference_positive_recall"],
            }
        )

    confidence_analysis = {
        "score_semantics": (
            "Top-class softmax model confidence scores (0-100%) from 3-way flip TTA in predict_array(). "
            "These scores are UNCALIBRATED relative model confidence indicators, NOT calibrated probabilities "
            "of correctness."
        ),
        "overall_10m": _summarize_conf_values(conf_10m[valid_10m]),
        "by_predicted_class_10m": conf_by_class,
        "by_disagreement_stratum_30m": conf_by_stratum,
        "mangrove_threshold_sensitivity_30m": threshold_sweep,
    }

    # Class-wise comparison note: GMW provides binary mangrove vs non-mangrove only
    classwise_comparison = {
        "reference_supports_7_classes": False,
        "note": (
            "GMW v4.1.12 provides binary mangrove vs non-mangrove labels only. "
            "Class-wise precision/recall across the 7 U-Net habitat classes cannot be computed "
            "against GMW without inventing labels; only class distributions inside GMW strata are reported."
        ),
        "unet_classes_in_gmw_2025": [
            {
                "class_id": hcls.id,
                "key": hcls.key,
                "name": hcls.name,
                "pixels_30m": int((gmw_mng_30m & (unet_30m == hcls.id)).sum()),
                "area_ha": round(int((gmw_mng_30m & (unet_30m == hcls.id)).sum()) * px_ha_30, 4),
            }
            for hcls in CLASSES
            if int((gmw_mng_30m & (unet_30m == hcls.id)).sum()) > 0
        ],
    }

    summary: dict[str, Any] = {
        "provenance_class": "MODEL_DERIVED",
        "evaluation_scope": "Exploratory agreement with GMW reference product (not local accuracy)",
        "local_field_validation_status": "LOCAL_FIELD_VALIDATION_UNAVAILABLE",
        "checkpoint_sha256": checkpoint_sha256,
        "checkpoint_config": checkpoint_config or {},
        "area_reconciliation": area_reconciliation,
        "binary_confusion_matrix": confusion,
        "classwise_reference_note": classwise_comparison,
        "confidence_analysis": confidence_analysis,
        "spatial_disagreement": {
            "grid_crs": grid_30m.crs_str,
            "grid_resolution_m": grid_30m.resolution_m,
            "overlay_coordinates": overlay_coords,
            "categories": category_counts,
            "cluster_count": len(clusters),
            "clusters": clusters,
            "interpretation_note": (
                "Disagreements reflect spatial/temporal/sensor/definition differences between a 10 m "
                "deep-learning classifier (RTC gamma0 dB + optical) and a ~30 m global product (GMW v4.1.12). "
                "Disagreement zones are targets for field inspection, not automatic errors."
            ),
        },
    }

    return ModelEvaluationOutputs(
        disagreement_grid=disagree,
        unet_30m_grid=unet_30m,
        conf_30m_grid=conf_30m,
        disagreement_tif_path=disagree_tif,
        disagreement_png_path=disagree_png,
        overlay_coordinates=overlay_coords,
        summary=summary,
    )
