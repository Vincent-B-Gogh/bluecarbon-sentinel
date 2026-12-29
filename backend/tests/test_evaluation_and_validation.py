"""Focused tests for V1.3 model evaluation, disagreement clustering, stratified sampling, and field-reference imports."""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from rasterio.transform import from_origin

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.main import create_app
from app.services.ecowatch.evaluation_service import (
    DISAGREE_AGREEMENT_MANGROVE,
    DISAGREE_GMW_ONLY,
    DISAGREE_INVALID,
    DISAGREE_NON_MANGROVE,
    DISAGREE_UNET_ONLY,
    compute_binary_confusion_metrics,
    run_model_evaluation_and_disagreement,
)
from app.services.ecowatch.preprocessing_service import AnalysisGrid
from app.services.ecowatch.reference_service import AlignedGmwComparison, GmwAnnualSource
from app.services.ecowatch.sampling_service import (
    SAMPLE_CLASSIFICATION,
    generate_stratified_sample_plan,
)

ANSURE_MINI_AOI = {
    "type": "Polygon",
    "coordinates": [
        [
            [73.362, 16.564],
            [73.406, 16.564],
            [73.406, 16.588],
            [73.362, 16.588],
            [73.362, 16.564],
        ]
    ],
}


def test_binary_confusion_matrix_reconciliation_and_imbalance_warning():
    valid = np.ones((4, 5), dtype=bool)
    valid[3, 4] = False  # 19 valid px
    unet = np.zeros((4, 5), dtype=bool)
    ref = np.zeros((4, 5), dtype=bool)

    # TP = 2, FP = 1, FN = 2, TN = 14 -> total = 19
    unet[0, 0:2] = True
    ref[0, 0:2] = True
    unet[0, 2] = True
    ref[1, 0:2] = True
    unet[3, 4] = True  # masked invalid — must be ignored!

    res = compute_binary_confusion_metrics(
        unet_positive=unet,
        reference_positive=ref,
        valid_mask=valid,
        pixel_area_ha=0.09,
    )
    assert res["is_ground_truth_accuracy"] is False
    assert res["reconciled"] is True
    assert res["valid_pixel_count"] == 19
    c = res["counts"]
    assert (c["true_positive_px"], c["false_positive_px"], c["false_negative_px"], c["true_negative_px"]) == (2, 1, 2, 14)
    assert res["metrics"]["iou"] == pytest.approx(2 / 5, abs=1e-4)
    assert res["metrics"]["dice_f1"] == pytest.approx(4 / 7, abs=1e-4)
    assert res["metrics"]["reference_positive_precision"] == pytest.approx(2 / 3, abs=1e-4)
    assert res["metrics"]["reference_positive_recall"] == pytest.approx(2 / 4, abs=1e-4)
    assert res["metrics"]["specificity"] == pytest.approx(14 / 15, abs=1e-4)
    assert res["metrics"]["balanced_accuracy"] == pytest.approx(0.5 * (0.5 + 14 / 15), abs=1e-4)
    assert res["metrics"]["overall_pixel_agreement"] == pytest.approx(16 / 19, abs=1e-4)
    assert "overall pixel agreement" in res["class_imbalance"]["warning"].lower()


