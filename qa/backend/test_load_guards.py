import secrets

from backend.api import news
from backend.app import user_rate_limit
from backend.app.config import settings
from backend.db.database import get_db
from backend.db.session import DatabaseUnavailable
from backend.main import app


def test_user_quota_is_shared_by_sessions(client, monkeypatch):
    monkeypatch.setattr(settings, "API_RATE_LIMIT_ENABLED", True)
    monkeypatch.setattr(settings, "FEED_CACHE_TTL_SECONDS", 10)
    monkeypatch.setattr(app.state, "default_feed", None, raising=False)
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
    assert client.get("/api/news").headers["X-Feed-Cache"] == "MISS"
    response = client.get("/api/news", headers=headers(login))
    assert response.status_code == 429
    assert response.headers["Retry-After"] == "59"
    assert client.get("/api/news").headers["X-Feed-Cache"] == "HIT"
    now += 59
    assert client.get("/api/auth/me", headers=headers(login)).status_code == 200


def test_cache_only_serves_default_anonymous_feed(anon_client, user_headers, monkeypatch):
    monkeypatch.setattr(settings, "FEED_CACHE_TTL_SECONDS", 10)
    monkeypatch.setattr(app.state, "default_feed", None, raising=False)
    first = anon_client.get("/api/news")
    second = anon_client.get("/api/news")
    assert first.status_code == second.status_code == 200
    assert first.headers["X-Feed-Cache"] == "MISS"
    assert second.headers["X-Feed-Cache"] == "HIT"
    assert first.content == second.content
    assert first.headers["content-type"] == second.headers["content-type"]
    assert anon_client.get("/api/news?page=1").headers["X-Feed-Cache"] == "HIT"
    assert anon_client.get("/api/news?limit=0").status_code == 422
    assert anon_client.get("/api/news?unknown=1").status_code == 422
    assert "X-Feed-Cache" not in anon_client.get("/api/news?limit=1").headers
    assert "X-Feed-Cache" not in anon_client.get("/api/news", headers={"Authorization": ""}).headers
    assert "X-Feed-Cache" not in anon_client.get("/api/news", headers=user_headers).headers


def test_default_feed_hit_skips_db_but_respects_ttl_and_startup(anon_client, monkeypatch):
    monkeypatch.setattr(settings, "FEED_CACHE_TTL_SECONDS", 10)
    monkeypatch.setattr(app.state, "default_feed", None, raising=False)
    now = 100
    monkeypatch.setattr(news, "monotonic", lambda: now)
    assert anon_client.get("/api/news").headers["X-Feed-Cache"] == "MISS"

    def unavailable():
        raise DatabaseUnavailable()

    monkeypatch.setitem(app.dependency_overrides, get_db, unavailable)
    assert anon_client.get("/api/news").headers["X-Feed-Cache"] == "HIT"
    assert anon_client.get("/api/news?limit=1").status_code == 503
    initializing = app.state.initializing
    app.state.initializing = True
    try:
        assert anon_client.get("/api/news").status_code == 503
    finally:
        app.state.initializing = initializing
    now += 10
    assert anon_client.get("/api/news").status_code == 503
