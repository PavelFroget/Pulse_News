from datetime import timedelta
import re

import pytest
from pydantic import ValidationError

from backend.app.config import Settings
from backend.app.security import create_access_token, decode_token, hash_token
from backend.db.database import SessionLocal
from backend.db.models import UserSession
from backend.main import app


def test_issued_limits_storage_and_safe_reuse_events(client, caplog):
    credentials = {"email": "user@pulsenews.local", "password": "Demo123!"}
    tokens = client.post("/api/auth/login", json=credentials).json()
    access, refresh = tokens["access_token"], tokens["refresh_token"]
    claims = decode_token(access)
    refresh_claims = decode_token(refresh, "refresh")
    assert 0 < claims["exp"] - claims["iat"] <= 900
    assert 0 < refresh_claims["exp"] - refresh_claims["iat"] <= 30 * 86400
    with SessionLocal() as db:
        assert db.get(UserSession, claims["sid"]).refresh_token_hash == hash_token(refresh)
    long_access = decode_token(create_access_token(claims, timedelta(days=1)))
    assert long_access["exp"] - long_access["iat"] <= 900

    rotated = client.post("/api/auth/refresh", json={"refresh_token": refresh})
    assert rotated.status_code == 200
    next_pair = rotated.json()
    headers = {"Authorization": "Bearer " + next_pair["access_token"]}
    assert client.get("/api/auth/me", headers=headers).status_code == 200
    denied = client.post("/api/auth/refresh", json={"refresh_token": refresh})
    assert denied.status_code == 401
    assert client.get("/api/auth/me", headers=headers).status_code == 401
    assert client.post("/api/auth/refresh", json={"refresh_token": next_pair["refresh_token"]}).status_code == 401
    events = [r for r in caplog.records if r.getMessage() == "auth.token.reuse_attempt"]
    assert {r.token_type for r in events} == {"access", "refresh"}
    assert all(r.session_id == claims["sid"] for r in events)
    for secret in (access, refresh, next_pair["access_token"], next_pair["refresh_token"]):
        assert secret not in caplog.text and secret not in denied.text


@pytest.mark.parametrize("config", [
    {"ACCESS_TOKEN_EXPIRE_MINUTES": 16}, {"REFRESH_TOKEN_EXPIRE_DAYS": 31},
    {"ACCESS_TOKEN_EXPIRE_MINUTES": 0},
])
def test_invalid_token_configuration(config):
    with pytest.raises(ValidationError):
        Settings(**config)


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
def test_protected_operations_and_anonymous_feed(client, user_headers, monkeypatch, section):
    from backend.app.config import settings

    monkeypatch.setattr(settings, "DEMO_MODE", False)
    assert client.post("/api/auth/logout", headers=user_headers).status_code == 200
    for path, operations in app.openapi()["paths"].items():
        if path.split("/")[2] not in section:
            continue
        for method, spec in operations.items():
            if not spec.get("security") or (method == "get" and path.startswith("/api/news")):
                continue
            url = re.sub(r"\{[^}]+\}", "1", path)
            for headers in ({}, user_headers):
                assert client.request(method, url, headers=headers).status_code == 401, (method, url)
    feed = client.get("/api/news?limit=50")
    assert feed.status_code == 200
    assert len(feed.json()["items"]) <= 50
    assert all(not story["is_bookmarked"] for story in feed.json()["items"])
    assert client.get("/api/news?limit=51").status_code == 422


def test_production_seed_closes_default_sessions(client, user_headers, monkeypatch):
    from backend.app.config import settings
    from backend.db.seed import disable_default_demo_accounts, seed_database

    monkeypatch.setattr(settings, "DEMO_MODE", False)
    # The rollback keeps the shared seeded QA accounts available to other tests.
    with SessionLocal() as db:
        disable_default_demo_accounts(db)
        db.flush()
        session_id = decode_token(user_headers["Authorization"].split()[1])["sid"]
        session = db.get(UserSession, session_id)
        assert not session.is_active and session.refresh_token_hash == ""
        assert session.user.status == "inactive"
        db.rollback()

    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from backend.db.database import Base

    engine = create_engine("sqlite://")
    try:
        Base.metadata.create_all(engine)
        with Session(engine) as db:
            assert seed_database(db)["users"] == 0
    finally:
        engine.dispose()


def test_auth_validation_keeps_credentials_private(client, caplog):
    marker = "sensitive-qa-marker"
    response = client.post("/api/auth/refresh", json={"refresh_token": [marker]})
    assert response.status_code == 422
    assert marker not in response.text and marker not in caplog.text


def test_production_requires_private_signing_key():
    with pytest.raises(RuntimeError, match="private SECRET_KEY"):
        Settings(DEMO_MODE=False, SECRET_KEY="short")
