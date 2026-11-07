from datetime import datetime


def test_register_user_success(client):
    email = f"new_{datetime.utcnow().timestamp():.0f}@test.local"
    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": "Secure123!", "consent": True},
    )
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["access_token"]
    assert data["refresh_token"]
    assert data["user"]["email"] == email
    assert data["user"]["role"]["name"] == "user"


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
        json={"email": "user@pulsenews.local", "password": "Demo123!"},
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


def test_password_reset_demo_flow(client):
    request = client.post("/api/auth/password-reset/request", json={"email": "premium@pulsenews.local"})
    assert request.status_code == 200
    token = request.json().get("reset_token")
    assert token

    confirm = client.post(
        "/api/auth/password-reset/confirm",
        json={"token": token, "new_password": "ResetPass789!"},
    )
    assert confirm.status_code == 200
    assert client.post(
        "/api/auth/login",
        json={"email": "premium@pulsenews.local", "password": "ResetPass789!"},
    ).status_code == 200

    # restore demo password for other tests
    client.post(
        "/api/auth/login",
        json={"email": "premium@pulsenews.local", "password": "ResetPass789!"},
    )
    headers = {
        "Authorization": "Bearer "
        + client.post(
            "/api/auth/login",
            json={"email": "premium@pulsenews.local", "password": "ResetPass789!"},
        ).json()["access_token"]
    }
    client.post(
        "/api/auth/change-password",
        json={"current_password": "ResetPass789!", "new_password": "Demo123!"},
        headers=headers,
    )
