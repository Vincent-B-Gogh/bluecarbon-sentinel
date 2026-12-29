"""GeoJSON boundary validation, geodesic measurement, versioning, and authorization tests."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.database import get_db
from app.main import create_app
from app.services.auth_service import create_admin_account
from tests.conftest import make_client

SOLID_POLYGON = {
    "type": "Polygon",
    "coordinates": [
        [
            [88.10, 21.70],
            [88.11, 21.70],
            [88.11, 21.71],
            [88.10, 21.71],
            [88.10, 21.70],
        ]
    ],
}

HOLE_POLYGON = {
    "type": "Polygon",
    "coordinates": [
        [
            [88.10, 21.70],
            [88.11, 21.70],
            [88.11, 21.71],
            [88.10, 21.71],
            [88.10, 21.70],
        ],
        [
            [88.103, 21.703],
            [88.103, 21.707],
            [88.107, 21.707],
            [88.107, 21.703],
            [88.103, 21.703],
        ],
    ],
}

MULTIPOLYGON_GEO = {
    "type": "MultiPolygon",
    "coordinates": [
        [
            [
                [88.10, 21.70],
                [88.11, 21.70],
                [88.11, 21.71],
                [88.10, 21.71],
                [88.10, 21.70],
            ]
        ],
        [
            [
                [88.12, 21.70],
                [88.13, 21.70],
                [88.13, 21.71],
                [88.12, 21.71],
                [88.12, 21.70],
            ]
        ],
    ],
}


def _setup_user(test_settings: Settings, db_session_factory, email: str, name: str):
    c = make_client(test_settings, db_session_factory)
    reg = c.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": name, "password": "StrongPassword123"},
    )
    assert reg.status_code == 201
    login = c.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123"},
    )
    assert login.status_code == 200
    return c, reg.json()


def test_valid_polygon_multipolygon_feature_holes_and_units(client):
    client.post(
        "/api/v1/auth/register",
        json={"email": "owner@example.org", "full_name": "Owner", "password": "StrongPassword123"},
    )
    client.post(
        "/api/v1/auth/login",
        json={"email": "owner@example.org", "password": "StrongPassword123"},
    )

    proj = client.post(
        "/api/v1/projects",
        json={"name": "Sundarbans Block", "area_ha": 50.0},
    ).json()
    pid = proj["id"]

    # v1: Solid Polygon via multipart .geojson upload (~0.01 deg x 0.01 deg near 21.7N ~ 114-115 ha)
    r1 = client.post(
        f"/api/v1/projects/{pid}/boundary",
        files={"file": ("block.geojson", json.dumps(SOLID_POLYGON).encode("utf-8"), "application/geo+json")},
    )
    assert r1.status_code == 201
    b1 = r1.json()
    assert b1["version"] == 1
    assert b1["geometry_type"] == "Polygon"
    assert b1["crs"] == "EPSG:4326"
    assert b1["area_basis"] == "geometric_boundary_only"
    assert 100.0 < b1["calculated_area_ha"] < 130.0
    assert 4000.0 < b1["perimeter_m"] < 4600.0

    # Declared Project.area_ha must never be silently overwritten by calculated boundary area
    proj_after = client.get(f"/api/v1/projects/{pid}").json()
    assert proj_after["area_ha"] == 50.0

    # v2: Polygon with interior hole via GeoJSON Feature -> smaller area than solid polygon
    feature_payload = {"type": "Feature", "properties": {"site": "A"}, "geometry": HOLE_POLYGON}
    r2 = client.post(
        f"/api/v1/projects/{pid}/boundary",
        files={"file": ("hole.json", json.dumps(feature_payload).encode("utf-8"), "application/json")},
    )
    assert r2.status_code == 201
    b2 = r2.json()
    assert b2["version"] == 2
    assert b2["calculated_area_ha"] < b1["calculated_area_ha"]

    # v3: MultiPolygon (two 0.01x0.01 squares -> ~2x area and ~2x perimeter of v1)
    r3 = client.post(f"/api/v1/projects/{pid}/boundary", json=MULTIPOLYGON_GEO)
    assert r3.status_code == 201
    b3 = r3.json()
    assert b3["version"] == 3
    assert b3["geometry_type"] == "MultiPolygon"
    assert abs(b3["calculated_area_ha"] - (2 * b1["calculated_area_ha"])) < 1.0
    assert abs(b3["perimeter_m"] - (2 * b1["perimeter_m"])) < 5.0

    # Current boundary is v3
    curr = client.get(f"/api/v1/projects/{pid}/boundary")
    assert curr.status_code == 200
    assert curr.json()["version"] == 3

    # History returns versions 3, 2, 1 (newest first)
    hist = client.get(f"/api/v1/projects/{pid}/boundary/history")
    assert hist.status_code == 200
    hbody = hist.json()
    assert hbody["current_version"] == 3
    assert [item["version"] for item in hbody["items"]] == [3, 2, 1]
    assert hbody["items"][0]["is_current"] is True
    assert hbody["items"][1]["is_current"] is False

    # Historical version 1 remains retrievable
    v1 = client.get(f"/api/v1/projects/{pid}/boundary/history/1")
    assert v1.status_code == 200
    assert v1.json()["calculated_area_ha"] == b1["calculated_area_ha"]

    # GeoJSON download returns application/geo+json
    dl = client.get(f"/api/v1/projects/{pid}/boundary.geojson")
    assert dl.status_code == 200
    assert dl.headers["content-type"].startswith("application/geo+json")
    dl_json = dl.json()
    assert dl_json["type"] == "Feature"
    assert dl_json["properties"]["version"] == 3
    assert dl_json["properties"]["area_basis"] == "geometric_boundary_only"

    dl_v1 = client.get(f"/api/v1/projects/{pid}/boundary.geojson?version=1")
    assert dl_v1.status_code == 200
    assert dl_v1.json()["properties"]["version"] == 1


def test_invalid_geojson_payloads_rejected(client):
    client.post(
        "/api/v1/auth/register",
        json={"email": "val@example.org", "full_name": "Val", "password": "StrongPassword123"},
    )
    client.post(
        "/api/v1/auth/login",
        json={"email": "val@example.org", "password": "StrongPassword123"},
    )
    pid = client.post("/api/v1/projects", json={"name": "Validation Site"}).json()["id"]

    # Invalid JSON bytes
    bad_json = client.post(
        f"/api/v1/projects/{pid}/boundary",
        files={"file": ("broken.geojson", b"{not valid json", "application/json")},
    )
    assert bad_json.status_code == 422

    # Unsupported geometry types
    for geom in (
        {"type": "Point", "coordinates": [88.1, 21.7]},
        {"type": "MultiPoint", "coordinates": [[88.1, 21.7]]},
        {"type": "LineString", "coordinates": [[88.1, 21.7], [88.2, 21.8]]},
        {"type": "GeometryCollection", "geometries": [SOLID_POLYGON]},
        {"type": "FeatureCollection", "features": []},
        {"type": "Polygon", "coordinates": []},
    ):
        assert client.post(f"/api/v1/projects/{pid}/boundary", json=geom).status_code == 422

    # Self-intersection (bowtie)
    bowtie = {
        "type": "Polygon",
        "coordinates": [[[88.1, 21.7], [88.2, 21.8], [88.2, 21.7], [88.1, 21.8], [88.1, 21.7]]],
    }
    res_bowtie = client.post(f"/api/v1/projects/{pid}/boundary", json=bowtie)
    assert res_bowtie.status_code == 422
    assert "Self-intersection" in res_bowtie.json()["detail"] or "Invalid geometry" in res_bowtie.json()["detail"]

    # Out-of-range coordinates & swapped lat/lon producing invalid latitude (98.1 > 90)
    assert (
        client.post(
            f"/api/v1/projects/{pid}/boundary",
            json={
                "type": "Polygon",
                "coordinates": [[[21.7, 98.1], [21.8, 98.1], [21.8, 98.2], [21.7, 98.2], [21.7, 98.1]]],
            },
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/v1/projects/{pid}/boundary",
            json={
                "type": "Polygon",
                "coordinates": [[[185.0, 21.7], [185.1, 21.7], [185.1, 21.8], [185.0, 21.8], [185.0, 21.7]]],
            },
        ).status_code
        == 422
    )

    # Non-finite values (NaN)
    nan_raw = b'{"type":"Polygon","coordinates":[[[88.1,NaN],[88.2,21.7],[88.2,21.8],[88.1,21.8],[88.1,NaN]]]}'
    assert (
        client.post(
            f"/api/v1/projects/{pid}/boundary",
            files={"file": ("nan.geojson", nan_raw, "application/json")},
        ).status_code
        == 422
    )

    # Unsupported CRS declaration
    projected = {
        **SOLID_POLYGON,
        "crs": {"type": "name", "properties": {"name": "EPSG:32645"}},
    }
    assert client.post(f"/api/v1/projects/{pid}/boundary", json=projected).status_code == 422

    # Unsupported file extension
    assert (
        client.post(
            f"/api/v1/projects/{pid}/boundary",
            files={"file": ("shape.txt", json.dumps(SOLID_POLYGON).encode("utf-8"), "text/plain")},
        ).status_code
        == 422
    )


def test_excessively_large_geometry_rejected(tmp_path: Path, db_session_factory):
    from app.core.config import get_settings

    tight_settings = Settings(
        bcs_env="test",
        bcs_database_url=f"sqlite:///{(tmp_path / 'tight.db').as_posix()}",
        bcs_max_geojson_bytes=2_097_152,
        bcs_max_geojson_coordinates=100,
    )
    app = create_app(tight_settings)

    def override_get_db():
        s = db_session_factory()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = lambda: tight_settings

    with TestClient(app) as c:
        c.post(
            "/api/v1/auth/register",
            json={"email": "big@example.org", "full_name": "Big", "password": "StrongPassword123"},
        )
        c.post(
            "/api/v1/auth/login",
            json={"email": "big@example.org", "password": "StrongPassword123"},
        )
        pid = c.post("/api/v1/projects", json={"name": "Big Boundary"}).json()["id"]

        # Build a valid 120-vertex ring (> 100 max_geojson_coordinates)
        ring = [[88.10 + 0.0001 * i, 21.70] for i in range(60)]
        ring += [[88.10 + 0.0001 * (59 - i), 21.71] for i in range(60)]
        ring.append(ring[0])
        big_poly = {"type": "Polygon", "coordinates": [ring]}

        res = c.post(f"/api/v1/projects/{pid}/boundary", json=big_poly)
        assert res.status_code == 413


def test_boundary_authorization_rules(test_settings, db_session_factory, db):
    owner_c, _ = _setup_user(test_settings, db_session_factory, "bowner@example.org", "Owner")
    researcher_c, _ = _setup_user(test_settings, db_session_factory, "bresearcher@example.org", "Researcher")
    reviewer_c, _ = _setup_user(test_settings, db_session_factory, "breviewer@example.org", "Reviewer")
    outsider_c, _ = _setup_user(test_settings, db_session_factory, "boutsider@example.org", "Outsider")
    anon_c = make_client(test_settings, db_session_factory)

    create_admin_account(db, "badmin@example.org", "Admin", "AdminStrongPassword123")
    admin_c = make_client(test_settings, db_session_factory)
    admin_c.post("/api/v1/auth/login", json={"email": "badmin@example.org", "password": "AdminStrongPassword123"})

    try:
        pid = owner_c.post("/api/v1/projects", json={"name": "Kutch Mangrove"}).json()["id"]
        owner_c.post(
            f"/api/v1/projects/{pid}/members",
            json={"email": "bresearcher@example.org", "role": "FIELD_RESEARCHER"},
        )
        owner_c.post(
            f"/api/v1/projects/{pid}/members",
            json={"email": "breviewer@example.org", "role": "REVIEWER"},
        )

        # Owner uploads v1
        assert owner_c.post(f"/api/v1/projects/{pid}/boundary", json=SOLID_POLYGON).status_code == 201

        # Anonymous rejected
        assert anon_c.get(f"/api/v1/projects/{pid}/boundary").status_code == 401
        assert anon_c.post(f"/api/v1/projects/{pid}/boundary", json=SOLID_POLYGON).status_code == 401

        # Outsider rejected
        assert outsider_c.get(f"/api/v1/projects/{pid}/boundary").status_code == 403
        assert outsider_c.get(f"/api/v1/projects/{pid}/boundary/history").status_code == 403
        assert outsider_c.get(f"/api/v1/projects/{pid}/boundary.geojson").status_code == 403
        assert outsider_c.post(f"/api/v1/projects/{pid}/boundary", json=SOLID_POLYGON).status_code == 403

        # Field researcher and reviewer can read & download, but cannot upload
        for member_c in (researcher_c, reviewer_c):
            assert member_c.get(f"/api/v1/projects/{pid}/boundary").status_code == 200
            assert member_c.get(f"/api/v1/projects/{pid}/boundary/history").status_code == 200
            assert member_c.get(f"/api/v1/projects/{pid}/boundary/history/1").status_code == 200
            assert member_c.get(f"/api/v1/projects/{pid}/boundary.geojson").status_code == 200
            assert member_c.post(f"/api/v1/projects/{pid}/boundary", json=SOLID_POLYGON).status_code == 403

        # Admin can upload v2
        res_admin = admin_c.post(f"/api/v1/projects/{pid}/boundary", json=HOLE_POLYGON)
        assert res_admin.status_code == 201
        assert res_admin.json()["version"] == 2
    finally:
        for c in (owner_c, researcher_c, reviewer_c, outsider_c, anon_c, admin_c):
            c.close()
