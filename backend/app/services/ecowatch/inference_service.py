"""Feasibility assessment and real-site exploratory inference for inherited models/bluecarbon_v2.pt."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from rasterio.crs import CRS
from rasterio.warp import Resampling, reproject

from app.core.config import Settings
from app.services.ecowatch.acquisition_service import sha256_file
from app.services.ecowatch.evaluation_service import run_model_evaluation_and_disagreement
from app.services.ecowatch.model_input_service import (
    ModelInputBundle,
    ModelInputProvider,
    prepare_unet_inputs_for_epoch,
)
from app.services.ecowatch.preprocessing_service import AnalysisGrid, save_mercator_rgba_png
from app.services.ecowatch.sampling_service import generate_stratified_sample_plan
from app.services.ecowatch.stac_service import InternalAcquisition, StacProvider
from bluecarbon.features import FEATURE_NAMES_ANC_RADAR
from bluecarbon.model import load_checkpoint
from bluecarbon.predict import predict_array
from bluecarbon.priors import apply_to_classes, mangrove_possible, raster_center_lat
from bluecarbon.schema import CLASSES, IGNORE_INDEX, palette_rgb

SINGLE_DATE_STAC_AVAILABLE = {"B2", "B3", "B4", "B8", "B11", "NDVI", "NDMI"}

MODEL_TRAINING_LIMITATIONS = [
    "Training labels for models/bluecarbon_v2.pt derived mangrove targets from Global Mangrove Watch v3 intersected with ESA WorldCover across 71 coastal sites; Ratnagiri/Ansure Creek was not part of the 5-site held-out benchmark.",
    "Upstream Sentinel-1 training features used Google Earth Engine S1_GRD (sigma0 dB), whereas real-site runtime acquisition uses Planetary Computer Sentinel-1 RTC (gamma0 converted to dB); radiometric normalization assumes approximate correspondence.",
    "Inherited 10m prediction combines 10m S2 bands, bilinear-upsampled 20m S2 red-edge/SWIR bands, 30m NASADEM elevation, and 30m Murray et al. (2022) historical 2017-2019 tidal-wetland probability.",
    "Outputs represent exploratory deep-learning habitat likelihoods only — NOT ground-truthed extent, certified carbon stock, or accredited restoration verification.",
]


@dataclass(frozen=True)
class ModelInferenceOutputs:
    """File paths produced by real-site U-Net inference, evaluation, and sampling."""

    class_tif_path: Path
    class_png_path: Path
    confidence_tif_path: Path
    confidence_png_path: Path
    disagreement_tif_path: Path | None = None
    disagreement_png_path: Path | None = None
    sample_plan_geojson_path: Path | None = None
    sample_plan_csv_path: Path | None = None


def evaluate_model_feasibility(model_path: Path) -> tuple[str, dict[str, Any]]:
    """Inspect models/bluecarbon_v2.pt metadata and legacy single-date optical availability."""
    if not model_path.exists():
        return (
            "UNAVAILABLE_CHECKPOINT_MISSING",
            {
                "provenance_class": "MODEL_DERIVED",
                "status": "UNAVAILABLE_CHECKPOINT_MISSING",
                "checkpoint_path": model_path.name,
                "checkpoint_sha256": None,
                "missing_features": list(FEATURE_NAMES_ANC_RADAR),
                "reason": "Inherited model checkpoint file was not found at configured path.",
            },
        )

    checkpoint_sha256 = sha256_file(model_path)
    from bluecarbon.predictors import load_predictor

    predictor = load_predictor(model_path, device="cpu", seagrass=False)
    required_features = list(getattr(predictor, "features", FEATURE_NAMES_ANC_RADAR))
    missing_features = [feat for feat in required_features if feat not in SINGLE_DATE_STAC_AVAILABLE]

    blocker_details = {
        "ELEV": "NASADEM 30m elevation layer",
        "TIDAL": "Murray et al. (2022) tidal wetland probability layer",
        "CLEAR_WATER": "Seasonal clearest-20% Sentinel-2 composite bands (B2_CLEAR..B8_CLEAR + log ratios)",
        "SENTINEL_1_SAR": "Sentinel-1 C-band dual-pol backscatter (S1_VV, S1_VH, S1_VH_VV)",
        "EXTRA_S2_BANDS": "Red-edge / SWIR2 bands (B5, B6, B7, B8A, B12) and NDWI/MNDWI",
    }

    return (
        "UNAVAILABLE_MISSING_INPUTS",
        {
            "provenance_class": "MODEL_DERIVED",
            "status": "UNAVAILABLE_MISSING_INPUTS",
            "model_name": predictor.meta.get("extra", {}).get("name", "BlueCarbon-AI v2"),
            "arch": predictor.meta.get("arch"),
            "encoder": predictor.meta.get("encoder"),
            "checkpoint_filename": model_path.name,
            "checkpoint_sha256": checkpoint_sha256,
            "required_feature_count": len(required_features),
            "required_features": required_features,
            "missing_features": missing_features,
            "missing_input_groups": blocker_details,
            "reason": (
                "Single-date 4-band Sentinel-2 L2A acquisition alone lacks the remaining 18 of 25 "
                "required bands/ancillary/SAR features. Real-site inference requires full 25-feature assembly."
            ),
        },
    )


def _write_uint8_geotiff(arr: np.ndarray, grid: AnalysisGrid, path: Path, nodata: int = IGNORE_INDEX) -> None:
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
        nodata=nodata,
        compress="deflate",
    ) as dst:
        dst.write(arr.astype(np.uint8), 1)


def _write_float32_geotiff(arr: np.ndarray, grid: AnalysisGrid, path: Path) -> None:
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


def _render_class_overlay(cls: np.ndarray, grid: AnalysisGrid, path: Path) -> list[list[float]]:
    """Render 7-class habitat prediction to EPSG:3857 RGBA PNG using exact schema palette."""
    pal = palette_rgb()
    rgba = np.zeros((*cls.shape, 4), dtype=np.uint8)
    for idx, rgb in enumerate(pal):
        mask = cls == idx
        if mask.any():
            rgba[mask, 0] = rgb[0]
            rgba[mask, 1] = rgb[1]
            rgba[mask, 2] = rgb[2]
            rgba[mask, 3] = 225
    return save_mercator_rgba_png(rgba, grid, path)


def _render_confidence_overlay(conf_pct: np.ndarray, valid_mask: np.ndarray, grid: AnalysisGrid, path: Path) -> list[list[float]]:
    """Render prediction top-class probability (0..100%) to Mercator RGBA PNG."""
    rgba = np.zeros((*conf_pct.shape, 4), dtype=np.uint8)
    ok = valid_mask & np.isfinite(conf_pct)
    if ok.any():
        t = np.clip((np.nan_to_num(conf_pct, nan=0.0) - 30.0) / 70.0, 0.0, 1.0)
        # Low confidence: warm coral/amber (217,119,6) -> medium cyan (14,116,144) -> high emerald (5,150,105)
        low_m = ok & (t < 0.5)
        high_m = ok & (t >= 0.5)
        if low_m.any():
            f = np.clip(t[low_m] * 2.0, 0.0, 1.0)
            rgba[low_m, 0] = np.round(217 + (14 - 217) * f).astype(np.uint8)
            rgba[low_m, 1] = np.round(119 + (116 - 119) * f).astype(np.uint8)
            rgba[low_m, 2] = np.round(6 + (144 - 6) * f).astype(np.uint8)
            rgba[low_m, 3] = 225
        if high_m.any():
            f = np.clip((t[high_m] - 0.5) * 2.0, 0.0, 1.0)
            rgba[high_m, 0] = np.round(14 + (5 - 14) * f).astype(np.uint8)
            rgba[high_m, 1] = np.round(116 + (150 - 116) * f).astype(np.uint8)
            rgba[high_m, 2] = np.round(144 + (105 - 144) * f).astype(np.uint8)
            rgba[high_m, 3] = 225
    return save_mercator_rgba_png(rgba, grid, path)


def _compare_unet_with_gmw_exploratory(
    *,
    cls_10m: np.ndarray,
    grid_10m: AnalysisGrid,
    gmw_cmp: Any,
) -> dict[str, Any]:
    """Compare U-Net 10m classification against GMW v4.1.12 30m mask on the 30m reference grid.

    Exploratory spatial agreement only — NEVER reported as local site accuracy.
    """
    grid_30m = gmw_cmp.grid_30m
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

    px_ha = (grid_30m.resolution_m**2) / 10_000.0
    valid_cmp = grid_30m.aoi_mask & (unet_30m != IGNORE_INDEX) & (gmw_cmp.mask_2025_grid != 255)
    valid_cnt = int(valid_cmp.sum())
    if valid_cnt == 0:
        return {
            "comparison_type": "EXPLORATORY_SPATIAL_AGREEMENT_ONLY",
            "status": "NO_OVERLAPPING_VALID_PIXELS",
            "disclaimer": "No valid overlapping 30m pixels between U-Net prediction and GMW AOI.",
        }

    unet_mang = valid_cmp & (unet_30m == 1)
    gmw_t2_mang = valid_cmp & (gmw_cmp.mask_2025_grid == 1)
    gmw_pers = valid_cmp & (gmw_cmp.mask_2023_grid == 1) & (gmw_cmp.mask_2025_grid == 1)
    yr_t2 = gmw_cmp.source_t2.year

    both_cnt = int((valid_cmp & unet_mang & gmw_t2_mang).sum())
    unet_only_cnt = int((valid_cmp & unet_mang & ~gmw_t2_mang).sum())
    gmw_only_cnt = int((valid_cmp & ~unet_mang & gmw_t2_mang).sum())
    neither_cnt = int((valid_cmp & ~unet_mang & ~gmw_t2_mang).sum())
    union_cnt = both_cnt + unet_only_cnt + gmw_only_cnt

    pers_cnt = int(gmw_pers.sum())
    pers_breakdown: list[dict[str, Any]] = []
    if pers_cnt > 0:
        for hcls in CLASSES:
            c_cnt = int((gmw_pers & (unet_30m == hcls.id)).sum())
            if c_cnt > 0:
                pers_breakdown.append(
                    {
                        "class_id": hcls.id,
                        "key": hcls.key,
                        "name": hcls.name,
                        "pixels_30m": c_cnt,
                        "area_ha": round(c_cnt * px_ha, 2),
                        "share_of_persistent_pct": round((c_cnt / pers_cnt) * 100.0, 2),
                    }
                )

    return {
        "comparison_type": "EXPLORATORY_SPATIAL_AGREEMENT_ONLY",
        "disclaimer": (
            "Exploratory spatial comparison between inherited U-Net (mode-resampled 10m->30m) "
            f"and GMW {yr_t2} (~30m REFERENCE_PRODUCT). Neither is locally validated ground truth; "
            "high agreement does NOT constitute local accuracy validation."
        ),
        "comparison_grid_crs": grid_30m.crs_str,
        "comparison_grid_resolution_m": grid_30m.resolution_m,
        "gmw_year_compared": yr_t2,
        "valid_compared_area_ha": round(valid_cnt * px_ha, 2),
        "both_mangrove_ha": round(both_cnt * px_ha, 2),
        "unet_only_mangrove_ha": round(unet_only_cnt * px_ha, 2),
        "gmw_only_mangrove_ha": round(gmw_only_cnt * px_ha, 2),
        "neither_mangrove_ha": round(neither_cnt * px_ha, 2),
        "jaccard_iou": round(both_cnt / union_cnt, 4) if union_cnt > 0 else 0.0,
        "binary_spatial_agreement_pct": round(((both_cnt + neither_cnt) / valid_cnt) * 100.0, 2),
        "gmw_persistent_mangrove_total_ha": round(pers_cnt * px_ha, 2),
        "unet_classes_within_gmw_persistent": pers_breakdown,
    }


def run_real_site_unet_inference(
    *,
    model_path: Path,
    acquisition: InternalAcquisition,
    boundary_geojson: dict[str, Any],
    run_dir: Path,
    derived_dir: Path,
    storage_root: Path,
    settings: Settings,
    stac_provider: StacProvider,
    model_input_provider: ModelInputProvider | None = None,
    gmw_comparison: Any | None = None,
    tag: str = "t2",
) -> tuple[str, dict[str, Any], ModelInputBundle | None, ModelInferenceOutputs | None]:
    """Execute full 25-feature input verification and inherited U-Net exploratory inference.

    Returns (model_status, model_info_dict, input_bundle, inference_outputs).
    Never runs inference when any required feature is missing or invalid.
    """
    if not model_path.exists():
        status, info = evaluate_model_feasibility(model_path)
        return status, info, None, None

    checkpoint_sha256 = sha256_file(model_path)

    # Assemble & validate all 25 required features before loading PyTorch model
    bundle = prepare_unet_inputs_for_epoch(
        acquisition=acquisition,
        boundary_geojson=boundary_geojson,
        run_dir=run_dir,
        storage_root=storage_root,
        settings=settings,
        stac_provider=stac_provider,
        model_input_provider=model_input_provider,
        tag=tag,
    )

    if not bundle.ready_for_inference or bundle.bands is None or bundle.anc is None or bundle.valid_inference_mask is None:
        return (
            bundle.status,
            {
                "provenance_class": "MODEL_DERIVED",
                "status": bundle.status,
                "exploratory_status": "BLOCKED_INCOMPLETE_INPUTS",
                "checkpoint_filename": model_path.name,
                "checkpoint_sha256": checkpoint_sha256,
                "required_feature_count": len(FEATURE_NAMES_ANC_RADAR),
                "required_features": list(FEATURE_NAMES_ANC_RADAR),
                "missing_features": [
                    r["feature"] for r in bundle.readiness_matrix if r["status"] != "AVAILABLE"
                ],
                "readiness_matrix": bundle.readiness_matrix,
                "feature_qc": bundle.feature_qc,
                "sources": bundle.sources_metadata,
                "reason": bundle.reason,
                "limitations": MODEL_TRAINING_LIMITATIONS,
            },
            bundle,
            None,
        )

    # Load inherited checkpoint via src/bluecarbon/model.py
    model, norm, ck = load_checkpoint(model_path, device="cpu")
    ckpt_features = list(ck.get("features") or FEATURE_NAMES_ANC_RADAR)
    if ckpt_features != list(FEATURE_NAMES_ANC_RADAR):
        raise ValueError(
            f"Checkpoint feature order mismatch: expected {FEATURE_NAMES_ANC_RADAR}, got {ckpt_features}"
        )
    class_bias = ck.get("class_bias")

    # Run tiled inference via src/bluecarbon/predict.py
    cls, conf_unit = predict_array(
        model=model,
        norm=norm,
        bands=bundle.bands,
        tile=256,
        overlap=64,
        tta=True,
        device="cpu",
        anc=bundle.anc,
        names=ckpt_features,
        class_bias=class_bias,
    )

    # Enforce strict AOI/valid intersection mask and ecological latitude range prior
    center_lat = raster_center_lat(
        bundle.grid_10m.transform,
        CRS.from_epsg(bundle.grid_10m.crs_epsg),
        bundle.grid_10m.height,
        bundle.grid_10m.width,
    )
    lat_mangrove_ok = mangrove_possible(center_lat)
    cls_after_prior = apply_to_classes(cls, center_lat)
    valid_inf = bundle.valid_inference_mask & (cls_after_prior != IGNORE_INDEX)
    cls_final = np.where(valid_inf, cls_after_prior, IGNORE_INDEX).astype(np.uint8)

    top_prob = conf_unit * 100.0
    conf_final = np.where(valid_inf, top_prob, np.nan).astype(np.float32)

    # Persist GeoTIFFs + Mercator overlays
    class_tif = derived_dir / "model_habitat_class.tif"
    class_png = derived_dir / "model_habitat_class.png"
    conf_tif = derived_dir / "model_confidence.tif"
    conf_png = derived_dir / "model_confidence.png"

    _write_uint8_geotiff(cls_final, bundle.grid_10m, class_tif, nodata=IGNORE_INDEX)
    _write_float32_geotiff(conf_final, bundle.grid_10m, conf_tif)
    overlay_coords = _render_class_overlay(cls_final, bundle.grid_10m, class_png)
    _render_confidence_overlay(conf_final, valid_inf, bundle.grid_10m, conf_png)

    # Class distribution and per-class confidence summaries
    px_ha_10m = (bundle.grid_10m.resolution_m**2) / 10_000.0
    valid_px_cnt = int(valid_inf.sum())
    aoi_px_cnt = int(bundle.grid_10m.aoi_mask.sum())

    class_summary: list[dict[str, Any]] = []
    for hcls in CLASSES:
        cmask = valid_inf & (cls_final == hcls.id)
        cnt = int(cmask.sum())
        area_ha = round(cnt * px_ha_10m, 2)
        share_pct = round((cnt / valid_px_cnt) * 100.0, 2) if valid_px_cnt > 0 else 0.0
        mean_c = round(float(np.mean(conf_final[cmask])), 2) if cnt > 0 else None
        med_c = round(float(np.median(conf_final[cmask])), 2) if cnt > 0 else None
        class_summary.append(
            {
                "id": hcls.id,
                "key": hcls.key,
                "name": hcls.name,
                "color": hcls.color,
                "blue_carbon": hcls.blue_carbon,
                "pixel_count": cnt,
                "area_ha": area_ha,
                "share_of_valid_pct": share_pct,
                "confidence_mean_pct": mean_c,
                "confidence_median_pct": med_c,
            }
        )

    valid_conf_vals = conf_final[valid_inf]
    conf_summary = (
        {
            "mean_pct": round(float(np.mean(valid_conf_vals)), 2),
            "median_pct": round(float(np.median(valid_conf_vals)), 2),
            "p10_pct": round(float(np.percentile(valid_conf_vals, 10)), 2),
            "p90_pct": round(float(np.percentile(valid_conf_vals, 90)), 2),
            "pct_pixels_ge_70": round(float((valid_conf_vals >= 70.0).mean() * 100.0), 2),
            "pct_pixels_ge_90": round(float((valid_conf_vals >= 90.0).mean() * 100.0), 2),
        }
        if valid_conf_vals.size > 0
        else {}
    )

    gmw_expl_cmp: dict[str, Any] | None = None
    eval_summary: dict[str, Any] | None = None
    sample_summary: dict[str, Any] | None = None
    sample_geojson: dict[str, Any] | None = None
    disagree_tif: Path | None = None
    disagree_png: Path | None = None
    sample_geojson_path: Path | None = None
    sample_csv_path: Path | None = None

    if gmw_comparison is not None:
        gmw_expl_cmp = _compare_unet_with_gmw_exploratory(
            cls_10m=cls_final,
            grid_10m=bundle.grid_10m,
            gmw_cmp=gmw_comparison,
        )
        eval_out = run_model_evaluation_and_disagreement(
            cls_10m=cls_final,
            conf_10m=conf_final,
            grid_10m=bundle.grid_10m,
            gmw_comparison=gmw_comparison,
            derived_dir=derived_dir,
            checkpoint_sha256=checkpoint_sha256,
            checkpoint_config={
                "arch": ck.get("arch", "Unet"),
                "encoder": ck.get("encoder", "resnet34"),
                "version": ck.get("version"),
                "class_bias": class_bias,
                "tile": 256,
                "overlap": 64,
                "tta": True,
            },
        )
        eval_summary = eval_out.summary
        disagree_tif = eval_out.disagreement_tif_path
        disagree_png = eval_out.disagreement_png_path

        sample_out = generate_stratified_sample_plan(
            project_id=run_dir.parent.name,
            monitoring_run_id=run_dir.name,
            boundary_version=1,
            disagree_grid=eval_out.disagreement_grid,
            unet_30m_grid=eval_out.unet_30m_grid,
            conf_30m_grid=eval_out.conf_30m_grid,
            gmw_2025_grid=gmw_comparison.mask_2025_grid,
            grid_30m=gmw_comparison.grid_30m,
            out_dir=derived_dir,
        )
        sample_summary = sample_out.summary
        sample_geojson = sample_out.geojson_payload
        sample_geojson_path = sample_out.geojson_path
        sample_csv_path = sample_out.csv_path

    outputs = ModelInferenceOutputs(
        class_tif_path=class_tif,
        class_png_path=class_png,
        confidence_tif_path=conf_tif,
        confidence_png_path=conf_png,
        disagreement_tif_path=disagree_tif,
        disagreement_png_path=disagree_png,
        sample_plan_geojson_path=sample_geojson_path,
        sample_plan_csv_path=sample_csv_path,
    )

    model_info: dict[str, Any] = {
        "provenance_class": "MODEL_DERIVED",
        "status": "COMPLETED",
        "exploratory_status": "EXPLORATORY_RESEARCH_INFERENCE",
        "model_name": (ck.get("extra") or {}).get("name", "BlueCarbon-AI v2"),
        "arch": ck.get("arch", "Unet"),
        "encoder": ck.get("encoder", "resnet34"),
        "checkpoint_filename": model_path.name,
        "checkpoint_sha256": checkpoint_sha256,
        "checkpoint_version": ck.get("version"),
        "class_bias": class_bias,
        "epoch_tag": tag,
        "target_item_id": acquisition.sanitized.item_id,
        "target_acquired_at": (
            acquisition.sanitized.acquired_at.isoformat() if acquisition.sanitized.acquired_at else None
        ),
        "grid_crs": bundle.grid_10m.crs_str,
        "grid_resolution_m": bundle.grid_10m.resolution_m,
        "aoi_pixels_10m": aoi_px_cnt,
        "valid_predicted_pixels_10m": valid_px_cnt,
        "valid_predicted_area_ha": round(valid_px_cnt * px_ha_10m, 2),
        "ignored_pixels_10m": aoi_px_cnt - valid_px_cnt,
        "required_feature_count": len(ckpt_features),
        "required_features": ckpt_features,
        "missing_features": [],
        "priors_applied": {
            "center_lat_deg": round(center_lat, 5),
            "mangrove_lat_range": [-39.0, 32.5],
            "mangrove_possible_at_site": lat_mangrove_ok,
            "pixels_reassigned_by_lat_prior": int((cls != cls_after_prior).sum()),
        },
        "class_summary": class_summary,
        "confidence_summary": conf_summary,
        "overlay_coordinates": overlay_coords,
        "readiness_matrix": bundle.readiness_matrix,
        "feature_qc": bundle.feature_qc,
        "sources": bundle.sources_metadata,
        "gmw_exploratory_comparison": gmw_expl_cmp,
        "evaluation": eval_summary,
        "sampling_plan": sample_summary,
        "sampling_plan_geojson": sample_geojson,
        "limitations": MODEL_TRAINING_LIMITATIONS,
        "reason": (
            f"Completed exploratory U-Net (resnet34) 7-class habitat inference on {bundle.grid_10m.resolution_m}m "
            f"{bundle.grid_10m.crs_str} grid using 25 verified inputs ({valid_px_cnt:,} valid pixels, "
            f"{round(valid_px_cnt * px_ha_10m, 2)} ha)."
        ),
    }

    return "COMPLETED", model_info, bundle, outputs
