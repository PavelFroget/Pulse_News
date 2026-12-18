"""Проверки текущего POST /api/auth/change-password."""

from datetime import timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.app.security import create_access_token, decode_token, verify_password
from backend.db.database import SessionLocal
from backend.db.models import Role, User, UserSession
from backend.main import app

OLD_PASSWORD = "Original123!"
NEW_PASSWORD = "Changed456!"


@pytest.fixture()
def account_factory(client):
    ids = []

    def create(role="user"):
        email = f"password_{uuid4().hex}@test.local"
        response = client.post("/api/auth/register", json={"email": email, "password": OLD_PASSWORD})
        assert response.status_code == 201, response.text
        data = response.json()
        user_id = data["user"]["id"]
        ids.append(user_id)
        with SessionLocal() as db:
            db.get(User, user_id).role_id = db.query(Role).filter_by(name=role).one().id
            db.commit()
        return {"id": user_id, "email": email, "access": data["access_token"],
                "refresh": response.cookies.get("refresh_token"),
                "csrf": response.cookies.get("csrf_token"),
                "headers": {"Authorization": f"Bearer {data['access_token']}"}}

    yield create
    with SessionLocal() as db:
        for user_id in ids:
            db.delete(db.get(User, user_id))
        db.commit()


def change(client, account, payload=None, headers=None):
    return client.post("/api/auth/change-password", headers=account["headers"] if headers is None else headers,
                       json={"current_password": OLD_PASSWORD, "new_password": NEW_PASSWORD} if payload is None else payload)


def login(client, account, password):
    return client.post("/api/auth/login", json={"email": account["email"], "password": password})


def refresh(client, refresh_token, csrf_token):
    fresh = TestClient(app)
    return fresh.post(
        "/api/auth/refresh",
        headers={
            "Cookie": f"refresh_token={refresh_token}; csrf_token={csrf_token}",
            "X-CSRF-Token": csrf_token,
        },
    )


def logout(client, refresh_token, csrf_token):
    fresh = TestClient(app)
    return fresh.post(
        "/api/auth/logout",
        headers={
            "Cookie": f"refresh_token={refresh_token}; csrf_token={csrf_token}",
            "X-CSRF-Token": csrf_token,
        },
    )


@pytest.mark.parametrize("role", ["user", "premium", "admin"])
def test_password_change_for_roles(client, account_factory, role):
    account = account_factory(role)
    with SessionLocal() as db:
        old_hash = db.get(User, account["id"]).password_hash
    response = change(client, account)
    assert response.status_code == 200
    assert response.json() == {"message": "Пароль изменён. Все сессии завершены, войдите заново."}
    with SessionLocal() as db:
        user = db.get(User, account["id"])
        assert user.password_hash != old_hash
        assert user.password_hash != NEW_PASSWORD
        assert verify_password(NEW_PASSWORD, user.password_hash)
        assert not verify_password(OLD_PASSWORD, user.password_hash)
        assert user.email == account["email"]
    assert login(client, account, OLD_PASSWORD).status_code == 401
    logged_in = login(client, account, NEW_PASSWORD)
    assert logged_in.status_code == 200
    assert logged_in.json()["user"]["id"] == account["id"]
    assert logged_in.json()["user"]["role"]["name"] == role


@pytest.mark.parametrize("case, payload, status", [
    ("wrong_current", {"current_password": "Wrong123!", "new_password": NEW_PASSWORD}, 400),
    ("same_password", {"current_password": OLD_PASSWORD, "new_password": OLD_PASSWORD}, 400),
    ("empty_current", {"current_password": "", "new_password": NEW_PASSWORD}, 400),
    ("empty_new", {"current_password": OLD_PASSWORD, "new_password": ""}, 422),
    ("short_new", {"current_password": OLD_PASSWORD, "new_password": "Ab1!"}, 422),
    ("weak_new", {"current_password": OLD_PASSWORD, "new_password": "abcdefgh"}, 422),
    ("long_new", {"current_password": OLD_PASSWORD, "new_password": "Aa1!" * 33}, 422),
    ("missing_current", {"new_password": NEW_PASSWORD}, 422),
    ("missing_new", {"current_password": OLD_PASSWORD}, 422),
    ("null_new", {"current_password": OLD_PASSWORD, "new_password": None}, 422),
], ids=["wrong_current", "same_password", "empty_current", "empty_new", "short_new", "weak_new", "long_new", "missing_current", "missing_new", "null_new"])
def test_invalid_change_preserves_credentials(client, account_factory, case, payload, status):
    account = account_factory()
    with SessionLocal() as db:
        before = db.get(User, account["id"]).password_hash
    response = change(client, account, payload)
    assert response.status_code == status
    assert response.json()["detail"]
    with SessionLocal() as db:
        assert db.get(User, account["id"]).password_hash == before
    assert client.get("/api/auth/me", headers=account["headers"]).status_code == 200
    assert login(client, account, OLD_PASSWORD).status_code == 200


@pytest.mark.parametrize("kind", ["missing", "malformed", "expired", "refresh", "revoked"])
def test_change_requires_valid_access(client, account_factory, kind):
    account = account_factory()
    token = account["access"]
    if kind == "malformed":
        token = "invalid"
    elif kind == "expired":
        token = create_access_token(decode_token(token), expires_delta=timedelta(seconds=-60))
    elif kind == "refresh":
        token = account["refresh"]
    elif kind == "revoked":
        assert logout(client, account["refresh"], account["csrf"]).status_code == 200
    response = change(client, account, headers={} if kind == "missing" else {"Authorization": f"Bearer {token}"})
    assert response.status_code == 401
    assert login(client, account, OLD_PASSWORD).status_code == 200
    assert login(client, account, NEW_PASSWORD).status_code == 401


def test_change_revokes_all_own_sessions_only(client, account_factory):
    own, other = account_factory(), account_factory()
    second_response = login(client, own, OLD_PASSWORD)
    assert second_response.status_code == 200
    second = second_response.json()
    assert change(client, own).status_code == 200
    second_refresh = second_response.cookies.get("refresh_token")
    second_csrf = second_response.cookies.get("csrf_token")
    for access, refresh_token, csrf_token in (
        (own["access"], own["refresh"], own["csrf"]),
        (second["access_token"], second_refresh, second_csrf),
    ):
        assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {access}"}).status_code == 401
        assert refresh(client, refresh_token, csrf_token).status_code == 401
    with SessionLocal() as db:
        assert db.query(UserSession).filter_by(user_id=own["id"], is_active=True).count() == 0
    assert client.get("/api/auth/me", headers=other["headers"]).status_code == 200
    assert login(client, other, OLD_PASSWORD).status_code == 200


@pytest.mark.parametrize("role", ["user", "premium", "admin"])
def test_extra_user_id_cannot_change_other_password(client, account_factory, role):
    own, other = account_factory(role), account_factory()
    payload = {"current_password": OLD_PASSWORD, "new_password": NEW_PASSWORD, "user_id": other["id"]}
    assert change(client, own, payload).status_code == 200
    assert login(client, own, NEW_PASSWORD).status_code == 200
    assert login(client, other, OLD_PASSWORD).status_code == 200
    assert login(client, other, NEW_PASSWORD).status_code == 401
