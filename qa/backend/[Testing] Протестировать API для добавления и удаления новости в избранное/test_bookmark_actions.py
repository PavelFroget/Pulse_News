"""Добавление и удаление избранного: роли, повторные запросы и изоляция."""

from datetime import timedelta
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
        response = client.post("/api/auth/register", json={"email": f"bookmark_{uuid4().hex}@test.local", "password": "Secure123!"})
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


@pytest.fixture()
def news_id():
    with SessionLocal() as db:
        return db.query(News).filter(News.content_status == "active", News.canonical_news_id.is_(None)).first().id


@pytest.mark.parametrize("role", ["user", "premium", "admin"])
def test_add_remove_lifecycle_for_roles(client, account_factory, news_id, role):
    account = account_factory(role)
    headers = account["headers"]
    assert client.get("/api/bookmarks", headers=headers).json() == []
    assert client.get(f"/api/news/{news_id}", headers=headers).json()["is_bookmarked"] is False
    response = client.post("/api/bookmarks", json={"news_id": news_id}, headers=headers)
    assert response.status_code == 201
    data = response.json()
    assert data["created"] is True and isinstance(data["id"], int)
    assert data["message"] == "Добавлено в закладки"
    with SessionLocal() as db:
        record = db.query(Bookmark).filter_by(user_id=account["id"], news_id=news_id).one()
        assert record.id == data["id"]
    listed = client.get("/api/bookmarks", headers=headers)
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    item = listed.json()[0]
    assert item["id"] == data["id"] and item["news_id"] == news_id
    assert item["news"]["id"] == news_id and item["news"]["is_bookmarked"] is True
    assert client.get(f"/api/news/{news_id}", headers=headers).json()["is_bookmarked"] is True
    response = client.delete(f"/api/bookmarks/{news_id}", headers=headers)
    assert response.status_code == 200
    assert response.json() == {"message": "Удалено из закладок"}
    assert client.get("/api/bookmarks", headers=headers).json() == []
    assert client.get(f"/api/news/{news_id}", headers=headers).json()["is_bookmarked"] is False
    with SessionLocal() as db:
        assert db.query(Bookmark).filter_by(user_id=account["id"], news_id=news_id).count() == 0


def test_repeated_add_does_not_duplicate(client, account_factory, news_id):
    account = account_factory()
    responses = [client.post("/api/bookmarks", json={"news_id": news_id}, headers=account["headers"]) for _ in range(3)]
    assert all(response.status_code == 201 for response in responses)
    assert [response.json()["created"] for response in responses] == [True, False, False]
    assert len({response.json()["id"] for response in responses}) == 1
    with SessionLocal() as db:
        assert db.query(Bookmark).filter_by(user_id=account["id"], news_id=news_id).count() == 1


def test_delete_missing_and_repeat_delete(client, account_factory, news_id):
    account = account_factory()
    headers = account["headers"]
    assert client.delete(f"/api/bookmarks/{news_id}", headers=headers).status_code == 404
    assert client.post("/api/bookmarks", json={"news_id": news_id}, headers=headers).status_code == 201
    assert client.delete(f"/api/bookmarks/{news_id}", headers=headers).status_code == 200
    response = client.delete(f"/api/bookmarks/{news_id}", headers=headers)
    assert response.status_code == 404
    assert response.json() == {"detail": "Закладка не найдена"}


def test_can_add_again_after_removal(client, account_factory, news_id):
    account = account_factory()
    for _ in range(2):
        response = client.post("/api/bookmarks", json={"news_id": news_id}, headers=account["headers"])
        assert response.status_code == 201 and response.json()["created"] is True
        assert client.delete(f"/api/bookmarks/{news_id}", headers=account["headers"]).status_code == 200


