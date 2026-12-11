import secrets

from backend.app import user_rate_limit
from backend.app.config import settings


def test_user_quota_is_shared_by_sessions(client, monkeypatch):
    monkeypatch.setattr(settings, "API_RATE_LIMIT_ENABLED", True)
    now = 10_000
    monkeypatch.setattr(user_rate_limit, "time", lambda: now)
    payload = {"email": f"{secrets.token_hex(8)}@example.invalid", "password": secrets.token_urlsafe(24) + "Aa1!"}
    signup = client.post("/api/auth/register", json=payload)
    login = client.post("/api/auth/login", json=payload)
    assert signup.status_code == 201 and login.status_code == 200

    def headers(response):
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    for _ in range(60):
        assert client.get("/api/auth/me", headers=headers(signup)).status_code == 200
    now += 1
    response = client.get("/api/news", headers=headers(login))
    assert response.status_code == 429
    assert response.headers["Retry-After"] == "59"
    assert client.get("/api/news").status_code == 200
    now += 59
    assert client.get("/api/auth/me", headers=headers(login)).status_code == 200


def test_cache_only_serves_default_anonymous_feed(anon_client, user_headers, monkeypatch):
    monkeypatch.setattr(settings, "FEED_CACHE_TTL_SECONDS", 10)
    first = anon_client.get("/api/news")
    second = anon_client.get("/api/news")
    assert first.status_code == second.status_code == 200
    assert first.headers["X-Feed-Cache"] == "MISS"
    assert second.headers["X-Feed-Cache"] == "HIT"
    assert first.json() == second.json()
    assert "X-Feed-Cache" not in anon_client.get("/api/news?limit=1").headers
    assert "X-Feed-Cache" not in anon_client.get("/api/news", headers=user_headers).headers
