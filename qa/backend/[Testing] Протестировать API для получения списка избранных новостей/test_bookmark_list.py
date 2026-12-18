"""Проверки GET /api/bookmarks."""

from datetime import datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.app.security import create_access_token, decode_token
from backend.db.database import SessionLocal
from backend.main import app
from backend.db.models import Bookmark, News, Role, User




def logout_with_cookies(refresh_token, csrf_token):
    fresh = TestClient(app)
    return fresh.post(
        "/api/auth/logout",
        headers={
            "Cookie": f"refresh_token={refresh_token}; csrf_token={csrf_token}",
            "X-CSRF-Token": csrf_token,
        },
    )


@pytest.fixture()
def account_factory(client):
    ids = []

    def create(role="user"):
        response = client.post(
            "/api/auth/register",
            json={"email": f"bookmark_list_{uuid4().hex}@test.local", "password": "Secure123!"},
        )
        assert response.status_code == 201, response.text
        data = response.json()
        user_id = data["user"]["id"]
        ids.append(user_id)
        with SessionLocal() as db:
            db.get(User, user_id).role_id = db.query(Role).filter_by(name=role).one().id
            db.commit()
        return {"id": user_id, "headers": {"Authorization": f"Bearer {data['access_token']}"},
                "access": data["access_token"], "refresh": response.cookies.get("refresh_token"),
                "csrf": response.cookies.get("csrf_token")}

    yield create
    with SessionLocal() as db:
        for user_id in ids:
            db.delete(db.get(User, user_id))
        db.commit()


def active_news_ids(count=5):
    with SessionLocal() as db:
        items = db.query(News).filter(News.content_status == "active", News.canonical_news_id.is_(None)).order_by(News.id).limit(count).all()
        assert len(items) == count
        return [item.id for item in items]


def add_bookmarks(user_id, news_ids, newest_first=True):
    with SessionLocal() as db:
        now = datetime.utcnow()
        for index, news_id in enumerate(news_ids):
            db.add(Bookmark(user_id=user_id, news_id=news_id, created_at=now - timedelta(minutes=index) if newest_first else now + timedelta(minutes=index)))
        db.commit()


def list_bookmarks(client, account):
    response = client.get("/api/bookmarks", headers=account["headers"])
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.parametrize("role", ["user", "premium", "admin"])
def test_list_contract_for_roles(client, account_factory, role):
    account = account_factory(role)
    ids = active_news_ids(2)
    add_bookmarks(account["id"], ids)
    response = client.get("/api/bookmarks", headers=account["headers"])
    assert response.status_code == 200
    items = response.json()
    assert [item["news_id"] for item in items] == ids
    for item in items:
        assert isinstance(item["id"], int)
        assert item["news"]["id"] == item["news_id"]
        assert item["news"]["is_bookmarked"] is True
        assert item["news"]["title"]
        assert item["news"]["original_url"]
        assert item["news"]["source"]
        assert isinstance(item["news"]["tags"], list)
        assert datetime.fromisoformat(item["created_at"])


def test_empty_list_for_new_user(client, account_factory):
    assert list_bookmarks(client, account_factory()) == []


def test_list_requires_auth(client):
    response = client.get("/api/bookmarks")
    assert response.status_code == 401
    assert response.json()["detail"]


@pytest.mark.parametrize("kind", ["malformed", "expired", "refresh", "revoked"])
def test_list_rejects_invalid_access(client, account_factory, kind):
    account = account_factory()
    token = account["access"]
    if kind == "malformed":
        token = "invalid-token"
    elif kind == "expired":
        token = create_access_token(decode_token(token), expires_delta=timedelta(seconds=-60))
    elif kind == "refresh":
        token = account["refresh"]
    elif kind == "revoked":
        assert logout_with_cookies(account["refresh"], account["csrf"]).status_code == 200
    response = client.get("/api/bookmarks", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401


def test_list_is_private_between_users(client, account_factory):
    owner = account_factory()
    other = account_factory("premium")
    ids = active_news_ids(2)
    add_bookmarks(owner["id"], ids)
    assert [item["news_id"] for item in list_bookmarks(client, owner)] == ids
    assert list_bookmarks(client, other) == []


def test_list_order_is_newest_bookmark_first(client, account_factory):
    account = account_factory()
    ids = active_news_ids(4)
    add_bookmarks(account["id"], ids)
    items = list_bookmarks(client, account)
    assert [item["news_id"] for item in items] == ids
    created = [datetime.fromisoformat(item["created_at"]) for item in items]
    assert created == sorted(created, reverse=True)


def test_list_contains_each_bookmark_once(client, account_factory):
    account = account_factory()
    ids = active_news_ids(3)
    add_bookmarks(account["id"], ids)
    items = list_bookmarks(client, account)
    assert len(items) == len(ids)
    assert len({item["id"] for item in items}) == len(ids)
    assert len({item["news_id"] for item in items}) == len(ids)


def test_list_reflects_add_and_remove(client, account_factory):
    account = account_factory()
    ids = active_news_ids(2)
    assert client.post("/api/bookmarks", json={"news_id": ids[0]}, headers=account["headers"]).status_code == 201
    assert [item["news_id"] for item in list_bookmarks(client, account)] == [ids[0]]
    assert client.post("/api/bookmarks", json={"news_id": ids[1]}, headers=account["headers"]).status_code == 201
    assert {item["news_id"] for item in list_bookmarks(client, account)} == set(ids)
    assert client.delete(f"/api/bookmarks/{ids[0]}", headers=account["headers"]).status_code == 200
    assert [item["news_id"] for item in list_bookmarks(client, account)] == [ids[1]]


def test_list_response_has_no_private_user_fields(client, account_factory):
    account = account_factory()
    add_bookmarks(account["id"], active_news_ids(1))
    item = list_bookmarks(client, account)[0]
    assert "user_id" not in item
    assert "password_hash" not in item
    assert "refresh_token_hash" not in item
    assert "password" not in item["news"]


def test_list_news_payload_matches_detail(client, account_factory):
    account = account_factory()
    news_id = active_news_ids(1)[0]
    add_bookmarks(account["id"], [news_id])
    listed_news = list_bookmarks(client, account)[0]["news"]
    detail = client.get(f"/api/news/{news_id}", headers=account["headers"])
    assert detail.status_code == 200
    detail_news = detail.json()
    for field in ("id", "title", "content", "snippet", "original_url", "language_code", "cluster_id", "content_status"):
        assert listed_news[field] == detail_news[field]
    assert listed_news["is_bookmarked"] is True


def test_duplicate_post_does_not_create_duplicate_list_item(client, account_factory):
    account = account_factory()
    news_id = active_news_ids(1)[0]
    for _ in range(3):
        assert client.post("/api/bookmarks", json={"news_id": news_id}, headers=account["headers"]).status_code == 201
    items = list_bookmarks(client, account)
    assert len(items) == 1 and items[0]["news_id"] == news_id
