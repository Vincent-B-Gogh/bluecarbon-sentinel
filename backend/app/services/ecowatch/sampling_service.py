"""Deterministic stratified field-validation sampling plan generator (SAMPLE_TARGET only).

Proposed survey targets are NOT field observations and must never be used as ground truth in
model evaluation metrics.
"""

from __future__ import annotations

import csv
import io
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from pyproj import Transformer
from scipy.ndimage import binary_dilation

from app.core.security import utc_now
from app.services.ecowatch.evaluation_service import (
    DISAGREE_AGREEMENT_MANGROVE,
    DISAGREE_GMW_ONLY,
    DISAGREE_NON_MANGROVE,
    DISAGREE_UNET_ONLY,
)
from app.services.ecowatch.preprocessing_service import AnalysisGrid
from bluecarbon.schema import CLASSES

ID_TO_KEY: dict[int, str] = {c.id: c.key for c in CLASSES}

SAMPLE_CLASSIFICATION = "SAMPLE_TARGET"

STRATA_SPEC: tuple[dict[str, Any], ...] = (
    {
        "key": "AGREEMENT_MANGROVE",
        "label": "U-Net & GMW Mangrove Agreement",
        "target_count": 6,
        "priority": "HIGH",
        "rationale": "Confirm whether high-agreement mangrove pixels actually represent standing mangrove habitat.",
    },
    {
        "key": "UNET_MANGROVE_ONLY",
        "label": "U-Net-Only Mangrove Predictions",
        "target_count": 8,
        "priority": "CRITICAL",
        "rationale": "Investigate potential narrow fringes omitted by ~30 m GMW or model false positives.",
    },
    {
        "key": "GMW_MANGROVE_ONLY",
        "label": "GMW-Only Mapped Mangrove",
        "target_count": 8,
        "priority": "CRITICAL",
        "rationale": "Investigate potential model omissions, tidal-stage effects, or GMW commission errors.",
    },
    {
        "key": "MANGROVE_BOUNDARY",
        "label": "Mangrove / Non-Mangrove Ecotone Boundary",
        "target_count": 6,
        "priority": "HIGH",
        "rationale": "Verify edge accuracy along mixed intertidal transition zones within 1 pixel of mangrove.",
    },
    {
        "key": "NON_MANGROVE_CONTROL",
        "label": "Non-Mangrove Control Locations",
        "target_count": 6,
        "priority": "MEDIUM",
        "rationale": "Provide unbiased negative controls (upland, mudflat, aquaculture, water) to detect false negatives.",
    },
)


@dataclass(frozen=True)
class SamplingPlanResult:
    """Generated field-validation sample plan and persisted CSV/GeoJSON artifact paths."""

    geojson_path: Path
    csv_path: Path
    geojson_payload: dict[str, Any]
    summary: dict[str, Any]


def _pick_spaced_pixels(
    mask: np.ndarray,
    *,
    target_count: int,
    rng: np.random.Generator,
    transform: Any,
    existing_xy: list[tuple[float, float]],
    min_distance_m: float,
) -> list[tuple[int, int, float, float]]:
    """Deterministically select up to `target_count` pixel centers respecting `min_distance_m`."""
    ys, xs = np.nonzero(mask)
    if ys.size == 0 or target_count <= 0:
        return []
    order = rng.permutation(ys.size)
    picked: list[tuple[int, int, float, float]] = []
    min_dist_sq = min_distance_m * min_distance_m

    for idx in order:
        r = int(ys[idx])
        c = int(xs[idx])
        x_utm, y_utm = transform * (c + 0.5, r + 0.5)
        too_close = False
        for ex, ey in existing_xy:
            if (x_utm - ex) ** 2 + (y_utm - ey) ** 2 < min_dist_sq:
                too_close = True
                break
        if too_close:
            continue
        picked.append((r, c, float(x_utm), float(y_utm)))
        existing_xy.append((float(x_utm), float(y_utm)))
        if len(picked) >= target_count:
            break
    return picked


