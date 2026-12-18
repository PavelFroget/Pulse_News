"""Cookie-based refresh rotation, CSRF double-submit and logout tests."""

from fastapi.testclient import TestClient

from backend.app.config import settings
from backend.main import app

USER_EMAIL = "user@pulsenews.local"
USER_PASSWORD = "PnUser!7Kx9mQ2v"


def _fresh_client():
    return TestClient(app)


def _login(client, email=USER_EMAIL, password=USER_PASSWORD):
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return response


def _set_cookies(response):
    return response.headers.get_list("set-cookie")


def _cookie_header(response, name):
    for header in _set_cookies(response):
        if header.startswith(f"{name}="):
            return header
    raise AssertionError(f"missing Set-Cookie for {name}: {_set_cookies(response)}")


def test_login_sets_httponly_refresh_cookie_and_csrf_cookie_without_body_token():
    client = _fresh_client()
    response = _login(client)

    body = response.json()
    assert body["access_token"]
    assert "refresh_token" not in body
    assert "refresh_token" not in response.text

    refresh_cookie = _cookie_header(response, "refresh_token")
    assert "HttpOnly" in refresh_cookie
    assert "Path=/api/auth" in refresh_cookie
    assert "SameSite=lax" in refresh_cookie
    assert "Max-Age=" in refresh_cookie

    csrf_cookie = _cookie_header(response, "csrf_token")
    assert "HttpOnly" not in csrf_cookie
    # Frontend JS must be able to read the double-submit token from any route.
    assert "Path=/" in csrf_cookie
    assert "SameSite=lax" in csrf_cookie
    assert client.cookies.get("csrf_token")


def test_cookies_are_secure_in_production(monkeypatch):
    monkeypatch.setattr(settings, "COOKIE_SECURE", True)
    response = _login(_fresh_client())
    for name in ("refresh_token", "csrf_token"):
        assert "Secure" in _cookie_header(response, name)


def test_refresh_requires_matching_csrf_header_and_rotates_cookies():
    client = _fresh_client()
    _login(client)
    old_refresh = client.cookies.get("refresh_token")
    old_csrf = client.cookies.get("csrf_token")
    assert old_refresh and old_csrf

    assert client.post("/api/auth/refresh").status_code == 403
    assert client.post("/api/auth/refresh", headers={"X-CSRF-Token": "wrong"}).status_code == 403
    # Rejected CSRF attempts must not consume the refresh token.
    assert client.cookies.get("refresh_token") == old_refresh

    refreshed = client.post("/api/auth/refresh", headers={"X-CSRF-Token": old_csrf})
    assert refreshed.status_code == 200, refreshed.text
    data = refreshed.json()
    assert data["token_type"] == "bearer"
    assert data["access_token"]
    assert "refresh_token" not in data

    new_refresh = client.cookies.get("refresh_token")
    new_csrf = client.cookies.get("csrf_token")
    assert new_refresh and new_refresh != old_refresh
    assert new_csrf and new_csrf != old_csrf
    assert "HttpOnly" in _cookie_header(refreshed, "refresh_token")
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {data['access_token']}"})
    assert me.status_code == 200

    # Reusing a rotated refresh token is rejected and revokes the whole session.
    replay = _fresh_client().post(
        "/api/auth/refresh",
        headers={
            "Cookie": f"refresh_token={old_refresh}; csrf_token={old_csrf}",
            "X-CSRF-Token": old_csrf,
        },
    )
    assert replay.status_code == 401
    after_replay = _fresh_client().post(
        "/api/auth/refresh",
        headers={
            "Cookie": f"refresh_token={new_refresh}; csrf_token={new_csrf}",
            "X-CSRF-Token": new_csrf,
        },
    )
    assert after_replay.status_code == 401


