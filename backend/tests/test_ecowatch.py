"""EcoWatch backend tests: STAC parsing, preprocessing, NDVI/NDMI, temporal change, RBAC, and manifest integrity."""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest
import rasterio
from fastapi.testclient import TestClient
from rasterio.transform import from_origin

from app.api.v1.ecowatch import get_gmw_provider_dep, get_stac_provider_dep
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.main import create_app
from app.services.ecowatch.acquisition_service import sha256_file
from app.services.ecowatch.reference_service import (
    GmwAnnualSource,
    _rasterize_geometries_to_gmw_grid,
    align_and_compare_gmw_years,
)
from app.services.ecowatch.stac_service import (
    SUPPORTED_COLLECTION,
    InternalAcquisition,
    parse_stac_item,
)
from tests.conftest import make_client

ANSURE_AOI = {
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


def _write_synthetic_s2_assets(folder: Path, tag: str, veg_nir_dn: int, cloud_slice: bool = False) -> dict[str, Path]:
    """Create tiny synthetic UTM 43N rasters covering Ansure Creek AOI (10 m optical, 20 m SWIR/SCL)."""
    folder.mkdir(parents=True, exist_ok=True)
    # Bounding box in EPSG:32643 covering [73.362, 16.564, 73.406, 16.588] completely
    origin_x, top_y = 324000.0, 1836000.0

    # 10m grid: 450 rows x 700 cols (4500 m x 7000 m)
    h10, w10 = 450, 700
    tr10 = from_origin(origin_x, top_y, 10, 10)
    # 20m grid: 225 rows x 350 cols
    h20, w20 = 225, 350
    tr20 = from_origin(origin_x, top_y, 20, 20)

    # Processing baseline >= 04.00 adds +1000 offset (scale=0.0001, offset=-0.1)
    # So DN=1500 -> reflectance=0.05; DN=4000 -> reflectance=0.30
    red = np.full((h10, w10), 1500, dtype=np.uint16)  # refl = 0.05
    nir = np.full((h10, w10), veg_nir_dn, dtype=np.uint16)
    blue = np.full((h10, w10), 1400, dtype=np.uint16)
    green = np.full((h10, w10), 1600, dtype=np.uint16)
    swir16 = np.full((h20, w20), 2000, dtype=np.uint16)  # refl = 0.10
    scl = np.full((h20, w20), 4, dtype=np.uint8)  # 4 = VEGETATION

    if cloud_slice:
        # Mark upper-left quadrant overlapping AOI as cloud (SCL=9)
        scl[:120, :180] = 9

    paths: dict[str, Path] = {}
    for name, arr, tr, dtype, nodata in (
        ("red", red, tr10, "uint16", 0),
        ("nir", nir, tr10, "uint16", 0),
        ("blue", blue, tr10, "uint16", 0),
        ("green", green, tr10, "uint16", 0),
        ("swir16", swir16, tr20, "uint16", 0),
        ("scl", scl, tr20, "uint8", 0),
    ):
        p = folder / f"{tag}_{name}.tif"
        with rasterio.open(
            p,
            "w",
            driver="GTiff",
            height=arr.shape[0],
            width=arr.shape[1],
            count=1,
            dtype=dtype,
            crs="EPSG:32643",
            transform=tr,
            nodata=nodata,
        ) as dst:
            dst.write(arr, 1)
        paths[name] = p
    return paths


def _make_fake_stac_item(item_id: str, dt_iso: str, asset_paths: dict[str, Path], include_swir: bool = True):
    def _asset(path: Path, res: int, is_optical: bool):
        rb = [{"nodata": 0, "spatial_resolution": res}]
        if is_optical:
            rb[0].update({"scale": 0.0001, "offset": -0.1})
        return SimpleNamespace(
            href=str(path),
            extra_fields={"gsd": res, "raster:bands": rb},
        )

    assets = {
        "red": _asset(asset_paths["red"], 10, True),
        "nir": _asset(asset_paths["nir"], 10, True),
        "blue": _asset(asset_paths["blue"], 10, True),
        "green": _asset(asset_paths["green"], 10, True),
        "scl": _asset(asset_paths["scl"], 20, False),
    }
    if include_swir:
        assets["swir16"] = _asset(asset_paths["swir16"], 20, True)

    return SimpleNamespace(
        id=item_id,
        collection_id=SUPPORTED_COLLECTION,
        datetime=datetime.fromisoformat(dt_iso),
        geometry={
            "type": "Polygon",
            "coordinates": [[[73.30, 16.50], [73.45, 16.50], [73.45, 16.65], [73.30, 16.65], [73.30, 16.50]]],
        },
        properties={
            "platform": "sentinel-2b",
            "eo:cloud_cover": 2.5,
            "s2:processing_baseline": "05.11",
            "grid:code": "MGRS-43QCU",
            "proj:epsg": 32643,
        },
        assets=assets,
    )


class FakeStacProvider:
    provider_name = "mock_earth_search"

    def __init__(self, items_by_id: dict[str, Any]):
        self.items_by_id = items_by_id

    def search_acquisitions(
        self,
        boundary_geojson: dict,
        start_date: date,
        end_date: date,
        max_cloud_cover: float,
        collection: str,
        limit: int,
    ) -> list[InternalAcquisition]:
        if collection != SUPPORTED_COLLECTION:
            from fastapi import HTTPException

            raise HTTPException(status_code=422, detail=f"Unsupported collection '{collection}'.")
        out: list[InternalAcquisition] = []
        for it in self.items_by_id.values():
            dt = it.datetime.date()
            if start_date <= dt <= end_date and it.properties["eo:cloud_cover"] <= max_cloud_cover:
                out.append(parse_stac_item(it, boundary_geojson, self.provider_name, "https://mock.stac"))
        return out[:limit]

    def get_acquisition_by_id(
        self,
        item_id: str,
        boundary_geojson: dict,
        collection: str,
    ) -> InternalAcquisition:
        if collection != SUPPORTED_COLLECTION:
            from fastapi import HTTPException

            raise HTTPException(status_code=422, detail=f"Unsupported collection '{collection}'.")
        if item_id not in self.items_by_id:
            from fastapi import HTTPException

            raise HTTPException(status_code=404, detail=f"STAC item '{item_id}' not found.")
        return parse_stac_item(
            self.items_by_id[item_id],
            boundary_geojson,
            self.provider_name,
            "https://mock.stac",
        )


def test_stac_parsing_handles_missing_band_and_never_exposes_hrefs(tmp_path: Path):
    paths = _write_synthetic_s2_assets(tmp_path / "src", "s1", veg_nir_dn=3500)
    incomplete_item = _make_fake_stac_item("S2_MISSING_SWIR", "2024-12-01T05:44:00+00:00", paths, include_swir=False)
    parsed = parse_stac_item(incomplete_item, ANSURE_AOI, "aws_earth_search", "https://example.stac")

    assert parsed.sanitized.usable_for_ecowatch is False
    assert parsed.sanitized.missing_required_bands == ["swir16"]
    dumped = parsed.sanitized.model_dump_json()
    assert str(tmp_path) not in dumped
    assert "href" not in dumped


def test_end_to_end_ecowatch_indices_temporal_change_report_and_tamper_detection(tmp_path: Path, db_session_factory):
    # t1: red refl=0.05 (DN 1500), nir refl=0.30 (DN 4000), swir16 refl=0.10 (DN 2000)
    #     -> NDVI = (0.30 - 0.05)/(0.30 + 0.05) = 0.25 / 0.35 = 0.7143
    #     -> NDMI = (0.30 - 0.10)/(0.30 + 0.10) = 0.20 / 0.40 = 0.5000
    # t2: red refl=0.05 (DN 1500), nir refl=0.40 (DN 5000), swir16 refl=0.10 (DN 2000), partial cloud mask
    #     -> NDVI = (0.40 - 0.05)/(0.40 + 0.05) = 0.35 / 0.45 = 0.7778 (delta = +0.0635)
    #     -> NDMI = (0.40 - 0.10)/(0.40 + 0.10) = 0.30 / 0.50 = 0.6000 (delta = +0.1000)
    t1_paths = _write_synthetic_s2_assets(tmp_path / "cogs", "t1", veg_nir_dn=4000, cloud_slice=False)
    t2_paths = _write_synthetic_s2_assets(tmp_path / "cogs", "t2", veg_nir_dn=5000, cloud_slice=True)

    fake_provider = FakeStacProvider(
        {
            "S2B_T1_20231230": _make_fake_stac_item("S2B_T1_20231230", "2023-12-30T05:44:00+00:00", t1_paths),
            "S2B_T2_20251229": _make_fake_stac_item("S2B_T2_20251229", "2025-12-29T05:44:00+00:00", t2_paths),
        }
    )

    storage_dir = tmp_path / "storage"
    settings = Settings(
        bcs_env="test",
        bcs_database_url=f"sqlite:///{(tmp_path / 'eco.db').as_posix()}",
        bcs_storage_dir=str(storage_dir),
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
    app.dependency_overrides[get_stac_provider_dep] = lambda: fake_provider

    class FakeGmwProvider:
        def retrieve_annual_layer(self, year: int, boundary_geojson: dict, target_dir: Path) -> GmwAnnualSource:
            from datetime import timezone

            from shapely.geometry import box, shape

            aoi_geom = shape(boundary_geojson)
            target_dir.mkdir(parents=True, exist_ok=True)
            # 2023 covers western half mangrove; 2025 covers western half + strip (simulated product gain)
            mng_poly = box(73.362, 16.564, 73.384 if year == 2023 else 73.390, 16.588).intersection(aoi_geom)
            tif_p = target_dir / f"fake_gmw_{year}.tif"
            _rasterize_geometries_to_gmw_grid([mng_poly], aoi_geom, tif_p)
            return GmwAnnualSource(
                year=year,
                status="AVAILABLE",
                clipped_raster_path=tif_p,
                clipped_vector_path=None,
                source_file_identifier=f"synthetic_gmw_{year}.tif",
                source_checksum_sha256=sha256_file(tif_p),
                geodesic_vector_area_ha=600.0 if year == 2023 else 750.0,
                retrieved_at=datetime(2026, 12, 23, tzinfo=timezone.utc),
                processing_operations=["Synthetic GMW raster test fixture"],
                warnings=["Synthetic test fixture warning"],
            )

    app.dependency_overrides[get_gmw_provider_dep] = lambda: FakeGmwProvider()

    with TestClient(app) as client:
        client.post(
            "/api/v1/auth/register",
            json={"email": "eco@example.org", "full_name": "Eco Owner", "password": "StrongPassword123"},
        )
        client.post(
            "/api/v1/auth/login",
            json={"email": "eco@example.org", "password": "StrongPassword123"},
        )

        proj = client.post(
            "/api/v1/projects",
            json={"name": "Ansure Creek Pilot", "state": "Maharashtra", "district": "Ratnagiri"},
        ).json()
        pid = proj["id"]

        # Without boundary, STAC search fails cleanly with 409
        no_bnd = client.post(
            f"/api/v1/projects/{pid}/ecowatch/acquisitions/search",
            json={"start_date": "2023-01-01", "end_date": "2025-12-31"},
        )
        assert no_bnd.status_code == 409

        # Upload Ansure Creek boundary
        assert client.post(f"/api/v1/projects/{pid}/boundary", json=ANSURE_AOI).status_code == 201

        # Invalid date order rejected
        bad_dates = client.post(
            f"/api/v1/projects/{pid}/ecowatch/acquisitions/search",
            json={"start_date": "2025-12-31", "end_date": "2023-01-01"},
        )
        assert bad_dates.status_code == 422

        # Unsupported collection rejected
        bad_col = client.post(
            f"/api/v1/projects/{pid}/ecowatch/acquisitions/search",
            json={"start_date": "2023-01-01", "end_date": "2025-12-31", "collection": "landsat-c2-l2"},
        )
        assert bad_col.status_code == 422

        # Valid STAC discovery returns both scenes
        found = client.post(
            f"/api/v1/projects/{pid}/ecowatch/acquisitions/search",
            json={"start_date": "2023-01-01", "end_date": "2025-12-31", "max_cloud_cover": 15.0},
        )
        assert found.status_code == 200
        assert found.json()["total_found"] == 2

        # Execute monitoring run
        run_res = client.post(
            f"/api/v1/projects/{pid}/ecowatch/runs",
            json={"t1_item_id": "S2B_T1_20231230", "t2_item_id": "S2B_T2_20251229", "max_cloud_cover": 15.0},
        )
        assert run_res.status_code == 201
        run = run_res.json()
        run_id = run["id"]
        assert run["status"] == "COMPLETED", run.get("error_message")
        assert run["analysis_crs"] == "EPSG:32643"
        assert run["output_resolution_m"] == 20
        assert run["model_status"] == "UNAVAILABLE_MISSING_INPUTS"
        assert "S1_VV" in run["model_info"]["missing_features"]
        assert run["report_available"] is True
        assert run["manifest_available"] is True
        assert len(run["manifest_sha256"]) == 64

        res = run["results"]
        assert res["t1"]["aoi_valid_fraction"] == pytest.approx(1.0, abs=0.001)
        assert 0.5 < res["t2"]["aoi_valid_fraction"] < 0.99  # cloud slice masked out
        assert res["t1"]["ndvi"]["mean"] == pytest.approx(0.7143, abs=0.002)
        assert res["t1"]["ndmi"]["mean"] == pytest.approx(0.5000, abs=0.002)
        assert res["t2"]["ndvi"]["mean"] == pytest.approx(0.7778, abs=0.002)
        assert res["t2"]["ndmi"]["mean"] == pytest.approx(0.6000, abs=0.002)
        assert res["change"]["ndvi_change"]["mean_delta"] == pytest.approx(0.0635, abs=0.002)
        assert res["change"]["ndmi_change"]["mean_delta"] == pytest.approx(0.1000, abs=0.002)
        assert res["change"]["classification_note"] == "Spectral condition change, not verified mangrove extent change."
        assert res["gmw_reference"]["dataset_release"] == "v4.1.12"
        assert res["gmw_reference"]["comparison_grid_resolution_m"] == 30
        assert res["gmw_reference"]["mapped_extent_2025_ha"] > res["gmw_reference"]["mapped_extent_2023_ha"]
        assert res["mangrove_stratified"]["strata"]["persistent_mangrove"]["t1"]["ndvi_mean"] == pytest.approx(0.7143, abs=0.003)
        assert len(run["reference_layers"]) == 2
        assert run["reference_layers"][0]["provenance_class"] == "REFERENCE_PRODUCT"

        # Download PNG overlay, UTM float32 GeoTIFF, GMW PNG/TIF, PDF report, and canonical manifest
        png_res = client.get(f"/api/v1/projects/{pid}/ecowatch/runs/{run_id}/layers/change_ndvi")
        assert png_res.status_code == 200
        assert png_res.headers["content-type"].startswith("image/png")

        gmw_png = client.get(f"/api/v1/projects/{pid}/ecowatch/runs/{run_id}/layers/reference_gmw_persistent")
        assert gmw_png.status_code == 200
        mng_tif = client.get(f"/api/v1/projects/{pid}/ecowatch/runs/{run_id}/layers/mangrove_t2_ndvi?format=tif")
        assert mng_tif.status_code == 200

        tif_res = client.get(f"/api/v1/projects/{pid}/ecowatch/runs/{run_id}/layers/t1_ndvi?format=tif")
        assert tif_res.status_code == 200

        pdf_res = client.get(f"/api/v1/projects/{pid}/ecowatch/runs/{run_id}/report.pdf")
        assert pdf_res.status_code == 200
        assert pdf_res.content[:4] == b"%PDF"

        man_res = client.get(f"/api/v1/projects/{pid}/ecowatch/runs/{run_id}/manifest")
        assert man_res.status_code == 200
        man_json = man_res.json()
        assert man_json["blockchain_anchoring"] == "DEFERRED_NOT_ANCHORED"
        assert man_json["reference_dataset"]["dataset_release"] == "v4.1.12"
        assert man_json["reference_dataset"]["doi"] == "10.5281/zenodo.21346457"

        # Verify cryptographic integrity passes cleanly
        ver_ok = client.post(f"/api/v1/projects/{pid}/ecowatch/runs/{run_id}/verify")
        assert ver_ok.status_code == 200
        ver_body = ver_ok.json()
        assert ver_body["verified"] is True
        assert ver_body["manifest_intact"] is True
        assert ver_body["valid_artifacts"] == ver_body["total_artifacts"]

        # Tamper with a reference GeoTIFF on disk -> verification detects HASH_MISMATCH
        ref_tif = storage_dir / "ecowatch" / pid / run_id / "reference" / "derived" / "gmw_2023_30m.tif"
        orig_ref_bytes = ref_tif.read_bytes()
        ref_tif.write_bytes(b"tampered-ref")
        ver_ref_bad = client.post(f"/api/v1/projects/{pid}/ecowatch/runs/{run_id}/verify").json()
        assert ver_ref_bad["verified"] is False
        assert "reference/derived/gmw_2023_30m.tif" in ver_ref_bad["mismatched_artifacts"]
        ref_tif.write_bytes(orig_ref_bytes)

        # Tamper with a derived GeoTIFF on disk -> verification detects HASH_MISMATCH
        target_tif = storage_dir / "ecowatch" / pid / run_id / "derived" / "t1_ndvi.tif"
        target_tif.write_bytes(b"tampered-bytes")
        ver_bad = client.post(f"/api/v1/projects/{pid}/ecowatch/runs/{run_id}/verify").json()
        assert ver_bad["verified"] is False
        assert "derived/t1_ndvi.tif" in ver_bad["mismatched_artifacts"]

        # Delete an artifact -> verification detects MISSING
        target_tif.unlink()
        ver_missing = client.post(f"/api/v1/projects/{pid}/ecowatch/runs/{run_id}/verify").json()
        assert ver_missing["verified"] is False
        assert "derived/t1_ndvi.tif" in ver_missing["missing_artifacts"]


def test_ecowatch_permissions_for_roles(test_settings: Settings, db_session_factory):
    def _login(email: str, name: str):
        c = make_client(test_settings, db_session_factory)
        c.post("/api/v1/auth/register", json={"email": email, "full_name": name, "password": "StrongPassword123"})
        c.post("/api/v1/auth/login", json={"email": email, "password": "StrongPassword123"})
        return c

    owner_c = _login("eowner@example.org", "Owner")
    reviewer_c = _login("ereviewer@example.org", "Reviewer")
    outsider_c = _login("eoutsider@example.org", "Outsider")
    try:
        pid = owner_c.post("/api/v1/projects", json={"name": "Role Test"}).json()["id"]
        owner_c.post(f"/api/v1/projects/{pid}/boundary", json=ANSURE_AOI)
        owner_c.post(f"/api/v1/projects/{pid}/members", json={"email": "ereviewer@example.org", "role": "REVIEWER"})

        # Outsider cannot list runs
        assert outsider_c.get(f"/api/v1/projects/{pid}/ecowatch/runs").status_code == 403
        # Reviewer can list runs, but cannot start a run
        assert reviewer_c.get(f"/api/v1/projects/{pid}/ecowatch/runs").status_code == 200
        assert (
            reviewer_c.post(
                f"/api/v1/projects/{pid}/ecowatch/runs",
                json={"t1_item_id": "S2A", "t2_item_id": "S2B"},
            ).status_code
            == 403
        )
    finally:
        for c in (owner_c, reviewer_c, outsider_c):
            c.close()


def test_boa_offset_applied_prevents_double_offset(tmp_path: Path):
    paths = _write_synthetic_s2_assets(tmp_path / "src", "boa", veg_nir_dn=2000)

    # Case A: Raw DN still carries +1000 offset (earthsearch:boa_offset_applied absent/False) -> offset=-0.1 applied once
    item_raw = _make_fake_stac_item("S2_RAW", "2025-12-29T05:44:00+00:00", paths)
    parsed_raw = parse_stac_item(item_raw, ANSURE_AOI, "aws_earth_search", "https://example.stac")
    assert parsed_raw.sanitized.boa_offset_applied is None
    assert parsed_raw.assets_by_role["red"].offset == pytest.approx(-0.1)

    # Case B: Earth Search pre-applied BOA offset (earthsearch:boa_offset_applied=True) even while
    # raster:bands still advertises offset=-0.1 -> must override to 0.0 (never double-subtract -0.1)
    item_pre = _make_fake_stac_item("S2_PRE", "2025-12-29T05:44:00+00:00", paths)
    item_pre.properties["earthsearch:boa_offset_applied"] = True
    parsed_pre = parse_stac_item(item_pre, ANSURE_AOI, "aws_earth_search", "https://example.stac")
    assert parsed_pre.sanitized.boa_offset_applied is True
    assert parsed_pre.assets_by_role["red"].offset == pytest.approx(0.0)
    assert parsed_pre.assets_by_role["nir"].offset == pytest.approx(0.0)
    assert parsed_pre.assets_by_role["swir16"].offset == pytest.approx(0.0)


def test_scl_4_5_6_mask_and_denominator_stability(tmp_path: Path):
    from app.services.ecowatch.indices_service import (
        MIN_INDEX_DENOMINATOR,
        normalized_difference,
        summarize_index,
    )
    from app.services.ecowatch.preprocessing_service import SCL_VALID_CLASSES, _summarize_scl_qc

    assert SCL_VALID_CLASSES == (4, 5, 6)

    # Synthetic 10-pixel AOI spanning classes 0, 2, 3, 4, 5, 6, 7, 8, 9, 10
    scl = np.array([[0, 2, 3, 4, 4, 5, 6, 7, 8, 10]], dtype=np.uint8)
    aoi_mask = np.ones((1, 10), dtype=bool)
    scl_ok = np.isin(scl, SCL_VALID_CLASSES)
    assert int(scl_ok.sum()) == 4  # only classes 4, 4, 5, 6

    counts, qc = _summarize_scl_qc(scl, aoi_mask, scl_ok)
    assert counts["7"] == 1
    assert qc["accepted_scl_fraction"] == pytest.approx(0.4)
    assert qc["vegetation_fraction"] == pytest.approx(0.2)
    assert qc["non_vegetated_fraction"] == pytest.approx(0.1)
    assert qc["water_fraction"] == pytest.approx(0.1)
    assert qc["cloud_and_cirrus_fraction"] == pytest.approx(0.2)
    assert qc["cloud_shadow_fraction"] == pytest.approx(0.2)
    assert qc["invalid_unclassified_fraction"] == pytest.approx(0.1)
    assert qc["nodata_fraction"] == pytest.approx(0.1)

    # Denominator guard & non-negative rule
    assert MIN_INDEX_DENOMINATOR == pytest.approx(0.005)
    nir = np.array([[0.20, 0.002, 0.15, 0.05]], dtype=np.float32)
    red = np.array([[0.05, 0.002, -0.02, 0.15]], dtype=np.float32)
    valid = np.ones((1, 4), dtype=bool)
    ndvi = normalized_difference(nir, red, valid)
    assert np.isclose(ndvi[0, 0], 0.6)
    assert np.isnan(ndvi[0, 1])  # sum 0.004 < 0.005 rejected
    assert np.isnan(ndvi[0, 2])  # negative red rejected (prevents >1.0 / spurious 1.0)
    assert np.isclose(ndvi[0, 3], -0.5)

    summary = summarize_index(ndvi, valid, aoi_total_pixels=4, resolution_m=20, denom=nir + red)
    assert summary["valid_pixel_count"] == 2
    assert summary["invalid_output_count"] == 2
    assert summary["zero_or_near_zero_denominator_count"] == 1
    assert "p5" in summary and "p25" in summary and "p75" in summary and "p95" in summary


def test_gmw_categorical_transitions_missing_extent_and_stratification(tmp_path: Path):
    from datetime import timezone

    from app.services.ecowatch.acquisition_service import AcquiredBandFile
    from app.services.ecowatch.preprocessing_service import AnalysisGrid
    from app.services.ecowatch.reference_service import (
        GMW_DOI,
        GMW_LICENSE,
        GMW_RELEASE,
        TRANSITION_2023_ONLY,
        TRANSITION_2025_ONLY,
        TRANSITION_NODATA,
        TRANSITION_NON_MANGROVE_BOTH,
        TRANSITION_PERSISTENT_MANGROVE,
        ZenodoGmwProvider,
    )
    from app.services.ecowatch.stratification_service import compute_mangrove_stratified_analysis

    # 1. Missing year & outside-tile AOI handling
    ref_root = tmp_path / "ref_cache"
    ref_root.mkdir()
    # Minimal tile index covering only N17E073 ([73..74, 16..17])
    (ref_root / "gmw_v4112_tiles.geojson").write_text(
        '{"type":"FeatureCollection","features":[{"type":"Feature","properties":{"tilename":"N17E073"},"geometry":{"type":"Polygon","coordinates":[[[73,16],[74,16],[74,17],[73,17],[73,16]]]}}]}',
        encoding="utf-8",
    )
    provider = ZenodoGmwProvider(ref_root)
    bad_yr = provider.retrieve_annual_layer(1980, ANSURE_AOI, tmp_path / "out_bad_yr")
    assert bad_yr.status == "UNAVAILABLE_YEAR_OUT_OF_RANGE"

    outside_aoi = {"type": "Polygon", "coordinates": [[[10.0, 55.0], [10.1, 55.0], [10.1, 55.1], [10.0, 55.1], [10.0, 55.0]]]}
    outside_res = provider.retrieve_annual_layer(2023, outside_aoi, tmp_path / "out_none")
    assert outside_res.status == "UNAVAILABLE_OUTSIDE_GMW_EXTENT"

    # 2. Categorical nearest-neighbor reprojection & known transitions + non-contamination
    tr30 = from_origin(324000.0, 1836000.0, 30, 30)
    # Construct 4x4 synthetic GMW 2023 & 2025 rasters directly in EPSG:32643
    # Row 0: persistent mangrove [1,1,1,1]
    # Row 1: loss (2023 only) [1,1,0,0] + non-mangrove terrestrial
    # Row 2: gain (2025 only) [0,0,1,1] + non-mangrove terrestrial
    # Row 3: open water [0,0] + nodata [255,255]
    arr23 = np.array([[1, 1, 1, 1], [1, 1, 0, 0], [0, 0, 0, 0], [0, 0, 255, 255]], dtype=np.uint8)
    arr25 = np.array([[1, 1, 1, 1], [0, 0, 0, 0], [0, 0, 1, 1], [0, 0, 255, 255]], dtype=np.uint8)

    p23 = tmp_path / "src23.tif"
    p25 = tmp_path / "src25.tif"
    for p, arr in ((p23, arr23), (p25, arr25)):
        with rasterio.open(p, "w", driver="GTiff", height=4, width=4, count=1, dtype="uint8", crs="EPSG:32643", transform=tr30, nodata=255) as dst:
            dst.write(arr, 1)

    class SyntheticRasterGmwProvider:
        def retrieve_annual_layer(self, year: int, boundary_geojson: dict, target_dir: Path) -> GmwAnnualSource:
            src_p = p23 if year == 2023 else p25
            return GmwAnnualSource(
                year=year,
                status="AVAILABLE",
                clipped_raster_path=src_p,
                clipped_vector_path=None,
                source_file_identifier=src_p.name,
                source_checksum_sha256=sha256_file(src_p),
                geodesic_vector_area_ha=None,
                retrieved_at=datetime(2026, 12, 23, tzinfo=timezone.utc),
                processing_operations=["Test fixture"],
                warnings=[],
            )

    cmp_res = align_and_compare_gmw_years(
        boundary_geojson=ANSURE_AOI,
        provider=SyntheticRasterGmwProvider(),
        ref_raw_dir=tmp_path / "r_raw",
        ref_derived_dir=tmp_path / "r_der",
        year_t1=2023,
        year_t2=2025,
        comparison_resolution_m=30,
    )
    assert cmp_res is not None
    assert cmp_res.summary["dataset_release"] == GMW_RELEASE
    assert cmp_res.summary["doi"] == GMW_DOI
    assert cmp_res.summary["license"] == GMW_LICENSE
    # Categorical values must stay strictly in {0, 1, 255}
    assert set(np.unique(cmp_res.mask_2023_grid).tolist()) <= {0, 1, 255}
    assert set(np.unique(cmp_res.mask_2025_grid).tolist()) <= {0, 1, 255}
    assert set(np.unique(cmp_res.transition_grid).tolist()) <= {
        TRANSITION_NON_MANGROVE_BOTH,
        TRANSITION_PERSISTENT_MANGROVE,
        TRANSITION_2023_ONLY,
        TRANSITION_2025_ONLY,
        TRANSITION_NODATA,
    }

    # Test stratification directly on a controlled 4x4 grid where water & terrestrial sit separately
    grid = AnalysisGrid(
        crs_epsg=32643,
        crs_str="EPSG:32643",
        resolution_m=30,
        width=4,
        height=4,
        transform=tr30,
        aoi_mask=np.ones((4, 4), dtype=bool),
    )
    trans = np.array(
        [
            [TRANSITION_PERSISTENT_MANGROVE, TRANSITION_PERSISTENT_MANGROVE, TRANSITION_PERSISTENT_MANGROVE, TRANSITION_PERSISTENT_MANGROVE],
            [TRANSITION_2023_ONLY, TRANSITION_2023_ONLY, TRANSITION_NON_MANGROVE_BOTH, TRANSITION_NON_MANGROVE_BOTH],
            [TRANSITION_NON_MANGROVE_BOTH, TRANSITION_NON_MANGROVE_BOTH, TRANSITION_2025_ONLY, TRANSITION_2025_ONLY],
            [TRANSITION_NON_MANGROVE_BOTH, TRANSITION_NON_MANGROVE_BOTH, TRANSITION_NODATA, TRANSITION_NODATA],
        ],
        dtype=np.uint8,
    )
    from app.services.ecowatch.reference_service import AlignedGmwComparison

    gmw_obj = AlignedGmwComparison(
        grid_30m=grid,
        source_t1=SyntheticRasterGmwProvider().retrieve_annual_layer(2023, ANSURE_AOI, tmp_path),
        source_t2=SyntheticRasterGmwProvider().retrieve_annual_layer(2025, ANSURE_AOI, tmp_path),
        mask_2023_grid=arr23,
        mask_2025_grid=arr25,
        transition_grid=trans,
        layer_paths={},
        summary={},
        reference_records=[],
    )

    def _make_band_set(tag: str, nir_terr: int) -> dict[str, AcquiredBandFile]:
        red = np.full((4, 4), 1000, dtype=np.uint16)
        nir = np.full((4, 4), nir_terr, dtype=np.uint16)
        swir = np.full((4, 4), 1500, dtype=np.uint16)
        # Row 3 cols 0..1 are open water (SCL 6) with very low NIR (DN 200 < red 1000 -> negative NDVI!)
        nir[3, :2] = 200
        swir[3, :2] = 100
        scl = np.full((4, 4), 4, dtype=np.uint8)
        scl[1, 2:] = 5  # non-mangrove terrestrial bare/sparse
        scl[2, :2] = 5
        scl[3, :2] = 6  # open water

        out_b: dict[str, AcquiredBandFile] = {}
        for role, arr, dt in (("red", red, "uint16"), ("nir", nir, "uint16"), ("swir16", swir, "uint16"), ("scl", scl, "uint8")):
            fp = tmp_path / f"{tag}_{role}.tif"
            with rasterio.open(fp, "w", driver="GTiff", height=4, width=4, count=1, dtype=dt, crs="EPSG:32643", transform=tr30, nodata=0 if role == "scl" else 0) as dst:
                dst.write(arr, 1)
            out_b[role] = AcquiredBandFile(
                role=role,
                asset_key=role,
                local_path=fp,
                relpath=fp.name,
                sha256="0" * 64,
                size_bytes=100,
                scale=0.0001 if role != "scl" else None,
                offset=0.0 if role != "scl" else None,
                nodata=0,
                source_resolution_m=30,
            )
        return out_b

    strat_res = compute_mangrove_stratified_analysis(
        t1_bands=_make_band_set("st1", 3000),  # terr/mng NDVI = (0.3-0.1)/(0.3+0.1)=0.50
        t2_bands=_make_band_set("st2", 4000),  # terr/mng NDVI = (0.4-0.1)/(0.4+0.1)=0.60 -> delta=+0.10
        gmw=gmw_obj,
        derived_dir=tmp_path / "strat_out",
    )
    strata = strat_res.summary["strata"]
    assert strata["persistent_mangrove"]["stratum_total_pixels"] == 4
    assert strata["persistent_mangrove"]["t1"]["ndvi_mean"] == pytest.approx(0.50, abs=0.001)
    assert strata["persistent_mangrove"]["temporal_delta"]["ndvi_mean_delta"] == pytest.approx(0.10, abs=0.001)
    # Non-mangrove terrestrial (4 px, SCL 5) must NOT be contaminated by open water negative NDVI
    assert strata["non_mangrove_terrestrial"]["stratum_total_pixels"] == 4
    assert strata["non_mangrove_terrestrial"]["t1"]["ndvi_mean"] == pytest.approx(0.50, abs=0.001)
    # Open water (2 px, SCL 6) has negative NDVI
    assert strata["open_water"]["stratum_total_pixels"] == 2
    assert strata["open_water"]["t1"]["ndvi_mean"] < 0.0
    assert strata["gmw_mapped_gain"]["stratum_total_pixels"] == 2
    assert strata["gmw_mapped_loss"]["stratum_total_pixels"] == 2
    assert strata["unmapped_or_invalid"]["stratum_total_pixels"] == 2
    rec = strat_res.summary["partition_reconciliation"]
    assert rec["reconciled"] is True
    assert rec["partition_sum_ha"] == pytest.approx(rec["aoi_grid_area_ha"], abs=1e-4)


def test_unet_25_feature_contract_readiness_inference_and_gmw_comparison(tmp_path: Path, db_session_factory):
    from datetime import timezone

    from app.api.v1.ecowatch import get_model_input_provider_dep
    from app.services.ecowatch.acquisition_service import AcquiredBandFile
    from app.services.ecowatch.model_input_service import AncillaryRasterSource, prepare_unet_inputs_for_epoch
    from bluecarbon.features import FEATURE_NAMES_ANC_RADAR

    # Construct full 10-band synthetic Sentinel-2 UTM stack + SCL over ANSURE_AOI
    origin_x, top_y = 324000.0, 1836000.0
    h10, w10 = 450, 700
    tr10 = from_origin(origin_x, top_y, 10, 10)
    h20, w20 = 225, 350
    tr20 = from_origin(origin_x, top_y, 20, 20)

    def _write_tif(p: Path, arr: np.ndarray, tr, dtype: str, nodata: float | int | None, crs: str = "EPSG:32643"):
        p.parent.mkdir(parents=True, exist_ok=True)
        count = 1 if arr.ndim == 2 else arr.shape[0]
        with rasterio.open(
            p,
            "w",
            driver="GTiff",
            height=arr.shape[-2],
            width=arr.shape[-1],
            count=count,
            dtype=dtype,
            crs=crs,
            transform=tr,
            nodata=nodata,
        ) as dst:
            if count == 1:
                dst.write(arr if arr.ndim == 2 else arr[0], 1)
            else:
                dst.write(arr)

    cog_dir = tmp_path / "unet_cogs"
    # PB >= 04.00 DN (+1000 offset -> scale 0.0001, offset -0.1)
    band_dns = {
        "blue": (1400, 10, h10, w10, tr10),
        "green": (1600, 10, h10, w10, tr10),
        "red": (1300, 10, h10, w10, tr10),
        "rededge1": (1900, 20, h20, w20, tr20),
        "rededge2": (3000, 20, h20, w20, tr20),
        "rededge3": (3400, 20, h20, w20, tr20),
        "nir": (4200, 10, h10, w10, tr10),
        "nir08": (4100, 20, h20, w20, tr20),
        "swir16": (2100, 20, h20, w20, tr20),
        "swir22": (1600, 20, h20, w20, tr20),
    }

    s2_paths_t1: dict[str, Path] = {}
    s2_paths_t2: dict[str, Path] = {}
    for role, (dn, _, hh, ww, tr) in band_dns.items():
        arr = np.full((hh, ww), dn, dtype=np.uint16)
        p1 = cog_dir / f"t1_{role}.tif"
        p2 = cog_dir / f"t2_{role}.tif"
        _write_tif(p1, arr, tr, "uint16", 0)
        _write_tif(p2, arr, tr, "uint16", 0)
        s2_paths_t1[role] = p1
        s2_paths_t2[role] = p2

    scl_arr = np.full((h20, w20), 4, dtype=np.uint8)
    _write_tif(cog_dir / "t1_scl.tif", scl_arr, tr20, "uint8", 0)
    _write_tif(cog_dir / "t2_scl.tif", scl_arr, tr20, "uint8", 0)
    s2_paths_t1["scl"] = cog_dir / "t1_scl.tif"
    s2_paths_t2["scl"] = cog_dir / "t2_scl.tif"

    def _make_full_item(item_id: str, dt_iso: str, paths: dict[str, Path]):
        assets = {}
        for role, path in paths.items():
            res = 10 if role in ("blue", "green", "red", "nir") else 20
            rb: dict[str, Any] = {"nodata": 0, "spatial_resolution": res}
            if role != "scl":
                rb.update({"scale": 0.0001, "offset": -0.1})
            assets[role] = SimpleNamespace(href=str(path), extra_fields={"gsd": res, "raster:bands": [rb]})
        return SimpleNamespace(
            id=item_id,
            collection_id=SUPPORTED_COLLECTION,
            datetime=datetime.fromisoformat(dt_iso),
            geometry={
                "type": "Polygon",
                "coordinates": [[[73.30, 16.50], [73.45, 16.50], [73.45, 16.65], [73.30, 16.65], [73.30, 16.50]]],
            },
            properties={
                "platform": "sentinel-2b",
                "eo:cloud_cover": 1.0,
                "s2:processing_baseline": "05.11",
                "grid:code": "MGRS-43QCU",
                "proj:epsg": 32643,
            },
            assets=assets,
        )

    fake_stac = FakeStacProvider(
        {
            "S2B_FULL_T1": _make_full_item("S2B_FULL_T1", "2023-12-30T05:44:00+00:00", s2_paths_t1),
            "S2B_FULL_T2": _make_full_item("S2B_FULL_T2", "2025-12-29T05:44:00+00:00", s2_paths_t2),
        }
    )

    # Ancillary/SAR synthetic fixtures covering Ansure Creek AOI
    elev_p = cog_dir / "nasadem.tif"
    _write_tif(elev_p, np.full((h20, w20), 2, dtype=np.int16), tr20, "int16", -32768)
    tid_p = cog_dir / "murray_twp.tif"
    _write_tif(tid_p, np.full((h20, w20), 65, dtype=np.uint8), tr20, "uint8", None)
    cw_p = cog_dir / "clear_water.tif"
    cw_stack = np.stack(
        [
            np.full((h10, w10), 0.03, dtype=np.float32),
            np.full((h10, w10), 0.04, dtype=np.float32),
            np.full((h10, w10), 0.02, dtype=np.float32),
            np.full((h10, w10), 0.05, dtype=np.float32),
        ],
        axis=0,
    )
    _write_tif(cw_p, cw_stack, tr10, "float32", float("nan"))
    s1_p = cog_dir / "s1_rtc_db.tif"
    s1_stack = np.stack(
        [np.full((h10, w10), -8.5, dtype=np.float32), np.full((h10, w10), -14.2, dtype=np.float32)],
        axis=0,
    )
    _write_tif(s1_p, s1_stack, tr10, "float32", float("nan"))

    class FakeModelInputProvider:
        def __init__(self, drop_s1: bool = False):
            self.drop_s1 = drop_s1

        def acquire_s2_10band(self, *, acquisition, boundary_geojson, out_dir, storage_root, tag):
            out_dir.mkdir(parents=True, exist_ok=True)
            out: dict[str, AcquiredBandFile] = {}
            src_map = s2_paths_t2 if tag == "t2" else s2_paths_t1
            for role, p in src_map.items():
                ref = acquisition.assets_by_role[role]
                dst_p = out_dir / f"{tag}_{role}.tif"
                dst_p.write_bytes(p.read_bytes())
                out[role] = AcquiredBandFile(
                    role=role,
                    asset_key=ref.key,
                    local_path=dst_p,
                    relpath=dst_p.relative_to(storage_root).as_posix(),
                    sha256=sha256_file(dst_p),
                    size_bytes=dst_p.stat().st_size,
                    scale=ref.scale,
                    offset=ref.offset,
                    nodata=ref.nodata,
                    source_resolution_m=ref.resolution_m,
                )
            return out

        def _copy_to_out(self, src_p: Path, out_dir: Path) -> Path:
            out_dir.mkdir(parents=True, exist_ok=True)
            dst_p = out_dir / src_p.name
            dst_p.write_bytes(src_p.read_bytes())
            return dst_p

        def acquire_clear_water_composite(self, **kwargs):
            p = self._copy_to_out(cw_p, kwargs["out_dir"])
            return AncillaryRasterSource(
                source_group="CLEAR_WATER",
                status="AVAILABLE",
                local_path=p,
                relpath="cw.tif",
                sha256=sha256_file(p),
                source_name="Synthetic Clear Water",
                asset_identifier="cw_2025",
                reference_date="2025",
                original_crs="EPSG:32643",
                original_resolution_m=10,
                license="CC-BY-4.0",
                transformation="synthetic clear water",
            )

        def acquire_elevation(self, **kwargs):
            p = self._copy_to_out(elev_p, kwargs["out_dir"])
            return AncillaryRasterSource(
                source_group="ELEV",
                status="AVAILABLE",
                local_path=p,
                relpath="elev.tif",
                sha256=sha256_file(p),
                source_name="Synthetic NASADEM",
                asset_identifier="nasadem_test",
                reference_date="2000-02",
                original_crs="EPSG:32643",
                original_resolution_m=30,
                license="CC0-1.0",
                transformation="meters",
            )

        def acquire_tidal_probability(self, **kwargs):
            p = self._copy_to_out(tid_p, kwargs["out_dir"])
            return AncillaryRasterSource(
                source_group="TIDAL",
                status="AVAILABLE",
                local_path=p,
                relpath="tid.tif",
                sha256=sha256_file(p),
                source_name="Synthetic Murray TWP",
                asset_identifier="murray_test",
                reference_date="2017-2019",
                original_crs="EPSG:32643",
                original_resolution_m=30,
                license="CC-BY-4.0",
                transformation="0..100",
            )

        def acquire_sentinel1_rtc(self, **kwargs):
            if self.drop_s1:
                return AncillaryRasterSource(
                    source_group="SENTINEL_1_SAR",
                    status="UNAVAILABLE",
                    local_path=None,
                    relpath=None,
                    sha256=None,
                    source_name="Sentinel-1 RTC",
                    asset_identifier="none",
                    reference_date=None,
                    original_crs="EPSG:32643",
                    original_resolution_m=10,
                    license="Copernicus",
                    transformation="none",
                    reason="Missing Sentinel-1 test fixture",
                )
            p = self._copy_to_out(s1_p, kwargs["out_dir"])
            return AncillaryRasterSource(
                source_group="SENTINEL_1_SAR",
                status="AVAILABLE",
                local_path=p,
                relpath="s1.tif",
                sha256=sha256_file(p),
                source_name="Synthetic Sentinel-1 RTC",
                asset_identifier="s1_test",
                reference_date="2025-12-28",
                original_crs="EPSG:32643",
                original_resolution_m=10,
                license="Copernicus",
                transformation="dB",
                metadata={"nearest_delta_days": -1, "nearest_scene_id": "s1_test"},
            )

    storage_dir = tmp_path / "unet_storage"
    storage_dir.mkdir()
    settings = Settings(
        bcs_env="test",
        bcs_database_url=f"sqlite:///{(tmp_path / 'unet.db').as_posix()}",
        bcs_storage_dir=str(storage_dir),
    )

    # 1. Verify Readiness Matrix strictly blocks when Sentinel-1 is UNAVAILABLE
    acq_t2 = fake_stac.get_acquisition_by_id("S2B_FULL_T2", ANSURE_AOI, SUPPORTED_COLLECTION)
    blocked_bundle = prepare_unet_inputs_for_epoch(
        acquisition=acq_t2,
        boundary_geojson=ANSURE_AOI,
        run_dir=storage_dir / "blocked_run",
        storage_root=storage_dir,
        settings=settings,
        stac_provider=fake_stac,
        model_input_provider=FakeModelInputProvider(drop_s1=True),
    )
    assert blocked_bundle.ready_for_inference is False
    assert blocked_bundle.status == "UNAVAILABLE_MISSING_INPUTS"
    assert [r["feature"] for r in blocked_bundle.readiness_matrix] == list(FEATURE_NAMES_ANC_RADAR)

    # 2. Full API EcoWatch run with 25/25 available inputs + GMW + U-Net inference + tamper test
    class FakeGmwProvider:
        def retrieve_annual_layer(self, year: int, boundary_geojson: dict, target_dir: Path) -> GmwAnnualSource:
            from shapely.geometry import box, shape

            aoi_geom = shape(boundary_geojson)
            target_dir.mkdir(parents=True, exist_ok=True)
            mng_poly = box(73.362, 16.564, 73.384, 16.588).intersection(aoi_geom)
            tif_p = target_dir / f"fake_gmw_{year}.tif"
            _rasterize_geometries_to_gmw_grid([mng_poly], aoi_geom, tif_p)
            return GmwAnnualSource(
                year=year,
                status="AVAILABLE",
                clipped_raster_path=tif_p,
                clipped_vector_path=None,
                source_file_identifier=f"gmw_{year}.tif",
                source_checksum_sha256=sha256_file(tif_p),
                geodesic_vector_area_ha=600.0,
                retrieved_at=datetime(2026, 12, 23, tzinfo=timezone.utc),
                processing_operations=["Test fixture"],
                warnings=[],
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
    app.dependency_overrides[get_stac_provider_dep] = lambda: fake_stac
    app.dependency_overrides[get_gmw_provider_dep] = lambda: FakeGmwProvider()
    app.dependency_overrides[get_model_input_provider_dep] = lambda: FakeModelInputProvider(drop_s1=False)

    with TestClient(app) as client:
        client.post(
            "/api/v1/auth/register",
            json={"email": "unet@example.org", "full_name": "U-Net Tester", "password": "StrongPassword123"},
        )
        client.post("/api/v1/auth/login", json={"email": "unet@example.org", "password": "StrongPassword123"})
        pid = client.post("/api/v1/projects", json={"name": "UNet Integration Test"}).json()["id"]
        assert client.post(f"/api/v1/projects/{pid}/boundary", json=ANSURE_AOI).status_code == 201

        r = client.post(
            f"/api/v1/projects/{pid}/ecowatch/runs",
            json={"t1_item_id": "S2B_FULL_T1", "t2_item_id": "S2B_FULL_T2", "max_cloud_cover": 15.0},
        )
        assert r.status_code == 201
        body = r.json()
        assert body["status"] == "COMPLETED", body.get("error_message")
        assert body["model_status"] == "COMPLETED"
        minfo = body["model_info"]
        assert minfo["exploratory_status"] == "EXPLORATORY_RESEARCH_INFERENCE"
        assert minfo["required_features"] == list(FEATURE_NAMES_ANC_RADAR)
        assert len(minfo["readiness_matrix"]) == 25
        assert all(x["status"] == "AVAILABLE" for x in minfo["readiness_matrix"])
        assert minfo["feature_qc"]["tensor_shape"][0] == 25
        assert minfo["feature_qc"]["tensor_dtype"] == "float32"
        assert 0.0 <= minfo["confidence_summary"]["mean_pct"] <= 100.0
        cmp_obj = minfo["gmw_exploratory_comparison"]
        assert cmp_obj["comparison_type"] == "EXPLORATORY_SPATIAL_AGREEMENT_ONLY"
        assert cmp_obj["binary_spatial_agreement_pct"] <= 100.0
        summed_parts = (
            cmp_obj["both_mangrove_ha"]
            + cmp_obj["unet_only_mangrove_ha"]
            + cmp_obj["gmw_only_mangrove_ha"]
            + cmp_obj["neither_mangrove_ha"]
        )
        assert summed_parts == pytest.approx(cmp_obj["valid_compared_area_ha"], abs=0.05)

        # Verify pre-offset radiometric safety guard against mis-flagged boa_offset_applied=False COGs
        from app.services.ecowatch.preprocessing_service import _scale_reflectance

        pre_offset_bf = AcquiredBandFile(
            role="blue",
            asset_key="blue",
            local_path=s2_paths_t2["blue"],
            relpath="b.tif",
            sha256="0" * 64,
            size_bytes=1,
            scale=0.0001,
            offset=-0.1,
            nodata=0,
            source_resolution_m=10,
        )
        pre_offset_dn = np.full((10, 10), 450, dtype=np.uint16)
        refl_guarded, _ = _scale_reflectance(pre_offset_dn, pre_offset_bf)
        assert float(np.median(refl_guarded)) == pytest.approx(0.045, abs=1e-4)

        # Verify layers, PDF report, and SHA-256 verification including model_habitat_class.tif
        run_id = body["id"]
        assert client.get(f"/api/v1/projects/{pid}/ecowatch/runs/{run_id}/layers/model_habitat_class").status_code == 200
        assert client.get(f"/api/v1/projects/{pid}/ecowatch/runs/{run_id}/layers/model_confidence?format=tif").status_code == 200
        ver_ok = client.post(f"/api/v1/projects/{pid}/ecowatch/runs/{run_id}/verify").json()
        assert ver_ok["verified"] is True

        cls_tif = storage_dir / "ecowatch" / pid / run_id / "derived" / "model_habitat_class.tif"
        with rasterio.open(cls_tif) as src:
            cls_arr = src.read(1)
            assert cls_arr.dtype == np.uint8
            assert set(np.unique(cls_arr).tolist()) <= {0, 1, 2, 3, 4, 5, 6, 255}
        cls_tif.write_bytes(b"corrupted-model-output")
        ver_bad = client.post(f"/api/v1/projects/{pid}/ecowatch/runs/{run_id}/verify").json()
        assert ver_bad["verified"] is False
        assert "derived/model_habitat_class.tif" in ver_bad["mismatched_artifacts"]