def generate_stratified_sample_plan(
    *,
    project_id: str,
    monitoring_run_id: str,
    boundary_version: int,
    disagree_grid: np.ndarray,
    unet_30m_grid: np.ndarray,
    conf_30m_grid: np.ndarray,
    gmw_2025_grid: np.ndarray,
    grid_30m: AnalysisGrid,
    out_dir: Path,
    seed: int = 202604,
    min_distance_m: float = 90.0,
    targets_override: dict[str, int] | None = None,
) -> SamplingPlanResult:
    """Create reproducible stratified field-survey target locations in GeoJSON and CSV formats."""
    rng = np.random.default_rng(seed)
    to_wgs = Transformer.from_crs(f"EPSG:{grid_30m.crs_epsg}", "EPSG:4326", always_xy=True)
    generated_at = utc_now().isoformat()

    valid_m = grid_30m.aoi_mask & (disagree_grid != 255)
    any_mng = valid_m & ((unet_30m_grid == 1) | (gmw_2025_grid == 1))
    # 1-pixel 8-neighbor ecotone boundary between mangrove and non-mangrove
    dilated = binary_dilation(any_mng, structure=np.ones((3, 3), dtype=bool))
    boundary_zone = valid_m & (dilated & ~any_mng)

    strata_masks: dict[str, np.ndarray] = {
        "AGREEMENT_MANGROVE": valid_m & (disagree_grid == DISAGREE_AGREEMENT_MANGROVE),
        "UNET_MANGROVE_ONLY": valid_m & (disagree_grid == DISAGREE_UNET_ONLY),
        "GMW_MANGROVE_ONLY": valid_m & (disagree_grid == DISAGREE_GMW_ONLY),
        "MANGROVE_BOUNDARY": boundary_zone,
        "NON_MANGROVE_CONTROL": valid_m & (disagree_grid == DISAGREE_NON_MANGROVE) & ~boundary_zone,
    }

    existing_xy: list[tuple[float, float]] = []
    features: list[dict[str, Any]] = []
    csv_rows: list[dict[str, Any]] = []
    stratum_counts: dict[str, dict[str, Any]] = {}
    sample_counter = 1

    for spec in STRATA_SPEC:
        key = spec["key"]
        mask = strata_masks[key]
        requested = int((targets_override or {}).get(key, spec["target_count"]))
        picked = _pick_spaced_pixels(
            mask,
            target_count=requested,
            rng=rng,
            transform=grid_30m.transform,
            existing_xy=existing_xy,
            min_distance_m=min_distance_m,
        )
        stratum_counts[key] = {
            "label": spec["label"],
            "eligible_pixels": int(mask.sum()),
            "requested_count": requested,
            "generated_count": len(picked),
            "priority": spec["priority"],
        }

        for r, c, x_utm, y_utm in picked:
            lon, lat = to_wgs.transform(x_utm, y_utm)
            pred_id = int(unet_30m_grid[r, c])
            pred_key = ID_TO_KEY.get(pred_id, "unknown")
            conf_val = conf_30m_grid[r, c]
            conf_out = round(float(conf_val), 2) if math.isfinite(float(conf_val)) else None
            gmw_val = int(gmw_2025_grid[r, c])
            gmw_label = "mangrove" if gmw_val == 1 else ("non_mangrove" if gmw_val == 0 else "nodata")
            sample_id = f"SMP-{key[:4]}-{sample_counter:03d}"
            sample_counter += 1

            props = {
                "sample_id": sample_id,
                "classification": SAMPLE_CLASSIFICATION,
                "project_id": project_id,
                "monitoring_run_id": monitoring_run_id,
                "boundary_version": boundary_version,
                "longitude": round(float(lon), 6),
                "latitude": round(float(lat), 6),
                "sampling_stratum": key,
                "unet_predicted_class": pred_key,
                "model_confidence_score_pct": conf_out,
                "gmw_reference_class": gmw_label,
                "source_resolution_m": grid_30m.resolution_m,
                "priority": spec["priority"],
                "rationale": spec["rationale"],
                "generated_at": generated_at,
                "seed": seed,
                "min_distance_m": min_distance_m,
            }
            features.append(
                {
                    "type": "Feature",
                    "geometry": {"type": "Point", "coordinates": [props["longitude"], props["latitude"]]},
                    "properties": props,
                }
            )
            csv_rows.append(props)

    geojson_payload = {
        "type": "FeatureCollection",
        "metadata": {
            "classification": SAMPLE_CLASSIFICATION,
            "notice": (
                "Proposed field-validation sampling locations only — NOT observed ground truth. "
                "Never feed SAMPLE_TARGET records into accuracy evaluation metrics."
            ),
            "project_id": project_id,
            "monitoring_run_id": monitoring_run_id,
            "boundary_version": boundary_version,
            "seed": seed,
            "min_distance_m": min_distance_m,
            "grid_crs": grid_30m.crs_str,
            "grid_resolution_m": grid_30m.resolution_m,
            "total_samples": len(features),
            "generated_at": generated_at,
        },
        "features": features,
    }

    out_dir.mkdir(parents=True, exist_ok=True)
    geojson_path = out_dir / "sample_plan.geojson"
    csv_path = out_dir / "sample_plan.csv"

    geojson_path.write_text(json.dumps(geojson_payload, indent=2), encoding="utf-8")

    buf = io.StringIO()
    fieldnames = [
        "sample_id",
        "classification",
        "project_id",
        "monitoring_run_id",
        "boundary_version",
        "latitude",
        "longitude",
        "sampling_stratum",
        "unet_predicted_class",
        "model_confidence_score_pct",
        "gmw_reference_class",
        "source_resolution_m",
        "priority",
        "rationale",
        "generated_at",
        "seed",
        "min_distance_m",
    ]
    writer = csv.DictWriter(buf, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(csv_rows)
    csv_path.write_text(buf.getvalue(), encoding="utf-8")

    summary = {
        "classification": SAMPLE_CLASSIFICATION,
        "seed": seed,
        "min_distance_m": min_distance_m,
        "grid_crs": grid_30m.crs_str,
        "grid_resolution_m": grid_30m.resolution_m,
        "total_samples": len(features),
        "strata": stratum_counts,
        "generated_at": generated_at,
    }

    return SamplingPlanResult(
        geojson_path=geojson_path,
        csv_path=csv_path,
        geojson_payload=geojson_payload,
        summary=summary,
    )
