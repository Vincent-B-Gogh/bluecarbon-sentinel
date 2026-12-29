"""Project CRUD, validation, pagination, and membership tests."""

from __future__ import annotations


def _register_and_login(client, email: str, full_name: str = "Project User") -> dict:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": full_name, "password": "StrongPassword123"},
    )
    assert reg.status_code == 201
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123"},
    )
    assert login.status_code == 200
    return reg.json()


def test_create_list_get_update_and_archive_project(client):
    _register_and_login(client, "owner@example.org", "Owner One")

    created = client.post(
        "/api/v1/projects",
        json={
            "name": "Sundarbans West Pilot",
            "description": "Mangrove restoration monitoring block",
            "state": "West Bengal",
            "district": "South 24 Parganas",
            "site_name": "Sagar Island",
            "latitude": 21.72,
            "longitude": 88.12,
            "area_ha": 145.5,
        },
    )
    assert created.status_code == 201
    proj = created.json()
    assert proj["ecosystem"] == "MANGROVE"
    assert proj["country_code"] == "IN"
    assert proj["status"] == "DRAFT"
    assert proj["my_role"] == "OWNER"
    assert proj["area_ha"] == 145.5

    listed = client.get("/api/v1/projects")
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["id"] == proj["id"]

    fetched = client.get(f"/api/v1/projects/{proj['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["site_name"] == "Sagar Island"

    updated = client.patch(
        f"/api/v1/projects/{proj['id']}",
        json={"status": "ACTIVE", "area_ha": 160.0},
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "ACTIVE"
    assert updated.json()["area_ha"] == 160.0

    archived = client.patch(
        f"/api/v1/projects/{proj['id']}",
        json={"status": "ARCHIVED"},
    )
    assert archived.status_code == 200
    assert archived.json()["status"] == "ARCHIVED"


def test_optional_coordinates_and_area_allowed(client):
    _register_and_login(client, "minimal@example.org")

    res = client.post("/api/v1/projects", json={"name": "Gulf of Kutch Draft"})
    assert res.status_code == 201
    body = res.json()
    assert body["latitude"] is None
    assert body["longitude"] is None
    assert body["area_ha"] is None


def test_coordinate_and_area_validation(client):
    _register_and_login(client, "val@example.org")

    only_lat = client.post("/api/v1/projects", json={"name": "Bad Coords", "latitude": 21.5})
    assert only_lat.status_code == 422

    only_lon = client.post("/api/v1/projects", json={"name": "Bad Coords", "longitude": 88.5})
    assert only_lon.status_code == 422

    out_of_bounds = client.post(
        "/api/v1/projects",
        json={"name": "Out of Bounds", "latitude": 95.0, "longitude": 88.5},
    )
    assert out_of_bounds.status_code == 422

    bad_area = client.post("/api/v1/projects", json={"name": "Zero Area", "area_ha": 0})
    assert bad_area.status_code == 422

    bad_eco = client.post("/api/v1/projects", json={"name": "Kelp", "ecosystem": "KELP"})
    assert bad_eco.status_code == 422

    # Partial coordinate update that leaves only one half is rejected
    valid = client.post("/api/v1/projects", json={"name": "Good Site"}).json()
    half_update = client.patch(f"/api/v1/projects/{valid['id']}", json={"latitude": 22.0})
    assert half_update.status_code == 422


def test_pagination_and_unknown_project_id(client):
    _register_and_login(client, "pager@example.org")

    for i in range(5):
        res = client.post("/api/v1/projects", json={"name": f"Mangrove Site {i}"})
        assert res.status_code == 201

    page1 = client.get("/api/v1/projects?limit=2&offset=0").json()
    page2 = client.get("/api/v1/projects?limit=2&offset=2").json()
    assert page1["total"] == 5
    assert len(page1["items"]) == 2
    assert len(page2["items"]) == 2
    assert {p["id"] for p in page1["items"]}.isdisjoint({p["id"] for p in page2["items"]})

    missing = client.get("/api/v1/projects/00000000-0000-0000-0000-000000000000")
    assert missing.status_code == 404