def test_evaluation_native_vs_30m_disagreement_clusters_and_reproducible_sampling(tmp_path: Path):
    # Build 30m grid (6x6) and matching 10m grid (18x18) over the exact same UTM origin
    ox, oy = 325000.0, 1835000.0
    grid_30m = AnalysisGrid(
        crs_epsg=32643,
        crs_str="EPSG:32643",
        resolution_m=30,
        width=6,
        height=6,
        transform=from_origin(ox, oy, 30, 30),
        aoi_mask=np.ones((6, 6), dtype=bool),
    )
    grid_10m = AnalysisGrid(
        crs_epsg=32643,
        crs_str="EPSG:32643",
        resolution_m=10,
        width=18,
        height=18,
        transform=from_origin(ox, oy, 10, 10),
        aoi_mask=np.ones((18, 18), dtype=bool),
    )

    cls_10m = np.full((18, 18), 5, dtype=np.uint8)  # other_land
    conf_10m = np.full((18, 18), 92.0, dtype=np.float32)

    # Agreement mangrove cluster at 30m rows 0..1, cols 0..1 (10m rows 0..5, cols 0..5)
    cls_10m[0:6, 0:6] = 1
    conf_10m[0:6, 0:6] = 81.0
    # U-Net only cluster at 30m rows 0..1, cols 4..5
    cls_10m[0:6, 12:18] = 1
    conf_10m[0:6, 12:18] = 64.0
    # Single sub-pixel 10m mangrove strip inside a mostly other_land 30m block (shows mode-aggregation shift!)
    cls_10m[15, 0:3] = 1

    gmw_2025 = np.zeros((6, 6), dtype=np.uint8)
    gmw_2025[0:2, 0:2] = 1  # agreement mangrove
    gmw_2025[4:6, 4:6] = 1  # GMW only cluster
    gmw_2025[3, 3] = 255  # nodata pixel inside AOI

    gmw_src = GmwAnnualSource(
        year=2025,
        status="AVAILABLE",
        clipped_raster_path=None,
        clipped_vector_path=None,
        source_file_identifier="synthetic",
        source_checksum_sha256="0" * 64,
        geodesic_vector_area_ha=None,
        retrieved_at=datetime(2026, 12, 23, tzinfo=timezone.utc),
        processing_operations=[],
        warnings=[],
    )
    gmw_cmp = AlignedGmwComparison(
        grid_30m=grid_30m,
        source_t1=gmw_src,
        source_t2=gmw_src,
        mask_2023_grid=gmw_2025.copy(),
        mask_2025_grid=gmw_2025,
        transition_grid=np.zeros((6, 6), dtype=np.uint8),
        layer_paths={},
        summary={},
        reference_records=[],
    )

    eval_out = run_model_evaluation_and_disagreement(
        cls_10m=cls_10m,
        conf_10m=conf_10m,
        grid_10m=grid_10m,
        gmw_comparison=gmw_cmp,
        derived_dir=tmp_path / "eval",
        checkpoint_sha256="a" * 64,
    )
    ar = eval_out.summary["area_reconciliation"]
    # Native 10m has 36 + 36 + 3 = 75 px (0.75 ha); 30m mode grid drops the 3/9 sub-pixel strip -> 8 px (0.72 ha)
    assert ar["native_10m_grid"]["mangrove_area_ha"] == pytest.approx(0.75, abs=1e-4)
    assert ar["comparison_30m_grid"]["unet_mangrove_area_ha"] == pytest.approx(0.72, abs=1e-4)
    assert eval_out.summary["binary_confusion_matrix"]["reconciled"] is True
    assert eval_out.summary["local_field_validation_status"] == "LOCAL_FIELD_VALIDATION_UNAVAILABLE"
    assert eval_out.disagreement_tif_path.exists()
    assert eval_out.disagreement_png_path.exists()

    cats = eval_out.summary["spatial_disagreement"]["categories"]
    assert cats["AGREEMENT_MANGROVE"]["pixel_count"] == 4
    assert cats["UNET_MANGROVE_ONLY"]["pixel_count"] == 4
    assert cats["GMW_MANGROVE_ONLY"]["pixel_count"] == 4
    assert cats["INVALID_OR_UNOBSERVED"]["pixel_count"] == 1
    assert set(np.unique(eval_out.disagreement_grid).tolist()) <= {
        DISAGREE_NON_MANGROVE,
        DISAGREE_AGREEMENT_MANGROVE,
        DISAGREE_UNET_ONLY,
        DISAGREE_GMW_ONLY,
        DISAGREE_INVALID,
    }
    assert eval_out.summary["spatial_disagreement"]["cluster_count"] == 3
    assert "UNCALIBRATED" in eval_out.summary["confidence_analysis"]["score_semantics"]
    assert len(eval_out.summary["confidence_analysis"]["mangrove_threshold_sensitivity_30m"]) == 5

    # Reproducible stratified sample generation with min distance enforcement & nodata exclusion
    plan_a = generate_stratified_sample_plan(
        project_id="proj-1",
        monitoring_run_id="run-1",
        boundary_version=1,
        disagree_grid=eval_out.disagreement_grid,
        unet_30m_grid=eval_out.unet_30m_grid,
        conf_30m_grid=eval_out.conf_30m_grid,
        gmw_2025_grid=gmw_2025,
        grid_30m=grid_30m,
        out_dir=tmp_path / "smp_a",
        seed=42,
        min_distance_m=30.0,
        targets_override={k: 2 for k in (
            "AGREEMENT_MANGROVE",
            "UNET_MANGROVE_ONLY",
            "GMW_MANGROVE_ONLY",
            "MANGROVE_BOUNDARY",
            "NON_MANGROVE_CONTROL",
        )},
    )
    plan_b = generate_stratified_sample_plan(
        project_id="proj-1",
        monitoring_run_id="run-1",
        boundary_version=1,
        disagree_grid=eval_out.disagreement_grid,
        unet_30m_grid=eval_out.unet_30m_grid,
        conf_30m_grid=eval_out.conf_30m_grid,
        gmw_2025_grid=gmw_2025,
        grid_30m=grid_30m,
        out_dir=tmp_path / "smp_b",
        seed=42,
        min_distance_m=30.0,
        targets_override={k: 2 for k in (
            "AGREEMENT_MANGROVE",
            "UNET_MANGROVE_ONLY",
            "GMW_MANGROVE_ONLY",
            "MANGROVE_BOUNDARY",
            "NON_MANGROVE_CONTROL",
        )},
    )
    assert plan_a.geojson_path.exists()
    assert plan_a.csv_path.exists()
    assert plan_a.geojson_payload["metadata"]["classification"] == SAMPLE_CLASSIFICATION
    coords_a = [f["geometry"]["coordinates"] for f in plan_a.geojson_payload["features"]]
    coords_b = [f["geometry"]["coordinates"] for f in plan_b.geojson_payload["features"]]
    assert coords_a == coords_b  # exact determinism for identical seed!
    assert len(coords_a) > 0
    for f in plan_a.geojson_payload["features"]:
        assert f["properties"]["classification"] == "SAMPLE_TARGET"
        assert f["properties"]["gmw_reference_class"] != "nodata"