def test_refresh_rejects_missing_or_invalid_refresh_cookie():
    client = _fresh_client()
    _login(client)
    csrf = client.cookies.get("csrf_token")

    no_cookie = _fresh_client().post(
        "/api/auth/refresh",
        headers={"Cookie": f"csrf_token={csrf}", "X-CSRF-Token": csrf},
    )
    assert no_cookie.status_code == 401

    invalid = _fresh_client().post(
        "/api/auth/refresh",
        headers={
            "Cookie": f"refresh_token=not-a-jwt; csrf_token={csrf}",
            "X-CSRF-Token": csrf,
        },
    )
    assert invalid.status_code == 401

    no_csrf_cookie = _fresh_client().post(
        "/api/auth/refresh",
        headers={
            "Cookie": f"refresh_token={client.cookies.get('refresh_token')}",
            "X-CSRF-Token": csrf,
        },
    )
    assert no_csrf_cookie.status_code == 403


def test_logout_requires_csrf_revokes_session_and_clears_cookies():
    client = _fresh_client()
    login = _login(client)
    access = login.json()["access_token"]
    refresh = client.cookies.get("refresh_token")
    csrf = client.cookies.get("csrf_token")
    auth = {"Authorization": f"Bearer {access}"}

    assert client.post("/api/auth/logout").status_code == 403
    assert client.post("/api/auth/logout", headers={"X-CSRF-Token": "wrong"}).status_code == 403
    assert client.get("/api/auth/me", headers=auth).status_code == 200

    logged_out = client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf})
    assert logged_out.status_code == 200, logged_out.text
    assert logged_out.json()["revoked_sessions"] == 1
    assert client.get("/api/auth/me", headers=auth).status_code == 401

    cleared_refresh = _cookie_header(logged_out, "refresh_token")
    cleared_csrf = _cookie_header(logged_out, "csrf_token")
    assert "Max-Age=0" in cleared_refresh or "expires=Thu, 01 Jan 1970" in cleared_refresh.lower()
    assert "Max-Age=0" in cleared_csrf or "expires=Thu, 01 Jan 1970" in cleared_csrf.lower()
    assert client.cookies.get("refresh_token") is None
    assert client.cookies.get("csrf_token") is None

    old = _fresh_client().post(
        "/api/auth/refresh",
        headers={
            "Cookie": f"refresh_token={refresh}; csrf_token={csrf}",
            "X-CSRF-Token": csrf,
        },
    )
    assert old.status_code == 401

    # Without a refresh cookie logout is still idempotent when CSRF is valid.
    again = _fresh_client().post(
        "/api/auth/logout",
        headers={"Cookie": f"csrf_token={csrf}", "X-CSRF-Token": csrf},
    )
    assert again.status_code == 200
    assert again.json()["revoked_sessions"] == 0


def test_logout_all_devices_revokes_other_sessions():
    first = _fresh_client()
    first_access = _login(first).json()["access_token"]

    second = _fresh_client()
    second_access = _login(second).json()["access_token"]

    csrf = second.cookies.get("csrf_token")
    response = second.post("/api/auth/logout", params={"all_devices": "true"}, headers={"X-CSRF-Token": csrf})
    assert response.status_code == 200
    assert response.json()["revoked_sessions"] >= 2
    assert first.get("/api/auth/me", headers={"Authorization": f"Bearer {first_access}"}).status_code == 401
    assert second.get("/api/auth/me", headers={"Authorization": f"Bearer {second_access}"}).status_code == 401


def test_logout_single_device_keeps_other_session_active():
    first = _fresh_client()
    first_access = _login(first).json()["access_token"]

    second = _fresh_client()
    second_access = _login(second).json()["access_token"]

    csrf = second.cookies.get("csrf_token")
    response = second.post("/api/auth/logout", headers={"X-CSRF-Token": csrf})
    assert response.status_code == 200
    assert response.json()["revoked_sessions"] == 1
    assert second.get("/api/auth/me", headers={"Authorization": f"Bearer {second_access}"}).status_code == 401
    assert first.get("/api/auth/me", headers={"Authorization": f"Bearer {first_access}"}).status_code == 200


def test_refresh_token_is_not_accepted_as_bearer_access_token():
    client = _fresh_client()
    _login(client)
    refresh = client.cookies.get("refresh_token")
    response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {refresh}"})
    assert response.status_code == 401
