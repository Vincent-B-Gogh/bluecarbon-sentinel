"""Focused tests for deterministic explainable findings, investigation queue, and IPCC Tier 1 screening."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "src"))

from app.services.ecowatch.findings_service import build_findings_and_investigation_queue  # noqa: E402


def _sample_model_info() -> dict:
    return {
        "model_name": "BlueCarbon-AI v2",
        "checkpoint_sha256": "b486a9f010ef6a2431220a5e0fe053978aab265c7b127d614dbae28d5729ae69",
        "aoi_pixels_10m": 124718,
        "ignored_pixels_10m": 2952,
        "valid_predicted_area_ha": 1217.66,
        "class_summary": [
            {
                "id": 1,
                "key": "mangrove",
                "name": "Mangrove",
                "pixel_count": 1210,
                "area_ha": 12.1,
                "share_of_valid_pct": 0.99,
                "confidence_mean_pct": 78.15,
                "confidence_median_pct": 80.98,
            }
        ],
        "evaluation": {
            "local_field_validation_status": "LOCAL_FIELD_VALIDATION_UNAVAILABLE",
            "area_reconciliation": {
                "comparison_30m_grid": {
                    "gmw_reference_area_ha": 23.85,
                    "unet_mangrove_area_ha": 14.94,
                }
            },
            "binary_confusion_matrix": {
                "counts": {"false_negative_px": 151, "false_positive_px": 52},
                "areas_ha": {
                    "true_positive_ha": 10.26,
                    "false_positive_ha": 4.68,
                    "false_negative_ha": 13.59,
                    "true_negative_ha": 1209.33,
                },
                "metrics": {"iou": 0.3596, "dice_f1": 0.529},
            },
        },
    }


def test_findings_and_investigation_queue_are_deterministic():
    res = build_findings_and_investigation_queue(
        project_id="proj-1",
        run_id="ec96286d-2c0a-48f4-a953-e39be41c0c7f",
        boundary_version=1,
        t1_item_id="S2B_43QCU_20231230_0_L2A",
        t2_item_id="S2B_43QCU_20251229_0_L2A",
        t1_date="2023-12-30",
        t2_date="2025-12-29",
        latitude=16.5654,
        longitude=73.3691,
        model_info=_sample_model_info(),
    )
    assert res["findings_count"] == 5
    assert res["open_investigations_count"] >= 3
    categories = {f["category"] for f in res["findings"]}
    assert {"HABITAT_DISTRIBUTION", "DATA_QUALITY", "REFERENCE_AGREEMENT", "MODEL_DISAGREEMENT", "FIELD_VALIDATION"}.issubset(categories)

    # Queue must be ordered HIGH before MEDIUM
    priorities = [item["priority"] for item in res["investigation_queue"]]
    assert priorities[0] == "HIGH"
    assert sorted(priorities, key=lambda p: {"HIGH": 0, "MEDIUM": 1, "LOW": 2}[p]) == priorities

    # Ansure Creek has <8 cores within 300km -> MUST label IPCC fallback honestly
    cs = res["carbon_screening"]
    assert cs["status"] == "SCREENING_ONLY"
    assert cs["source_type"] == "ipcc"
    assert cs["is_site_measured"] is False
    assert cs["is_verified_removals"] is False
    assert cs["standing_stock_t_c"]["mode"] == round(12.1 * 471.0, 1)
