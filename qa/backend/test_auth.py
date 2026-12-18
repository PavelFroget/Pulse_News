from datetime import datetime, timedelta

from backend.app.security import hash_token
from backend.db.database import SessionLocal
from backend.db.models import PasswordResetToken, User

USER_PASSWORD = "PnUser!7Kx9mQ2v"


def test_register_user_success(client):
    email = f"new_{datetime.utcnow().timestamp():.6f}@test.local"
    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": "Secure123!", "consent": True},
    )
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["access_token"]
    assert "refresh_token" not in data
    assert data["user"]["email"] == email
    assert data["user"]["role"]["name"] == "user"
    assert "refresh_token=" in response.headers.get("set-cookie", "")


def test_register_duplicate_email(client):
    payload = {"email": "duplicate@test.local", "password": "Secure123!", "consent": True}
    assert client.post("/api/auth/register", json=payload).status_code == 201
    response = client.post("/api/auth/register", json=payload)
    assert response.status_code == 400
    assert "уже зарегистрирован" in response.json()["detail"]


def test_register_requires_consent(client):
    response = client.post(
        "/api/auth/register",
        json={"email": "noconsent@test.local", "password": "Secure123!", "consent": False},
    )
    assert response.status_code == 400


def test_login_and_me(client):
    response = client.post(
        "/api/auth/login",
        json={"email": "user@pulsenews.local", "password": USER_PASSWORD},
    )
    assert response.status_code == 200
    token = response.json()["access_token"]
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "user@pulsenews.local"


def test_login_wrong_password(client):
    response = client.post(
        "/api/auth/login",
        json={"email": "user@pulsenews.local", "password": "wrong-password"},
    )
    assert response.status_code == 401


def test_me_requires_token(client):
    assert client.get("/api/auth/me").status_code == 401


def test_change_password_and_login_with_new_password(client):
    email = "changepass@test.local"
    register = client.post(
        "/api/auth/register",
        json={"email": email, "password": "OldPass123!", "consent": True},
    )
    headers = {"Authorization": f"Bearer {register.json()['access_token']}"}

    response = client.post(
        "/api/auth/change-password",
        json={"current_password": "OldPass123!", "new_password": "NewPass456!"},
        headers=headers,
    )
    assert response.status_code == 200

    old_login = client.post("/api/auth/login", json={"email": email, "password": "OldPass123!"})
    assert old_login.status_code == 401
    new_login = client.post("/api/auth/login", json={"email": email, "password": "NewPass456!"})
    assert new_login.status_code == 200


def test_password_reset_response_does_not_leak_token_and_confirms_with_server_record(client):
    email = f"reset_{datetime.utcnow().timestamp():.6f}@test.local"
    register = client.post(
        "/api/auth/register",
        json={"email": email, "password": "OldPass123!", "consent": True},
    )
    assert register.status_code == 201, register.text
    user_id = register.json()["user"]["id"]

    request = client.post("/api/auth/password-reset/request", json={"email": email})
    assert request.status_code == 200
    payload = request.json()
    assert "reset_token" not in payload
    assert "expires_in_minutes" not in payload
    assert set(payload) == {"message"}

    # The raw token is delivered out-of-band in production; tests provision it directly.
    raw_token = "known-reset-token-for-tests"
    with SessionLocal() as db:
        # Replace the request-generated token hash with a known value so we can confirm it.
        db.query(PasswordResetToken).filter(PasswordResetToken.user_id == user_id).delete()
        db.add(
            PasswordResetToken(
                user_id=user_id,
                token_hash=hash_token(raw_token),
                expires_at=datetime.utcnow() + timedelta(minutes=15),
            )
        )
        db.commit()

    confirm = client.post(
        "/api/auth/password-reset/confirm",
        json={"token": raw_token, "new_password": "ResetPass789!"},
    )
    assert confirm.status_code == 200
    assert client.post(
        "/api/auth/login",
        json={"email": email, "password": "OldPass123!"},
    ).status_code == 401
    assert client.post(
        "/api/auth/login",
        json={"email": email, "password": "ResetPass789!"},
    ).status_code == 200

    with SessionLocal() as db:
        db.delete(db.get(User, user_id))
        db.commit()
