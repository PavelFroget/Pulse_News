"""Интеграционные проверки регистрации, токенов и управления сессиями."""

from datetime import datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.app.security import create_access_token, decode_token, hash_token, verify_password
from backend.db.database import SessionLocal
from backend.db.models import PasswordResetToken, User, UserConsent, UserPreference, UserSession
from backend.main import app

PASSWORD = "Secure123!"


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def _cookies_from(response):
    return response.cookies.get("refresh_token"), response.cookies.get("csrf_token")


def _refresh(refresh_token, csrf_token):
    fresh = TestClient(app)
    return fresh.post(
        "/api/auth/refresh",
        headers={
            "Cookie": f"refresh_token={refresh_token}; csrf_token={csrf_token}",
            "X-CSRF-Token": csrf_token,
        },
    )


def _logout(refresh_token, csrf_token, all_devices=False):
    fresh = TestClient(app)
    return fresh.post(
        "/api/auth/logout",
        params={"all_devices": str(all_devices).lower()},
        headers={
            "Cookie": f"refresh_token={refresh_token}; csrf_token={csrf_token}",
            "X-CSRF-Token": csrf_token,
        },
    )


@pytest.fixture()
def account(client):
    email = f"qa_{uuid4().hex}@test.local"
    response = client.post("/api/auth/register", json={"email": email, "password": PASSWORD, "consent": True})
    assert response.status_code == 201, response.text
    data = response.json()
    refresh, csrf = _cookies_from(response)
    yield {**data, "refresh_token": refresh, "csrf_token": csrf}
    with SessionLocal() as db:
        db.delete(db.get(User, data["user"]["id"]))
        db.commit()


def login(client, account):
    response = client.post("/api/auth/login", json={"email": account["user"]["email"], "password": PASSWORD})
    assert response.status_code == 200, response.text
    data = response.json()
    refresh, csrf = _cookies_from(response)
    return {**data, "refresh_token": refresh, "csrf_token": csrf}


def test_registration_storage_and_response(client, account):
    user_id = account["user"]["id"]
    assert account["token_type"] == "bearer"
    assert account["refresh_token"]
    for data in (account["user"], client.get("/api/auth/me", headers=bearer(account["access_token"])).json()):
        assert "password" not in data
        assert "password_hash" not in data
        assert "refresh_token" not in data
    with SessionLocal() as db:
        user = db.get(User, user_id)
        assert user.password_hash != PASSWORD
        assert user.password_hash.startswith("pbkdf2:sha256:260000$")
        assert verify_password(PASSWORD, user.password_hash)
        assert not verify_password("wrong", user.password_hash)
        assert db.query(UserPreference).filter_by(user_id=user_id).count() == 1
        assert db.query(UserConsent).filter_by(user_id=user_id, personal_data_consent=True).count() == 1
        session = db.query(UserSession).filter_by(user_id=user_id).one()
        assert session.refresh_token_hash == hash_token(account["refresh_token"])
        assert session.refresh_token_hash != account["refresh_token"]


def test_registration_response_does_not_expose_refresh_token(client):
    email = f"qa_{uuid4().hex}@test.local"
    response = client.post("/api/auth/register", json={"email": email, "password": PASSWORD, "consent": True})
    assert response.status_code == 201
    assert "refresh_token" not in response.json()
    assert "refresh_token" not in response.text
    set_cookies = response.headers.get_list("set-cookie")
    refresh_cookie = next(cookie for cookie in set_cookies if cookie.startswith("refresh_token="))
    assert "HttpOnly" in refresh_cookie
    with SessionLocal() as db:
        db.delete(db.get(User, response.json()["user"]["id"]))
        db.commit()


def test_duplicate_normalized_email_does_not_create_user(client, account):
    email = account["user"]["email"]
    response = client.post("/api/auth/register", json={"email": f"  {email.upper()}  ", "password": PASSWORD})
    assert response.status_code == 400
    with SessionLocal() as db:
        assert db.query(User).filter_by(email=email).count() == 1


@pytest.mark.parametrize("case, overrides", [
    ("empty_email", {"email": ""}),
    ("invalid_email", {"email": "not-an-email"}),
    ("empty_password", {"password": ""}),
    ("short_password", {"password": "Ab1!"}),
    ("weak_password", {"password": "abcdefgh"}),
    ("long_password", {"password": "Aa1!" * 33}),
], ids=lambda value: value if isinstance(value, str) else None)
def test_registration_validation(client, case, overrides):
    payload = {"email": f"qa_{uuid4().hex}@test.local", "password": PASSWORD, **overrides}
    with SessionLocal() as db:
        before = db.query(User).count()
    response = client.post("/api/auth/register", json=payload)
    assert response.status_code == 422
    assert response.json()["detail"]
    with SessionLocal() as db:
        assert db.query(User).count() == before