@pytest.mark.parametrize("role", ["user", "premium", "admin"])
def test_bookmarks_are_personal(client, account_factory, news_id, role):
    owner, other = account_factory(), account_factory(role)
    assert client.post("/api/bookmarks", json={"news_id": news_id}, headers=owner["headers"]).status_code == 201
    assert client.get("/api/bookmarks", headers=other["headers"]).json() == []
    response = client.delete(f"/api/bookmarks/{news_id}", headers=other["headers"], params={"user_id": owner["id"]})
    assert response.status_code == 403
    assert len(client.get("/api/bookmarks", headers=owner["headers"]).json()) == 1
    assert client.post("/api/bookmarks", json={"news_id": news_id, "user_id": owner["id"]}, headers=other["headers"]).status_code == 403
    assert client.post("/api/bookmarks", json={"news_id": news_id}, headers=other["headers"]).status_code == 201
    assert client.delete(f"/api/bookmarks/{news_id}", headers=other["headers"]).status_code == 200
    with SessionLocal() as db:
        assert db.query(Bookmark).filter_by(user_id=owner["id"], news_id=news_id).count() == 1
        assert db.query(Bookmark).filter_by(user_id=other["id"], news_id=news_id).count() == 0


@pytest.mark.parametrize("action", ["add", "delete"])
@pytest.mark.parametrize("kind", ["missing", "malformed", "expired", "refresh", "revoked"])
def test_actions_require_valid_access(client, account_factory, news_id, action, kind):
    account = account_factory()
    if action == "delete":
        assert client.post("/api/bookmarks", json={"news_id": news_id}, headers=account["headers"]).status_code == 201
    token = account["access"]
    if kind == "malformed":
        token = "invalid"
    elif kind == "expired":
        token = create_access_token(decode_token(token), expires_delta=timedelta(seconds=-60))
    elif kind == "refresh":
        token = account["refresh"]
    elif kind == "revoked":
        assert logout_with_cookies(account["refresh"], account["csrf"]).status_code == 200
    headers = {} if kind == "missing" else {"Authorization": f"Bearer {token}"}
    response = (client.post("/api/bookmarks", json={"news_id": news_id}, headers=headers) if action == "add"
                else client.delete(f"/api/bookmarks/{news_id}", headers=headers))
    assert response.status_code == 401
    with SessionLocal() as db:
        assert db.query(Bookmark).filter_by(user_id=account["id"], news_id=news_id).count() == (1 if action == "delete" else 0)


@pytest.mark.parametrize("payload", [{}, {"news_id": None}, {"news_id": "bad"}, {"news_id": []}])
def test_add_rejects_invalid_payload(client, account_factory, payload):
    account = account_factory()
    response = client.post("/api/bookmarks", json=payload, headers=account["headers"])
    assert response.status_code == 422
    with SessionLocal() as db:
        assert db.query(Bookmark).filter_by(user_id=account["id"]).count() == 0


def test_add_nonexistent_news(client, account_factory):
    account = account_factory()
    response = client.post("/api/bookmarks", json={"news_id": 999999999}, headers=account["headers"])
    assert response.status_code == 404
    assert response.json() == {"detail": "Новость не найдена"}
    assert client.get("/api/bookmarks", headers=account["headers"]).json() == []


def test_delete_rejects_non_numeric_id(client, account_factory):
    account = account_factory()
    assert client.delete("/api/bookmarks/invalid", headers=account["headers"]).status_code == 422


def test_removal_keeps_news_and_other_bookmarks(client, account_factory, news_id):
    account = account_factory()
    with SessionLocal() as db:
        second_id = db.query(News).filter(News.id != news_id, News.content_status == "active").first().id
    for item_id in (news_id, second_id):
        assert client.post("/api/bookmarks", json={"news_id": item_id}, headers=account["headers"]).status_code == 201
    assert client.delete(f"/api/bookmarks/{news_id}", headers=account["headers"]).status_code == 200
    items = client.get("/api/bookmarks", headers=account["headers"]).json()
    assert [item["news_id"] for item in items] == [second_id]
    with SessionLocal() as db:
        assert db.get(News, news_id) is not None
