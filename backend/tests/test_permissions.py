"""Role-based authorization and project membership invariant tests."""

from __future__ import annotations

from app.services.auth_service import create_admin_account
from tests.conftest import make_client


def _setup_user(test_settings, db_session_factory, email: str, name: str):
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


def test_anonymous_cannot_access_protected_endpoints(client):
    assert client.get("/api/v1/projects").status_code == 401
    assert client.post("/api/v1/projects", json={"name": "Anon"}).status_code == 401
    assert client.get("/api/v1/auth/me").status_code == 401


def test_project_permissions_and_membership_rules(test_settings, db_session_factory, db):
    owner_client, owner = _setup_user(test_settings, db_session_factory, "owner@example.org", "Owner")
    researcher_client, researcher = _setup_user(
        test_settings, db_session_factory, "researcher@example.org", "Researcher"
    )
    reviewer_client, reviewer = _setup_user(
        test_settings, db_session_factory, "reviewer@example.org", "Reviewer"
    )
    outsider_client, _ = _setup_user(test_settings, db_session_factory, "outsider@example.org", "Outsider")

    create_admin_account(db, "admin@example.org", "Admin", "AdminStrongPassword123")
    admin_client = make_client(test_settings, db_session_factory)
    assert (
        admin_client.post(
            "/api/v1/auth/login",
            json={"email": "admin@example.org", "password": "AdminStrongPassword123"},
        ).status_code
        == 200
    )

    try:
        project = owner_client.post("/api/v1/projects", json={"name": "Pichavaram Block A"}).json()
        pid = project["id"]

        # Outsider cannot view, list, edit, or inspect members
        assert outsider_client.get("/api/v1/projects").json()["total"] == 0
        assert outsider_client.get(f"/api/v1/projects/{pid}").status_code == 403
        assert outsider_client.patch(f"/api/v1/projects/{pid}", json={"name": "Hijack"}).status_code == 403
        assert outsider_client.get(f"/api/v1/projects/{pid}/members").status_code == 403

        # Owner can assign FIELD_RESEARCHER and REVIEWER, but cannot assign OWNER
        assert (
            owner_client.post(
                f"/api/v1/projects/{pid}/members",
                json={"email": "researcher@example.org", "role": "FIELD_RESEARCHER"},
            ).status_code
            == 201
        )
        assert (
            owner_client.post(
                f"/api/v1/projects/{pid}/members",
                json={"user_id": reviewer["id"], "role": "REVIEWER"},
            ).status_code
            == 201
        )
        assert (
            owner_client.post(
                f"/api/v1/projects/{pid}/members",
                json={"email": "outsider@example.org", "role": "OWNER"},
            ).status_code
            == 403
        )

        # Duplicate membership rejected
        assert (
            owner_client.post(
                f"/api/v1/projects/{pid}/members",
                json={"email": "researcher@example.org", "role": "REVIEWER"},
            ).status_code
            == 409
        )

        # Researcher & Reviewer can view project and members, but cannot edit or manage members
        for c in (researcher_client, reviewer_client):
            assert c.get(f"/api/v1/projects/{pid}").status_code == 200
            assert len(c.get(f"/api/v1/projects/{pid}/members").json()) == 3
            assert c.patch(f"/api/v1/projects/{pid}", json={"name": "Modified"}).status_code == 403
            assert (
                c.post(
                    f"/api/v1/projects/{pid}/members",
                    json={"email": "outsider@example.org", "role": "REVIEWER"},
                ).status_code
                == 403
            )
            assert c.delete(f"/api/v1/projects/{pid}/members/{owner['id']}").status_code == 403

        # Cannot remove the sole remaining OWNER
        assert owner_client.delete(f"/api/v1/projects/{pid}/members/{owner['id']}").status_code == 409

        # ADMIN can access all projects, update metadata, and assign another OWNER
        assert admin_client.get("/api/v1/projects").json()["total"] == 1
        assert admin_client.patch(f"/api/v1/projects/{pid}", json={"status": "ACTIVE"}).status_code == 200
        assert (
            admin_client.post(
                f"/api/v1/projects/{pid}/members",
                json={"email": "outsider@example.org", "role": "OWNER"},
            ).status_code
            == 201
        )
        # Now removing the first owner succeeds because another OWNER remains
        assert admin_client.delete(f"/api/v1/projects/{pid}/members/{owner['id']}").status_code == 204
    finally:
        for c in (owner_client, researcher_client, reviewer_client, outsider_client, admin_client):
            c.close()