@pytest.mark.parametrize("field", ["email", "password"])
def test_registration_missing_field(client, field):
    payload = {"email": f"qa_{uuid4().hex}@test.local", "password": PASSWORD}
    del payload[field]
    assert client.post("/api/auth/register", json=payload).status_code == 422


def test_no_consent_creates_no_user(client):
    email = f"qa_{uuid4().hex}@test.local"
    assert client.post("/api/auth/register", json={"email": email, "password": PASSWORD, "consent": False}).status_code == 400
    with SessionLocal() as db:
        assert db.query(User).filter_by(email=email).count() == 0


@pytest.mark.parametrize("role", ["user", "premium", "admin"])
def test_login_roles(client, request, role):
    headers = request.getfixturevalue(f"{role}_headers")
    response = client.get("/api/auth/me", headers=headers)
    assert response.status_code == 200
    assert response.json()["role"]["name"] == role


def test_login_errors_do_not_disclose_account(client, account):
    responses = [client.post("/api/auth/login", json={"email": email, "password": "Wrong123!"})
                 for email in (account["user"]["email"], f"missing_{uuid4().hex}@test.local")]
    assert all(response.status_code == 401 for response in responses)
    assert responses[0].json() == responses[1].json() == {"detail": "Неверный email или пароль"}
    assert all(response.headers["www-authenticate"] == "Bearer" for response in responses)


@pytest.mark.parametrize("status", ["banned", "inactive"])
def test_inactive_account_cannot_login(client, account, status):
    with SessionLocal() as db:
        db.get(User, account["user"]["id"]).status = status
        db.commit()
    response = client.post("/api/auth/login", json={"email": account["user"]["email"], "password": PASSWORD})
    assert response.status_code == 403


@pytest.mark.parametrize("kind", ["missing", "malformed", "expired", "refresh", "bad_signature"])
def test_me_rejects_invalid_tokens(client, account, kind):
    token = account["access_token"]
    if kind == "malformed":
        token = "not-a-jwt"
    elif kind == "expired":
        payload = decode_token(token)
        token = create_access_token(payload, expires_delta=timedelta(seconds=-60))
    elif kind == "refresh":
        token = account["refresh_token"]
    elif kind == "bad_signature":
        head, payload, signature = token.split(".")
        token = f"{head}.{payload}.{'A' if signature[0] != 'A' else 'B'}{signature[1:]}"
    response = client.get("/api/auth/me", headers={} if kind == "missing" else bearer(token))
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_refresh_returns_working_new_access(client, account):
    response = _refresh(account["refresh_token"], account["csrf_token"])
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["token_type"] == "bearer"
    assert data["access_token"] != account["access_token"]
    assert "refresh_token" not in data
    assert response.cookies.get("refresh_token") != account["refresh_token"]
    me = client.get("/api/auth/me", headers=bearer(data["access_token"]))
    assert me.status_code == 200
    assert me.json()["id"] == account["user"]["id"]


def test_refresh_requires_csrf(client, account):
    fresh = TestClient(app)
    no_csrf = fresh.post(
        "/api/auth/refresh",
        headers={"Cookie": f"refresh_token={account['refresh_token']}"},
    )
    assert no_csrf.status_code == 403
    wrong_csrf = fresh.post(
        "/api/auth/refresh",
        headers={
            "Cookie": f"refresh_token={account['refresh_token']}; csrf_token={account['csrf_token']}",
            "X-CSRF-Token": "wrong",
        },
    )
    assert wrong_csrf.status_code == 403


@pytest.mark.parametrize("kind", ["invalid", "access", "expired_session"])
def test_refresh_rejects_invalid_session(client, account, kind):
    token = account["refresh_token"]
    if kind == "invalid":
        token = "invalid"
    elif kind == "access":
        token = account["access_token"]
    else:
        with SessionLocal() as db:
            db.query(UserSession).filter_by(user_id=account["user"]["id"]).one().expires_at = datetime.utcnow() - timedelta(seconds=1)
            db.commit()
    assert _refresh(token, account["csrf_token"]).status_code == 401


