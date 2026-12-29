"""Authentication, session revocation, password hashing, and CSRF origin tests."""

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import select

from app.core.security import hash_session_token, utc_now
from app.models.session import Session as AuthSession
from app.models.user import User
from app.services.auth_service import create_admin_account


def test_register_normalizes_email_hashes_password_and_assigns_user_role(client, db):
    res = client.post(
        "/api/v1/auth/register",
        json={
            "email": "  Researcher@Example.ORG ",
            "full_name": "Asha Nair",
            "password": "StrongPassword123",
        },
    )
    assert res.status_code == 201
    body = res.json()
    assert body["email"] == "researcher@example.org"
    assert body["system_role"] == "USER"
    assert "password_hash" not in body

    stored = db.scalar(select(User).where(User.email == "researcher@example.org"))
    assert stored is not None
    assert stored.password_hash != "StrongPassword123"
    assert stored.password_hash.startswith("$argon2")


def test_duplicate_registration_rejected(client):
    payload = {
        "email": "dup@example.org",
        "full_name": "User One",
        "password": "StrongPassword123",
    }
    assert client.post("/api/v1/auth/register", json=payload).status_code == 201
    dup = client.post("/api/v1/auth/register", json={**payload, "email": "DUP@example.org"})
    assert dup.status_code == 409


def test_cannot_register_as_admin(client):
    res = client.post(
        "/api/v1/auth/register",
        json={
            "email": "attacker@example.org",
            "full_name": "Sneaky User",
            "password": "StrongPassword123",
            "system_role": "ADMIN",
        },
    )
    assert res.status_code == 422


def test_weak_password_rejected(client):
    res = client.post(
        "/api/v1/auth/register",
        json={
            "email": "weak@example.org",
            "full_name": "Weak Pass",
            "password": "short",
        },
    )
    assert res.status_code == 422


def test_login_me_and_logout_invalidate_session(client, db):
    client.post(
        "/api/v1/auth/register",
        json={
            "email": "dev@example.org",
            "full_name": "Dev User",
            "password": "StrongPassword123",
        },
    )

    bad = client.post(
        "/api/v1/auth/login",
        json={"email": "dev@example.org", "password": "WrongPassword123"},
    )
    assert bad.status_code == 401

    ok = client.post(
        "/api/v1/auth/login",
        json={"email": "dev@example.org", "password": "StrongPassword123"},
    )
    assert ok.status_code == 200
    assert ok.json()["user"]["email"] == "dev@example.org"
    raw_cookie = client.cookies.get("bcs_session")
    assert raw_cookie is not None

    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["email"] == "dev@example.org"

    out = client.post("/api/v1/auth/logout")
    assert out.status_code == 200

    # Reusing revoked cookie directly must fail
    client.cookies.set("bcs_session", raw_cookie)
    after = client.get("/api/v1/auth/me")
    assert after.status_code == 401

    session_row = db.scalar(select(AuthSession).where(AuthSession.token_hash == hash_session_token(raw_cookie)))
    assert session_row is not None
    assert session_row.revoked_at is not None


def test_expired_session_rejected(client, db):
    client.post(
        "/api/v1/auth/register",
        json={
            "email": "exp@example.org",
            "full_name": "Expired User",
            "password": "StrongPassword123",
        },
    )
    client.post(
        "/api/v1/auth/login",
        json={"email": "exp@example.org", "password": "StrongPassword123"},
    )
    raw_cookie = client.cookies.get("bcs_session")
    session_row = db.scalar(select(AuthSession).where(AuthSession.token_hash == hash_session_token(raw_cookie)))
    session_row.expires_at = utc_now() - timedelta(minutes=5)
    db.add(session_row)
    db.commit()

    res = client.get("/api/v1/auth/me")
    assert res.status_code == 401


def test_inactive_account_rejected(client, db):
    client.post(
        "/api/v1/auth/register",
        json={
            "email": "inactive@example.org",
            "full_name": "Inactive User",
            "password": "StrongPassword123",
        },
    )
    user = db.scalar(select(User).where(User.email == "inactive@example.org"))
    user.is_active = False
    db.add(user)
    db.commit()

    res = client.post(
        "/api/v1/auth/login",
        json={"email": "inactive@example.org", "password": "StrongPassword123"},
    )
    assert res.status_code == 403


def test_untrusted_origin_rejected_on_mutation(client):
    res = client.post(
        "/api/v1/auth/register",
        headers={"Origin": "https://evil.example.com"},
        json={
            "email": "csrf@example.org",
            "full_name": "CSRF Target",
            "password": "StrongPassword123",
        },
    )
    assert res.status_code == 403


def test_bootstrap_admin_creates_and_prevents_overwrite(db):
    admin = create_admin_account(
        db,
        email="admin@example.org",
        full_name="Platform Admin",
        password="AdminStrongPassword123",
    )
    assert admin.system_role == "ADMIN"

    with pytest.raises(ValueError, match="already exists"):
        create_admin_account(
            db,
            email="admin@example.org",
            full_name="Duplicate Admin",
            password="AdminStrongPassword123",
        )
