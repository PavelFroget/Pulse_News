from datetime import timedelta
import re

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.app.config import Settings
from backend.app.security import create_access_token, decode_token, hash_token
from backend.db.database import SessionLocal
from backend.db.models import UserSession
from backend.main import app

USER_PASSWORD = "PnUser!7Kx9mQ2v"


def test_issued_limits_storage_and_safe_reuse_events(client, caplog):
    browser = TestClient(app)
    login = browser.post(
        "/api/auth/login",
        json={"email": "user@pulsenews.local", "password": USER_PASSWORD},
    )
    assert login.status_code == 200, login.text
    tokens = login.json()
    assert "refresh_token" not in tokens
    assert "refresh_token" not in login.text
    access = tokens["access_token"]
    refresh = browser.cookies.get("refresh_token")
    csrf = browser.cookies.get("csrf_token")
    assert refresh and csrf

    claims = decode_token(access)
    refresh_claims = decode_token(refresh, "refresh")
    assert 0 < claims["exp"] - claims["iat"] <= 900
    assert 0 < refresh_claims["exp"] - refresh_claims["iat"] <= 30 * 86400
    with SessionLocal() as db:
        assert db.get(UserSession, claims["sid"]).refresh_token_hash == hash_token(refresh)
    long_access = decode_token(create_access_token(claims, timedelta(days=1)))
    assert long_access["exp"] - long_access["iat"] <= 900

    rotated = browser.post("/api/auth/refresh", headers={"X-CSRF-Token": csrf})
    assert rotated.status_code == 200, rotated.text
    next_pair = rotated.json()
    assert "refresh_token" not in next_pair
    next_refresh = browser.cookies.get("refresh_token")
    next_csrf = browser.cookies.get("csrf_token")
    assert next_refresh and next_refresh != refresh
    assert next_csrf and next_csrf != csrf
    headers = {"Authorization": "Bearer " + next_pair["access_token"]}
    assert browser.get("/api/auth/me", headers=headers).status_code == 200

    denied = TestClient(app).post(
        "/api/auth/refresh",
        headers={
            "Cookie": f"refresh_token={refresh}; csrf_token={csrf}",
            "X-CSRF-Token": csrf,
        },
    )
    assert denied.status_code == 401
    assert browser.get("/api/auth/me", headers=headers).status_code == 401
    after_replay = TestClient(app).post(
        "/api/auth/refresh",
        headers={
            "Cookie": f"refresh_token={next_refresh}; csrf_token={next_csrf}",
            "X-CSRF-Token": next_csrf,
        },
    )
    assert after_replay.status_code == 401
    events = [r for r in caplog.records if r.getMessage() == "auth.token.reuse_attempt"]
    assert {r.token_type for r in events} == {"access", "refresh"}
    assert all(r.session_id == claims["sid"] for r in events)
    for secret in (access, refresh, next_pair["access_token"], next_refresh):
        assert secret not in caplog.text and secret not in denied.text


@pytest.mark.parametrize("config", [
    {"ACCESS_TOKEN_EXPIRE_MINUTES": 16}, {"REFRESH_TOKEN_EXPIRE_DAYS": 31},
    {"ACCESS_TOKEN_EXPIRE_MINUTES": 0},
])
def test_invalid_token_configuration(config):
    with pytest.raises(ValidationError):
        Settings(**config, _env_file=None)


def test_foreign_personal_resources(client, user_headers, premium_headers):
    owner = client.get("/api/auth/me", headers=user_headers).json()["id"]
    for path in ("auth/me", "auth/sessions", "bookmarks", "users/preferences", "users/saved-filters"):
        assert client.get("/api/" + path, headers=premium_headers, params={"user_id": owner}).status_code == 403
    before = client.get("/api/users/preferences", headers=user_headers).json()
    assert client.put("/api/users/preferences", headers=premium_headers, json={
        "user_id": owner, "favorite_tags": [55],
    }).status_code == 403
    assert client.get("/api/users/preferences", headers=user_headers).json() == before
    path = "/api/users/saved-filters"
    item = client.post(path, headers=user_headers, json={"name": "private", "filter_payload": {}})
    assert item.status_code == 201
    foreign = f"{path}/{item.json()['id']}"
    assert client.delete(foreign, headers=premium_headers).status_code == 403
    assert item.json() not in client.get(path, headers=premium_headers).json()
    assert client.delete(foreign, headers=user_headers).status_code == 204


@pytest.mark.parametrize("section", [
    ("auth", "users", "bookmarks"), ("categories", "sources", "tags", "regions", "languages"),
    ("news", "parser", "admin"),
])
def test_protected_operations_and_anonymous_feed(client, user_headers, section):
    assert client.post("/api/auth/logout", headers=user_headers).status_code == 200
    for path, operations in app.openapi()["paths"].items():
        if path.split("/")[2] not in section:
            continue
        for method, spec in operations.items():
            if not spec.get("security") or (method == "get" and path.startswith("/api/news")):
                continue
            url = re.sub(r"\{[^}]+\}", "1", path)
            if path == "/api/auth/logout":
                assert client.request(method, url).status_code == 403
                assert client.request(method, url, headers=user_headers).status_code == 200
                continue
            for headers in ({}, user_headers):
                assert client.request(method, url, headers=headers).status_code == 401, (method, url)
    feed = client.get("/api/news?limit=50")
    assert feed.status_code == 200
    assert len(feed.json()["items"]) <= 50
    assert all(not story["is_bookmarked"] for story in feed.json()["items"])
    assert client.get("/api/news?limit=51").status_code == 422


def test_seed_database_does_not_create_user_accounts():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from backend.db.database import Base
    from backend.db.seed import seed_database

    engine = create_engine("sqlite://")
    try:
        Base.metadata.create_all(engine)
        with Session(engine) as db:
            assert seed_database(db)["users"] == 0
    finally:
        engine.dispose()


def test_auth_validation_keeps_credentials_private(client, caplog):
    marker = "sensitive-qa-marker"
    response = client.post(
        "/api/auth/login",
        json={"email": "user@pulsenews.local", "password": {"secret": marker}},
    )
    assert response.status_code == 422
    assert marker not in response.text and marker not in caplog.text


def test_production_requires_private_signing_key():
    with pytest.raises(RuntimeError, match="private SECRET_KEY"):
        Settings(ENV="production", SECRET_KEY="short", _env_file=None)