@pytest.mark.parametrize("all_devices", [False, True])
def test_logout_revokes_expected_sessions(client, account, all_devices):
    second = login(client, account)
    response = _logout(account["refresh_token"], account["csrf_token"], all_devices=all_devices)
    assert response.status_code == 200
    assert response.json()["revoked_sessions"] == (2 if all_devices else 1)
    assert client.get("/api/auth/me", headers=bearer(account["access_token"])).status_code == 401
    assert _refresh(account["refresh_token"], account["csrf_token"]).status_code == 401
    assert client.get("/api/auth/me", headers=bearer(second["access_token"])).status_code == (401 if all_devices else 200)


def test_logout_requires_csrf(client, account):
    fresh = TestClient(app)
    response = fresh.post(
        "/api/auth/logout",
        headers={"Cookie": f"refresh_token={account['refresh_token']}; csrf_token={account['csrf_token']}"},
    )
    assert response.status_code == 403
    assert client.get("/api/auth/me", headers=bearer(account["access_token"])).status_code == 200


def test_sessions_are_personal_and_revocable(client, account):
    other_response = client.post("/api/auth/register", json={"email": f"qa_{uuid4().hex}@test.local", "password": PASSWORD})
    assert other_response.status_code == 201
    other = other_response.json()
    try:
        headers = bearer(account["access_token"])
        response = client.get("/api/auth/sessions", headers=headers)
        assert response.status_code == 200
        sessions = response.json()
        assert len(sessions) == 1
        other_sid = decode_token(other["access_token"])["sid"]
        assert sessions[0]["id"] != other_sid
        assert "refresh_token_hash" not in sessions[0]
        assert client.delete(f"/api/auth/sessions/{other_sid}", headers=headers).status_code == 403
        assert client.get("/api/auth/me", headers=bearer(other["access_token"])).status_code == 200
        assert client.delete(f"/api/auth/sessions/{sessions[0]['id']}", headers=headers).status_code == 200
        assert client.get("/api/auth/me", headers=headers).status_code == 401
    finally:
        with SessionLocal() as db:
            db.delete(db.get(User, other["user"]["id"]))
            db.commit()


def test_password_change_revokes_tokens(client, account):
    response = client.post("/api/auth/change-password", headers=bearer(account["access_token"]),
                           json={"current_password": PASSWORD, "new_password": "Changed456!"})
    assert response.status_code == 200
    assert client.get("/api/auth/me", headers=bearer(account["access_token"])).status_code == 401
    assert _refresh(account["refresh_token"], account["csrf_token"]).status_code == 401


@pytest.mark.parametrize("current, new", [("Wrong123!", "Changed456!"), (PASSWORD, PASSWORD), (PASSWORD, "abcdefgh")])
def test_password_change_rejects_invalid_input(client, account, current, new):
    response = client.post("/api/auth/change-password", headers=bearer(account["access_token"]),
                           json={"current_password": current, "new_password": new})
    assert response.status_code == (422 if new == "abcdefgh" else 400)
    assert client.get("/api/auth/me", headers=bearer(account["access_token"])).status_code == 200


def test_reset_token_is_single_use_and_revokes_session(client, account):
    response = client.post("/api/auth/password-reset/request", json={"email": account["user"]["email"]})
    assert response.status_code == 200
    assert "reset_token" not in response.json()

    raw_token = f"known-reset-{uuid4().hex}"
    with SessionLocal() as db:
        db.add(
            PasswordResetToken(
                user_id=account["user"]["id"],
                token_hash=hash_token(raw_token),
                expires_at=datetime.utcnow() + timedelta(minutes=15),
            )
        )
        db.commit()

    payload = {"token": raw_token, "new_password": "Reset789!"}
    assert client.post("/api/auth/password-reset/confirm", json=payload).status_code == 200
    assert client.post("/api/auth/password-reset/confirm", json=payload).status_code == 400
    assert client.get("/api/auth/me", headers=bearer(account["access_token"])).status_code == 401
    assert _refresh(account["refresh_token"], account["csrf_token"]).status_code == 401
    assert client.post("/api/auth/login", json={"email": account["user"]["email"], "password": "Reset789!"}).status_code == 200


@pytest.mark.parametrize("attack", ["' OR 1=1 --", "<script>alert(1)</script>"])
def test_login_injection_payload_does_not_authenticate(client, account, attack):
    response = client.post("/api/auth/login", json={"email": account["user"]["email"], "password": attack})
    assert response.status_code == 401
    assert "access_token" not in response.json()
    response = client.post("/api/auth/register", json={"email": attack, "password": PASSWORD})
    assert response.status_code == 422
    assert login(client, account)["user"]["id"] == account["user"]["id"]