def test_field_reference_import_validation_review_and_rbac(tmp_path: Path, db_session_factory):
    settings = Settings(
        bcs_env="test",
        bcs_database_url=f"sqlite:///{(tmp_path / 'fref.db').as_posix()}",
        bcs_storage_dir=str(tmp_path / "storage"),
    )
    app = create_app(settings)

    def override_db():
        s = db_session_factory()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_settings] = lambda: settings

    with TestClient(app) as client:
        # Owner creates project & boundary
        client.post(
            "/api/v1/auth/register",
            json={"email": "owner@fref.org", "full_name": "Owner", "password": "StrongPassword123"},
        )
        client.post("/api/v1/auth/login", json={"email": "owner@fref.org", "password": "StrongPassword123"})
        pid = client.post("/api/v1/projects", json={"name": "Field Ref Project"}).json()["id"]
        assert client.post(f"/api/v1/projects/{pid}/boundary", json=ANSURE_MINI_AOI).status_code == 201

        # Empty state reports LOCAL_FIELD_VALIDATION_UNAVAILABLE
        elig0 = client.get(f"/api/v1/projects/{pid}/field-references/eligibility").json()
        assert elig0["status"] == "LOCAL_FIELD_VALIDATION_UNAVAILABLE"
        assert elig0["eligible_for_formal_validation"] is False

        # Import mixed CSV: 1 valid FIELD_VISIT_GROUND, 1 invalid SAMPLE_TARGET, 1 missing observer
        csv_body = (
            b"observation_id,observation_date,latitude,longitude,observed_habitat_class,observation_method,observer_or_source,positional_accuracy_m,classification\n"
            b"OBS-001,2025-12-29,16.575,73.380,mangrove,FIELD_VISIT_GROUND,Team Alpha,4.5,\n"
            b"OBS-002,2025-12-29,16.576,73.381,mangrove,FIELD_VISIT_GROUND,Team Alpha,5.0,SAMPLE_TARGET\n"
            b"OBS-003,2025-12-29,16.577,73.382,water,DESK_INTERPRETATION_HIGH_RES,,3.0,\n"
        )

        imp = client.post(
            f"/api/v1/projects/{pid}/field-references/import",
            data={"source_format": "csv"},
            files={"file": ("field.csv", csv_body, "text/csv")},
        )
        assert imp.status_code == 201
        ib = imp.json()
        assert ib["imported_count"] == 1
        assert ib["rejected_count"] == 2
        obs = ib["observations"][0]
        assert obs["provenance_class"] == "FIELD_REFERENCE"
        assert obs["review_status"] == "UNREVIEWED"
        assert math.isclose(obs["positional_accuracy_m"], 4.5)

        # GeoJSON import rejects non-Point geometries cleanly
        gj = json.dumps(
            {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "geometry": ANSURE_MINI_AOI,
                        "properties": {"observation_id": "OBS-POLY"},
                    }
                ],
            }
        ).encode("utf-8")
        gj_res = client.post(
            f"/api/v1/projects/{pid}/field-references/import",
            data={"source_format": "geojson"},
            files={"file": ("bad.geojson", gj, "application/geo+json")},
        )
        assert gj_res.status_code == 201
        assert gj_res.json()["imported_count"] == 0
        assert gj_res.json()["rejected_count"] == 1

        # Eligibility sees UNREVIEWED record -> FIELD_REFERENCES_PENDING_REVIEW
        elig1 = client.get(f"/api/v1/projects/{pid}/field-references/eligibility").json()
        assert elig1["status"] == "FIELD_REFERENCES_PENDING_REVIEW"

        # Owner cannot self-approve their own submission (self-approval prevention)
        self_rev = client.patch(
            f"/api/v1/projects/{pid}/field-references/{obs['id']}/review",
            json={"review_status": "ACCEPTED", "review_notes": "Trying self-approval."},
        )
        assert self_rev.status_code == 403

        # Add a second REVIEWER user to accept OBS-001 legitimately
        client.post("/api/v1/auth/logout")
        client.post(
            "/api/v1/auth/register",
            json={"email": "reviewer@fref.org", "full_name": "Reviewer", "password": "StrongPassword123"},
        )
        client.post("/api/v1/auth/login", json={"email": "reviewer@fref.org", "password": "StrongPassword123"})
        reviewer_id = client.get("/api/v1/auth/me").json()["id"]
        client.post("/api/v1/auth/logout")
        client.post("/api/v1/auth/login", json={"email": "owner@fref.org", "password": "StrongPassword123"})
        add_m = client.post(
            f"/api/v1/projects/{pid}/members",
            json={"email": "reviewer@fref.org", "role": "REVIEWER"},
        )
        assert add_m.status_code in (200, 201), add_m.text
        assert reviewer_id

        # Create a manual observation with optional linked sample_id and unknown accuracy (null)
        manual_res = client.post(
            f"/api/v1/projects/{pid}/field-references",
            json={
                "observation_id": "OBS-MAN-01",
                "observation_date": "2025-12-28",
                "latitude": 16.576,
                "longitude": 73.381,
                "observed_habitat_class": "mangrove",
                "observation_method": "FIELD_VISIT",
                "observer_or_source": "Field Team B",
                "positional_accuracy_m": None,
                "sample_id": "SMP-AGRE-001",
            },
        )
        assert manual_res.status_code == 201
        man_obs = manual_res.json()
        assert man_obs["review_status"] == "UNREVIEWED"
        assert man_obs["positional_accuracy_m"] is None

        # Duplicate manual observation rejected (409)
        assert (
            client.post(
                f"/api/v1/projects/{pid}/field-references",
                json={
                    "observation_id": "OBS-MAN-01",
                    "observation_date": "2025-12-28",
                    "latitude": 16.576,
                    "longitude": 73.381,
                    "observed_habitat_class": "mangrove",
                    "observation_method": "FIELD_VISIT",
                    "observer_or_source": "Field Team B",
                },
            ).status_code
            == 409
        )

        # Reviewer logs in and accepts OBS-001 and OBS-MAN-01
        client.post("/api/v1/auth/logout")
        client.post("/api/v1/auth/login", json={"email": "reviewer@fref.org", "password": "StrongPassword123"})
        rev = client.patch(
            f"/api/v1/projects/{pid}/field-references/{obs['id']}/review",
            json={"review_status": "REVIEWED_ELIGIBLE", "review_notes": "GPS accuracy verified."},
        )
        assert rev.status_code == 200
        assert rev.json()["review_status"] == "REVIEWED_ELIGIBLE"
        rev2 = client.patch(
            f"/api/v1/projects/{pid}/field-references/{man_obs['id']}/review",
            json={"review_status": "ACCEPTED", "review_notes": "Accepted for exploratory comparison."},
        )
        assert rev2.status_code == 200
        assert rev2.json()["review_status"] == "ACCEPTED"

        elig2 = client.get(f"/api/v1/projects/{pid}/field-references/eligibility").json()
        assert elig2["status"] == "EXPLORATORY_FIELD_REFERENCES_AVAILABLE"
        assert elig2["reviewed_eligible_count"] == 2
        assert elig2["eligible_for_formal_validation"] is False

        # Test field-reference raster evaluation against a completed synthetic MonitoringRun
        import rasterio
        from sqlalchemy import select

        from app.models.boundary import ProjectBoundary
        from app.models.monitoring_run import MonitoringRun

        run_dir = tmp_path / "storage" / "ecowatch" / pid / "run-fref-eval"
        der_dir = run_dir / "derived"
        der_dir.mkdir(parents=True, exist_ok=True)
        # 10m raster covering ANSURE_MINI_AOI with class 1 (mangrove) everywhere except western corner nodata
        tr10 = from_origin(324000.0, 1836000.0, 10, 10)
        cls_arr = np.full((450, 700), 1, dtype=np.uint8)
        with rasterio.open(
            der_dir / "model_habitat_class.tif",
            "w",
            driver="GTiff",
            height=450,
            width=700,
            count=1,
            dtype="uint8",
            crs="EPSG:32643",
            transform=tr10,
            nodata=255,
        ) as dst:
            dst.write(cls_arr, 1)

        with db_session_factory() as s:
            bnd = s.scalar(select(ProjectBoundary).where(ProjectBoundary.project_id == pid))
            owner_id = s.scalar(select(ProjectBoundary.created_by).where(ProjectBoundary.project_id == pid))
            mrun = MonitoringRun(
                id="run-fref-eval",
                project_id=pid,
                boundary_id=bnd.id,
                boundary_version=bnd.version,
                created_by=owner_id,
                status="COMPLETED",
                provider="synthetic",
                stac_collection="sentinel-2-l2a",
                t1_item_id="t1",
                t2_item_id="t2",
                t2_acquired_at=datetime(2025, 12, 29, tzinfo=timezone.utc),
                output_resolution_m=10,
                cloud_mask_method="SCL",
                model_status="COMPLETED",
                run_relpath=f"ecowatch/{pid}/run-fref-eval",
            )
            s.add(mrun)
            s.commit()

        ev = client.post(f"/api/v1/projects/{pid}/field-references/evaluate?run_id=run-fref-eval")
        assert ev.status_code == 200, ev.text
        ev_body = ev.json()
        assert ev_body["status"] == "EXPLORATORY_FIELD_EVALUATION_COMPLETED"
        assert ev_body["eligible_field_visit_count"] == 2
        assert ev_body["field_visit_confusion_matrix"]["true_positive"] == 2
        assert ev_body["field_visit_confusion_matrix"]["sufficient_for_formal_accuracy"] is False
        assert any("unknown positional_accuracy_m" in w for w in ev_body["warnings"])

        # Outsider is forbidden from accessing private project field references (RBAC)
        client.post("/api/v1/auth/logout")
        client.post(
            "/api/v1/auth/register",
            json={"email": "outsider@fref.org", "full_name": "Outsider", "password": "StrongPassword123"},
        )
        client.post("/api/v1/auth/login", json={"email": "outsider@fref.org", "password": "StrongPassword123"})
        assert client.get(f"/api/v1/projects/{pid}/field-references").status_code == 403
