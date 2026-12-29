"""Deterministic Explainable Environmental Findings, Investigation Queue, and IPCC Tier 1 screening."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from bluecarbon.carbon import soil_sources
from bluecarbon.config import CarbonCfg


def _format_ha(val: float | None) -> str:
    if val is None:
        return "0.00 ha"
    return f"{val:,.2f} ha"


def _compute_ipcc_tier1_screening(
    mangrove_area_ha: float | None,
    latitude: float | None,
    longitude: float | None,
) -> dict[str, Any]:
    """Return clearly labelled IPCC Tier 1 global-default soil-carbon screening if applicable.

    Never presents global defaults as site-measured carbon or verified net removals.
    """
    if mangrove_area_ha is None or mangrove_area_ha <= 0:
        return {
            "status": "UNAVAILABLE_NO_MANGROVE_AREA",
            "provenance_class": "DERIVED",
            "is_site_measured": False,
            "is_verified_removals": False,
            "note": "No mapped mangrove extent available for screening calculation.",
        }

    cfg = CarbonCfg()
    sources = soil_sources(cfg, latitude, longitude)
    mg = sources.get("mangrove")
    if not mg:
        return {
            "status": "UNAVAILABLE_NO_FACTORS",
            "provenance_class": "DERIVED",
            "is_site_measured": False,
            "is_verified_removals": False,
            "note": "No soil-carbon reference factors available.",
        }

    low_t_c_ha, mode_t_c_ha, high_t_c_ha = (float(x) for x in mg["soil"])
    source_kind = str(mg.get("source", "ipcc"))
    co2_factor = 44.0 / 12.0

    return {
        "status": "SCREENING_ONLY",
        "provenance_class": "DERIVED",
        "source_type": source_kind,
        "is_site_measured": source_kind == "measured",
        "is_verified_removals": False,
        "scope": "Top 1 m mangrove soil organic carbon standing stock screening (excludes biomass & net removals)",
        "input_mangrove_area_ha": round(float(mangrove_area_ha), 2),
        "area_basis": "Native 10 m inherited U-Net exploratory mangrove prediction",
        "factor_t_c_ha": {
            "low": round(low_t_c_ha, 2),
            "mode": round(mode_t_c_ha, 2),
            "high": round(high_t_c_ha, 2),
        },
        "standing_stock_t_c": {
            "low": round(mangrove_area_ha * low_t_c_ha, 1),
            "mode": round(mangrove_area_ha * mode_t_c_ha, 1),
            "high": round(mangrove_area_ha * high_t_c_ha, 1),
        },
        "standing_stock_t_co2e": {
            "low": round(mangrove_area_ha * low_t_c_ha * co2_factor, 1),
            "mode": round(mangrove_area_ha * mode_t_c_ha * co2_factor, 1),
            "high": round(mangrove_area_ha * high_t_c_ha * co2_factor, 1),
        },
        "methodology": "src/bluecarbon/carbon.py (IPCC 2013 Wetlands Supplement Tier 1 fallback)",
        "limitations": [
            "Fewer than 8 measured soil cores exist within 300 km of Ansure Creek; global IPCC Tier 1 defaults are used.",
            "Represents standing carbon stock screening only — NOT additional, baseline-adjusted, or verified net project removals.",
            "Does NOT support certified carbon-credit issuance.",
        ],
    }


def build_findings_and_investigation_queue(
    *,
    project_id: str,
    run_id: str,
    boundary_version: int,
    t1_item_id: str,
    t2_item_id: str,
    t1_date: str | None,
    t2_date: str | None,
    latitude: float | None,
    longitude: float | None,
    model_info: dict[str, Any] | None,
    reference_summary: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Deterministically generate explainable findings and a prioritized investigation queue."""
    mi = model_info or {}
    generated_at = datetime.now(timezone.utc).isoformat()
    findings: list[dict[str, Any]] = []
    queue: list[dict[str, Any]] = []

    class_summary: list[dict[str, Any]] = mi.get("class_summary") or []
    mangrove_entry = next((c for c in class_summary if c.get("key") == "mangrove"), None)
    mangrove_ha = float(mangrove_entry["area_ha"]) if mangrove_entry else None
    valid_ha = float(mi.get("valid_predicted_area_ha") or 0.0)
    aoi_px_10m = int(mi.get("aoi_pixels_10m") or 0)
    ignored_px_10m = int(mi.get("ignored_pixels_10m") or 0)
    ignored_ha = round(ignored_px_10m * 0.01, 2)
    aoi_ha_10m = round(aoi_px_10m * 0.01, 2)
    model_name = str(mi.get("model_name") or "BlueCarbon-AI v2")
    ckpt_sha = mi.get("checkpoint_sha256")
    obs_dates = [d for d in (t1_date, t2_date) if d]

    evaluation: dict[str, Any] = mi.get("evaluation") or {}
    cm: dict[str, Any] = evaluation.get("binary_confusion_matrix") or {}
    cm_areas: dict[str, Any] = cm.get("areas_ha") or {}
    cm_metrics: dict[str, Any] = cm.get("metrics") or {}
    area_rec: dict[str, Any] = evaluation.get("area_reconciliation") or {}
    comp_30m: dict[str, Any] = area_rec.get("comparison_30m_grid") or {}

    # Finding 1: Mapped mangrove distribution
    if mangrove_entry is not None and valid_ha > 0:
        share_pct = float(mangrove_entry.get("share_of_valid_pct") or 0.0)
        findings.append(
            {
                "id": f"{run_id[:8]}-F01-MANGROVE-EXTENT",
                "project_id": project_id,
                "monitoring_run_id": run_id,
                "category": "HABITAT_DISTRIBUTION",
                "severity": "INFO",
                "title": "Inherited model mangrove classification",
                "summary": (
                    f"The inherited {model_name} model classified {_format_ha(mangrove_ha)} "
                    f"as mangrove ({share_pct:.2f}% of {_format_ha(valid_ha)} valid predicted area) "
                    f"within boundary v{boundary_version}."
                ),
                "affected_area_ha": round(mangrove_ha or 0.0, 2),
                "supporting_metric": f"{mangrove_entry.get('pixel_count', 0)} px @ 10 m ({share_pct:.2f}% valid)",
                "observation_dates": obs_dates,
                "source_datasets": [t1_item_id, t2_item_id, "Sentinel-1 RTC", "NASADEM", "Murray tidal"],
                "model_provenance": f"{model_name} (SHA-256: {str(ckpt_sha)[:12]}...)" if ckpt_sha else model_name,
                "reference_dataset": None,
                "methodology": "Native 10 m U-Net (resnet34) 25-feature exploratory inference (predict_array).",
                "uncertainty": (
                    f"Relative softmax confidence mean {mangrove_entry.get('confidence_mean_pct')}% "
                    f"(median {mangrove_entry.get('confidence_median_pct')}%). Not calibrated probability."
                ),
                "alternative_explanations": [
                    "Model was trained on GMW v3 ∩ WorldCover outside Ansure Creek.",
                    "Dense terrestrial coastal shrubs can resemble sparse mangrove canopy spectrally.",
                ],
                "suggested_action": "Validate predicted mangrove polygons against independent field visits before reporting extent.",
                "artifact_refs": ["derived/model_habitat_class.tif", "derived/model_confidence.tif"],
            }
        )

    # Finding 2: Data-quality / excluded pixels
    if ignored_px_10m > 0:
        excl_pct = (ignored_px_10m / aoi_px_10m * 100.0) if aoi_px_10m > 0 else 0.0
        findings.append(
            {
                "id": f"{run_id[:8]}-F02-NODATA-COVERAGE",
                "project_id": project_id,
                "monitoring_run_id": run_id,
                "category": "DATA_QUALITY",
                "severity": "MEDIUM" if excl_pct >= 5.0 else "INFO",
                "title": "Excluded or unmodelled AOI pixels",
                "summary": (
                    f"{_format_ha(ignored_ha)} ({excl_pct:.2f}% of {_format_ha(aoi_ha_10m)} 10 m AOI) "
                    f"could not be classified due to masked or unavailable input pixels."
                ),
                "affected_area_ha": ignored_ha,
                "supporting_metric": f"{ignored_px_10m} / {aoi_px_10m} px excluded ({excl_pct:.2f}%)",
                "observation_dates": obs_dates,
                "source_datasets": [t1_item_id, t2_item_id],
                "model_provenance": model_name,
                "reference_dataset": None,
                "methodology": "Strict SCL quality masking ({4, 5, 6}) and nodata propagation across 25 features.",
                "uncertainty": "Excluded pixels may contain intertidal or cloud-edge mangrove canopy.",
                "alternative_explanations": [
                    "Cloud shadows, terrain shadows, or coastal nodata boundaries along the polygon edge.",
                    "Incomplete clear-water composite coverage on tidally flooded cells.",
                ],
                "suggested_action": "Inspect valid-mask raster overlay and consider additional dry-season acquisitions.",
                "artifact_refs": ["derived/model_habitat_class.tif"],
            }
        )
        if excl_pct >= 5.0:
            queue.append(
                {
                    "id": f"{run_id[:8]}-IQ-NODATA",
                    "priority": "MEDIUM",
                    "trigger": "LOW_VALID_COVERAGE",
                    "title": "Review excluded / nodata coastal edge pixels",
                    "affected_area_ha": ignored_ha,
                    "supporting_evidence": f"{excl_pct:.2f}% of 10 m AOI excluded",
                    "recommended_action": "Check cloud/shadow masks and acquire complementary dry-season scenes.",
                    "review_status": "OPEN",
                    "location": {"lat": latitude, "lon": longitude},
                }
            )

    # Finding 3 & 4: GMW v4.1.12 reference comparison & disagreement
    if cm_areas:
        gmw_ha = float(comp_30m.get("gmw_reference_area_ha") or 0.0)
        unet_30m_ha = float(comp_30m.get("unet_mangrove_area_ha") or 0.0)
        tp_ha = float(cm_areas.get("true_positive_ha") or 0.0)
        fp_ha = float(cm_areas.get("false_positive_ha") or 0.0)
        fn_ha = float(cm_areas.get("false_negative_ha") or 0.0)
        iou = cm_metrics.get("iou")
        f1 = cm_metrics.get("dice_f1")

        findings.append(
            {
                "id": f"{run_id[:8]}-F03-GMW-COMPARISON",
                "project_id": project_id,
                "monitoring_run_id": run_id,
                "category": "REFERENCE_AGREEMENT",
                "severity": "MEDIUM",
                "title": "Exploratory agreement with Global Mangrove Watch v4.1.12",
                "summary": (
                    f"On the 30 m comparison grid, Global Mangrove Watch mapped {_format_ha(gmw_ha)} "
                    f"while the inherited model (mode-aggregated) mapped {_format_ha(unet_30m_ha)}. "
                    f"Agreement overlap is {_format_ha(tp_ha)} (IoU: {iou}, Dice/F1: {f1})."
                ),
                "affected_area_ha": round(gmw_ha, 2),
                "supporting_metric": f"IoU={iou} · Dice/F1={f1} · TP={tp_ha:.2f} ha",
                "observation_dates": obs_dates,
                "source_datasets": [t2_item_id],
                "model_provenance": model_name,
                "reference_dataset": "Global Mangrove Watch v4.1.12 (2025, ~30 m, CC-BY-4.0)",
                "methodology": "3x3 Resampling.mode aggregation of 10 m prediction intersected with GMW 30 m mask.",
                "uncertainty": "GMW is an external remote-sensing product (~30 m), NOT local ground truth.",
                "alternative_explanations": [
                    "Mixed 30 m boundary pixels amplify discrepancy along narrow tidal creeks.",
                    "Temporal and seasonal differences between GMW 2025 annual composite and single-date T2 scene.",
                ],
                "suggested_action": "Prioritize field visits in GMW-only and U-Net-only disagreement strata.",
                "artifact_refs": ["derived/model_disagreement_30m.tif", "derived/sample_plan.geojson"],
            }
        )

        if fn_ha > 0:
            findings.append(
                {
                    "id": f"{run_id[:8]}-F04-GMW-ONLY",
                    "project_id": project_id,
                    "monitoring_run_id": run_id,
                    "category": "MODEL_DISAGREEMENT",
                    "severity": "HIGH" if fn_ha >= 5.0 else "MEDIUM",
                    "title": "Reference-only mangrove areas (GMW only)",
                    "summary": (
                        f"{_format_ha(fn_ha)} were mapped as mangrove by Global Mangrove Watch "
                        f"but NOT by the inherited U-Net model. These locations are high-priority "
                        f"candidates for independent field verification."
                    ),
                    "affected_area_ha": round(fn_ha, 2),
                    "supporting_metric": f"GMW_MANGROVE_ONLY = {fn_ha:.2f} ha ({cm.get('counts', {}).get('false_negative_px', 0)} px @ 30 m)",
                    "observation_dates": obs_dates,
                    "source_datasets": [t2_item_id],
                    "model_provenance": model_name,
                    "reference_dataset": "Global Mangrove Watch v4.1.12 (2025)",
                    "methodology": "Binary disagreement mask (GMW=1, U-Net=0) on common 30 m valid grid.",
                    "uncertainty": "Cannot distinguish model omission error from GMW commission error without field evidence.",
                    "alternative_explanations": [
                        "Narrow creek-side fringes omitted at 10 m or shifted by tidal state.",
                        "Non-mangrove riparian vegetation or aquaculture bunds included in 30 m GMW product.",
                    ],
                    "suggested_action": "Dispatch FieldTrace survey using GMW_MANGROVE_ONLY targets from sample_plan.geojson.",
                    "artifact_refs": ["derived/model_disagreement_30m.tif", "derived/sample_plan.geojson"],
                }
            )
            queue.append(
                {
                    "id": f"{run_id[:8]}-IQ-GMW-ONLY",
                    "priority": "HIGH" if fn_ha >= 5.0 else "MEDIUM",
                    "trigger": "REFERENCE_ONLY_DISAGREEMENT",
                    "title": "Investigate GMW-only mangrove areas",
                    "affected_area_ha": round(fn_ha, 2),
                    "supporting_evidence": f"GMW=1, U-Net=0 ({fn_ha:.2f} ha @ 30 m)",
                    "recommended_action": "Conduct FieldTrace visit to confirm presence/absence of mangrove canopy.",
                    "review_status": "OPEN",
                    "location": {"lat": latitude, "lon": longitude},
                }
            )

        if fp_ha > 0:
            queue.append(
                {
                    "id": f"{run_id[:8]}-IQ-UNET-ONLY",
                    "priority": "MEDIUM",
                    "trigger": "MODEL_ONLY_DISAGREEMENT",
                    "title": "Investigate U-Net-only mangrove predictions",
                    "affected_area_ha": round(fp_ha, 2),
                    "supporting_evidence": f"U-Net=1, GMW=0 ({fp_ha:.2f} ha @ 30 m)",
                    "recommended_action": "Verify whether newly mapped fringe patches are mangrove or coastal shrubs.",
                    "review_status": "OPEN",
                    "location": {"lat": latitude, "lon": longitude},
                }
            )

    # Finding 5: Local field-validation gap (always explicit when unavailable)
    local_status = str(evaluation.get("local_field_validation_status") or "LOCAL_FIELD_VALIDATION_UNAVAILABLE")
    if local_status != "AVAILABLE":
        findings.append(
            {
                "id": f"{run_id[:8]}-F05-FIELD-GAP",
                "project_id": project_id,
                "monitoring_run_id": run_id,
                "category": "FIELD_VALIDATION",
                "severity": "HIGH",
                "title": "Independent local field validation unavailable",
                "summary": (
                    "No independently reviewed local field observations are linked to this monitoring run. "
                    "Model outputs and GMW agreement metrics must NOT be cited as verified local accuracy."
                ),
                "affected_area_ha": round(valid_ha, 2),
                "supporting_metric": local_status,
                "observation_dates": obs_dates,
                "source_datasets": [],
                "model_provenance": model_name,
                "reference_dataset": None,
                "methodology": "FieldTrace eligibility check requiring reviewed FIELD_VISIT observations.",
                "uncertainty": "Site-level commission and omission errors remain unquantified.",
                "alternative_explanations": [],
                "suggested_action": "Collect stratified field observations using derived/sample_plan.geojson and complete independent review.",
                "artifact_refs": ["derived/sample_plan.geojson", "derived/sample_plan.csv"],
            }
        )
        queue.append(
            {
                "id": f"{run_id[:8]}-IQ-FIELD-GAP",
                "priority": "HIGH",
                "trigger": "MISSING_FIELD_VALIDATION",
                "title": "Collect independent field-validation observations",
                "affected_area_ha": round(mangrove_ha or 0.0, 2),
                "supporting_evidence": local_status,
                "recommended_action": "Execute stratified survey from sample_plan.geojson in FieldTrace.",
                "review_status": "OPEN",
                "location": {"lat": latitude, "lon": longitude},
            }
        )

    # Sort investigation queue deterministically by priority rank then affected area desc
    priority_rank = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    queue.sort(key=lambda item: (priority_rank.get(item["priority"], 3), -float(item["affected_area_ha"] or 0.0)))

    carbon_screening = _compute_ipcc_tier1_screening(mangrove_ha, latitude, longitude)

    return {
        "project_id": project_id,
        "monitoring_run_id": run_id,
        "generated_at": generated_at,
        "provenance_class": "DERIVED",
        "priority_rule": "HIGH: missing independent field validation or GMW-only disagreement >= 5 ha; MEDIUM: remaining disagreements or excluded pixels >= 5%.",
        "findings_count": len(findings),
        "open_investigations_count": len(queue),
        "findings": findings,
        "investigation_queue": queue,
        "carbon_screening": carbon_screening,
        "reference_summary": reference_summary,
    }
