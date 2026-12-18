import pytest
from fastapi import Depends, FastAPI

from backend.app.config import settings
from backend.app.security import PULSE_AUTH_HEADER, PulseNewsBearer, access_token_scheme
from backend.main import app


@pytest.fixture
def cloud_client(client, monkeypatch):
    monkeypatch.setattr(settings, "USE_PULSE_HEADER", True)
    monkeypatch.setitem(app.dependency_overrides, access_token_scheme, PulseNewsBearer())
    return client


def test_cloud_bearer_is_declared_in_swagger():
    docs_app = FastAPI()
    docs_app.get("/identity", dependencies=[Depends(PulseNewsBearer())])(lambda: {})
    schema = docs_app.openapi()
    bearer = schema["components"]["securitySchemes"]["PulseNewsBearer"]
    assert bearer["type"] == "apiKey"
    assert bearer["in"] == "header"
    assert bearer["name"] == PULSE_AUTH_HEADER


def test_cloud_bearer_authenticates_without_iam(cloud_client, user_headers):
    header = {PULSE_AUTH_HEADER: user_headers["Authorization"]}
    me = cloud_client.get("/api/auth/me", headers=header)
    assert me.status_code == 200
    assert me.json()["role"]["name"] == "user"
    assert cloud_client.get("/api/auth/me", headers=user_headers).status_code == 200
    assert cloud_client.get("/api/auth/me", headers={PULSE_AUTH_HEADER: "Bearer invalid"}).status_code == 401
    assert cloud_client.post("/api/auth/logout", headers=header).status_code == 200
    assert cloud_client.get("/api/auth/me", headers=header).status_code == 401


def test_token_header_keeps_requests_out_of_anonymous_cache(cloud_client, user_headers, monkeypatch):
    monkeypatch.setattr(settings, "FEED_CACHE_TTL_SECONDS", 10)
    monkeypatch.setattr(app.state, "default_feed", None, raising=False)
    assert cloud_client.get("/api/news").headers["X-Feed-Cache"] == "MISS"
    assert cloud_client.get("/api/news").headers["X-Feed-Cache"] == "HIT"
    for value in (user_headers["Authorization"], "Bearer invalid"):
        feed = cloud_client.get("/api/news", headers={PULSE_AUTH_HEADER: value})
        assert feed.status_code == 200
        assert "X-Feed-Cache" not in feed.headers
