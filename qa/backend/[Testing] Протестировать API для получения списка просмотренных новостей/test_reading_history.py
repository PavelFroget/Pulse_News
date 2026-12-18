"""Интеграционные проверки GET /api/users/history."""

from datetime import datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.app.security import create_access_token, decode_token
from backend.db.database import SessionLocal
from backend.main import app
from backend.db.models import News, Role, User, ViewHistory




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
        response = client.post("/api/auth/register", json={
            "email": f"history_{uuid4().hex}@test.local", "password": "Secure123!", "consent": True,
        })
        assert response.status_code == 201, response.text
        data = response.json()
        ids.append(data["user"]["id"])
        with SessionLocal() as db:
            db.get(User, ids[-1]).role_id = db.query(Role).filter_by(name=role).one().id
            db.commit()
        return {"id": ids[-1], "headers": {"Authorization": f"Bearer {data['access_token']}"},
                "access": data["access_token"], "refresh": response.cookies.get("refresh_token"),
                "csrf": response.cookies.get("csrf_token")}

    yield create
    with SessionLocal() as db:
        for user_id in ids:
            db.delete(db.get(User, user_id))
        db.commit()


def add_history(user_id, indexes):
    """indexes — индексы новостей; первый элемент — самый свежий просмотр."""
    with SessionLocal() as db:
        news = db.query(News).filter(News.content_status == "active", News.canonical_news_id.is_(None)).order_by(News.id).limit(max(indexes) + 1).all()
        assert len(news) > max(indexes)
        now = datetime.utcnow()
        for position, index in enumerate(indexes):
            db.add(ViewHistory(user_id=user_id, news_id=news[index].id, viewed_at=now - timedelta(minutes=position)))
        db.commit()
        return [news[index].id for index in indexes]


def get_history(client, account, params=None):
    response = client.get("/api/users/history", headers=account["headers"], params=params or {})
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.parametrize("role", ["user", "premium", "admin"])
def test_history_contract_for_roles(client, account_factory, role):
    account = account_factory(role)
    ids = add_history(account["id"], [0])
    items = get_history(client, account)
    assert len(items) == 1
    item = items[0]
    assert item["id"] == ids[0]
    with SessionLocal() as db:
        news = db.get(News, ids[0])
        assert item["title"] == news.title
        assert item["content"] == news.content
        assert item["snippet"] == news.snippet
        assert item["original_url"] == news.original_url
        assert item["source"]["id"] == news.source_id
        assert {tag["id"] for tag in item["tags"]} == {tag.id for tag in news.tags}
    assert datetime.fromisoformat(item["published_at"])
    assert isinstance(item["views_count"], int)
    assert isinstance(item["is_explicit"], bool)


def test_empty_history(client, account_factory):
    assert get_history(client, account_factory()) == []


def test_history_is_ordered_by_latest_view(client, account_factory):
    account = account_factory()
    expected = add_history(account["id"], [2, 0, 1])
    assert [item["id"] for item in get_history(client, account)] == expected


def test_history_deduplicates_and_keeps_latest_position(client, account_factory):
    account = account_factory()
    rows = add_history(account["id"], [1, 0, 1, 2, 0])
    assert [item["id"] for item in get_history(client, account)] == [rows[0], rows[1], rows[3]]


@pytest.mark.parametrize("role", ["user", "premium", "admin"])
def test_history_is_private_for_roles(client, account_factory, role):
    own, other = account_factory(role), account_factory()
    own_ids = add_history(own["id"], [0])
    other_ids = add_history(other["id"], [1])
    assert client.get("/api/users/history", headers=own["headers"], params={"user_id": other["id"]}).status_code == 403
    assert [item["id"] for item in get_history(client, own)] == own_ids
    assert [item["id"] for item in get_history(client, other)] == other_ids


@pytest.mark.parametrize("kind", ["missing", "malformed", "expired", "refresh", "revoked"])
def test_history_requires_valid_access(client, account_factory, kind):
    account = account_factory()
    token = account["access"]
    if kind == "malformed":
        token = "invalid-jwt"
    elif kind == "expired":
        token = create_access_token(decode_token(token), expires_delta=timedelta(seconds=-60))
    elif kind == "refresh":
        token = account["refresh"]
    elif kind == "revoked":
        assert logout_with_cookies(account["refresh"], account["csrf"]).status_code == 200
    response = client.get("/api/users/history", headers={} if kind == "missing" else {"Authorization": f"Bearer {token}"})
    assert response.status_code == 401
    assert response.json()["detail"]


@pytest.mark.parametrize("limit", [0, 1, 3])
def test_history_explicit_limit(client, account_factory, limit):
    account = account_factory()
    expected = add_history(account["id"], [0, 1, 2, 3, 4])
    assert [item["id"] for item in get_history(client, account, {"limit": limit})] == expected[:limit]


def test_history_default_limit(client, account_factory):
    account = account_factory()
    expected = add_history(account["id"], list(range(55)))
    assert [item["id"] for item in get_history(client, account)] == expected[:50]


@pytest.mark.parametrize("limit", [200, 500])
def test_history_caps_raw_rows_at_200(client, account_factory, limit):
    account = account_factory()
    # 205 строк: 200 просмотров A и 5 более старых просмотров B.
    ids = add_history(account["id"], [0] * 200 + [1] * 5)
    assert [item["id"] for item in get_history(client, account, {"limit": limit})] == [ids[0]]


def test_history_rejects_non_numeric_limit(client, account_factory):
    account = account_factory()
    response = client.get("/api/users/history?limit=bad", headers=account["headers"])
    assert response.status_code == 422
    assert response.json()["detail"]


def test_viewed_news_appears_in_history_without_read_side_effects(client, account_factory):
    account = account_factory()
    with SessionLocal() as db:
        news_id = db.query(News).filter_by(content_status="active").first().id
    response = client.get(f"/api/news/{news_id}", headers=account["headers"])
    assert response.status_code == 200
    before_views = response.json()["views_count"]
    for _ in range(2):
        assert [item["id"] for item in get_history(client, account)] == [news_id]
    with SessionLocal() as db:
        assert db.get(News, news_id).views_count == before_views
        assert db.query(ViewHistory).filter_by(user_id=account["id"]).count() == 1
