import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import insert

from backend.api import news as news_api
from backend.db.database import SessionLocal
from backend.db.models import Bookmark, News, Payment, SavedFilter, ViewHistory
from backend.main import app

BOOKMARKS = "/api/bookmarks"
HISTORY = "/api/users/history"
PREFS = "/api/users/preferences"
FILTERS = "/api/users/saved-filters"
SUBSCRIPTION = "/api/subscriptions/me"


class StaleHistoryReturned(AssertionError):
    """QA68-BE-01: an expired reading-history entry is still visible."""


class ExcessFilterTagsAccepted(AssertionError):
    """QA68-BE-02: the API persists a filter with more than 50 tags."""


def get_json(client, path, headers):
    response = client.get(path, headers=headers)
    assert response.status_code == 200
    return response.json()


def test_account_data_survives_logout_login_and_role_change(client, admin_headers, account_factory, news_factory, entity_factory):
    user_id, credentials, headers = account_factory()
    _, _, other = account_factory()
    news_id = news_factory()
    tag_id = entity_factory("tags")["id"]
    assert get_json(client, "/api/auth/me", headers)["email"] == credentials["email"]
    for path in (BOOKMARKS, HISTORY, FILTERS):
        assert get_json(client, path, headers) == []
    assert get_json(client, PREFS, headers)["favorite_tags"] == []

    prefs = client.put(PREFS, headers=headers, json={"favorite_tags": [tag_id]})
    assert prefs.status_code == 200
    payload = {"tags": [tag_id], "query": "Синхронизация"}
    saved = client.post(FILTERS, headers=headers, json={"name": "QA68", "filter_payload": payload})
    assert saved.status_code == 201
    assert json.loads(saved.json()["filter_payload"]) == payload
    assert client.post(BOOKMARKS, headers=headers, json={"news_id": news_id}).status_code == 201
    assert client.get(f"/api/news/{news_id}", headers=headers).status_code == 200
    assert client.post("/api/auth/logout", headers=headers).status_code == 200

    with TestClient(app) as new_session:
        login = new_session.post("/api/auth/login", json=credentials)
        assert login.status_code == 200
        assert login.json()["user"]["id"] == user_id
        current = {"Authorization": f"Bearer {login.json()['access_token']}"}

        for role in ("premium", "user"):
            assert client.put(f"/api/admin/users/{user_id}", headers=admin_headers, json={"role": role}).status_code == 200
            assert get_json(new_session, "/api/auth/me", current)["role"]["name"] == role
            assert get_json(new_session, PREFS, current) == prefs.json()
            assert get_json(new_session, FILTERS, current) == [saved.json()]
            assert [row["id"] for row in get_json(new_session, HISTORY, current)] == [news_id]
            assert [row["news_id"] for row in get_json(new_session, BOOKMARKS, current)] == [news_id]

    for path in (BOOKMARKS, HISTORY, FILTERS):
        assert get_json(client, path, other) == []
    assert get_json(client, PREFS, other)["favorite_tags"] == []


@pytest.mark.parametrize("seconds, expected", [(29, 1), (30, 1), (31, 2)])
def test_history_deduplication_boundary(client, account_factory, news_factory, monkeypatch, seconds, expected):
    user_id, _, headers = account_factory()
    news_id = news_factory()
    now = datetime.now(UTC).replace(tzinfo=None)

    class FixedClock(datetime):
        @classmethod
        def utcnow(cls):
            return now

    monkeypatch.setattr(news_api, "datetime", FixedClock)
    with SessionLocal.begin() as db:
        db.add(ViewHistory(user_id=user_id, news_id=news_id, viewed_at=now - timedelta(seconds=seconds)))
    assert client.get(f"/api/news/{news_id}", headers=headers).status_code == 200
    with SessionLocal() as db:
        assert db.query(ViewHistory).filter_by(user_id=user_id, news_id=news_id).count() == expected
    assert [row["id"] for row in get_json(client, HISTORY, headers)] == [news_id]


@pytest.mark.xfail(strict=True, raises=StaleHistoryReturned, reason="QA68-BE-01: history older than 90 days is visible")
def test_history_excludes_entries_older_than_90_days(client, account_factory, news_factory):
    user_id, _, headers = account_factory()
    valid_id, expired_id = news_factory(), news_factory()
    now = datetime.now(UTC).replace(tzinfo=None)
    with SessionLocal.begin() as db:
        db.add_all([
            ViewHistory(user_id=user_id, news_id=news_id, viewed_at=now - timedelta(days=age))
            for news_id, age in [(valid_id, 89), (expired_id, 91)]
        ])
    ids = {row["id"] for row in get_json(client, HISTORY, headers)}
    assert valid_id in ids
    if expired_id in ids:
        raise StaleHistoryReturned("GET history returned the 91-day entry alongside the 89-day control")
    assert ids == {valid_id}


def test_bookmark_limit_delete_and_readd(client, account_factory, entity_factory, news_factory):
    user_id, _, headers = account_factory()
    source_id = entity_factory("sources")["id"]
    first, overflow = news_factory(source_id=source_id), news_factory(source_id=source_id)
    marker = uuid4().hex
    with SessionLocal.begin() as db:
        rows = [
            {"source_id": source_id, "title": "QA68 quota fixture", "original_url": f"https://example.invalid/{marker}/{i}",
             "content_hash": f"{marker}-{i}", "published_at": datetime.now(UTC).replace(tzinfo=None)}
            for i in range(999)
        ]
        ids = db.scalars(insert(News).returning(News.id), rows).all()
        db.execute(insert(Bookmark), [{"user_id": user_id, "news_id": news_id} for news_id in ids])
    try:
        assert client.post(BOOKMARKS, headers=headers, json={"news_id": first}).status_code == 201
        assert client.post(BOOKMARKS, headers=headers, json={"news_id": overflow}).status_code == 409
        with SessionLocal() as db:
            assert db.query(Bookmark).filter_by(user_id=user_id).count() == 1000
            assert not db.query(Bookmark).filter_by(user_id=user_id, news_id=overflow).count()
        assert client.delete(f"{BOOKMARKS}/{first}", headers=headers).status_code == 200
        assert client.post(BOOKMARKS, headers=headers, json={"news_id": first}).status_code == 201
        with SessionLocal() as db:
            assert db.query(Bookmark).filter_by(user_id=user_id).count() == 1000
    finally:
        with SessionLocal.begin() as db:
            db.query(Bookmark).filter_by(user_id=user_id).delete()
            db.query(News).filter_by(source_id=source_id).filter(News.id.not_in([first, overflow])).delete(synchronize_session=False)


def test_concurrent_bookmarks_for_distinct_news_both_persist(client, account_factory, news_factory):
    _, _, headers = account_factory()
    ids = {news_factory(), news_factory()}
    barrier = Barrier(2)

    def add(news_id):
        with TestClient(app) as session:
            barrier.wait(timeout=10)
            response = session.post(BOOKMARKS, headers=headers, json={"news_id": news_id})
            return response.status_code, response.json().get("created")

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(add, ids)) == [(201, True), (201, True)]
    assert {row["news_id"] for row in get_json(client, BOOKMARKS, headers)} == ids


def test_preferences_limit_rejects_partial_update_and_allows_clear(client, account_factory):
    _, _, headers = account_factory()
    tags = list(range(1, 51))
    initial = client.put(PREFS, headers=headers, json={"favorite_tags": tags, "muted_sources": [1]})
    assert initial.status_code == 200 and initial.json()["favorite_tags"] == tags
    assert client.put(PREFS, headers=headers, json={"favorite_tags": tags + [51]}).status_code == 400
    rejected = client.put(PREFS, headers=headers, json={"favorite_tags": [2], "muted_sources": list(range(1, 202))})
    assert rejected.status_code == 400
    assert get_json(client, PREFS, headers) == initial.json()
    assert client.put(PREFS, headers=headers, json={"favorite_tags": [], "muted_sources": []}).status_code == 200
    cleared = get_json(client, PREFS, headers)
    assert cleared["favorite_tags"] == cleared["muted_sources"] == []


def test_saved_filter_limit_and_reuse_of_freed_slot(client, account_factory):
    _, _, headers = account_factory()
    assert client.post(FILTERS, headers=headers, json={"name": "", "filter_payload": {}}).status_code == 422
    ids = set()
    for i in range(20):
        response = client.post(FILTERS, headers=headers, json={"name": f"QA68 {i}", "filter_payload": {}})
        assert response.status_code == 201
        ids.add(response.json()["id"])
    excess = {"name": "QA68 overflow", "filter_payload": {}}
    assert client.post(FILTERS, headers=headers, json=excess).status_code == 400
    assert {row["id"] for row in get_json(client, FILTERS, headers)} == ids
    deleted_id = ids.pop()
    assert client.delete(f"{FILTERS}/{deleted_id}", headers=headers).status_code == 204
    replacement = client.post(FILTERS, headers=headers, json=excess)
    assert replacement.status_code == 201
    assert {row["id"] for row in get_json(client, FILTERS, headers)} == ids | {replacement.json()["id"]}


@pytest.mark.xfail(strict=True, raises=ExcessFilterTagsAccepted, reason="QA68-BE-02: saved filter accepts 51 tags")
def test_saved_filter_enforces_fifty_tag_limit(client, account_factory):
    user_id, _, headers = account_factory()
    tags = list(range(1, 52))
    payload = {"name": "QA68 maximum", "filter_payload": {"tags": tags[:50]}}
    valid = client.post(FILTERS, headers=headers, json=payload)
    assert valid.status_code == 201 and json.loads(valid.json()["filter_payload"]) == payload["filter_payload"]
    too_many = client.post(FILTERS, headers=headers, json={"name": "QA68 excessive tags", "filter_payload": {"tags": tags}})
    with SessionLocal() as db:
        rows = db.query(SavedFilter).filter_by(user_id=user_id, name="QA68 excessive tags").all()
        if too_many.status_code == 201 and len(rows) == 1 and json.loads(rows[0].filter_payload)["tags"] == tags:
            raise ExcessFilterTagsAccepted("POST returned 201 and all 51 tags were saved")
        assert not rows
    assert too_many.status_code in {400, 422}


def test_premium_retry_in_new_session_does_not_change_paid_period(client, account_factory):
    user_id, credentials, headers = account_factory()
    key = str(uuid4())
    purchase = {"plan_id": "monthly", "payment_method_token": "pm_demo"}
    first = client.post("/api/subscriptions", headers={**headers, "Idempotency-Key": key}, json=purchase)
    assert first.status_code == 201
    before = get_json(client, SUBSCRIPTION, headers)
    assert before["status"] == "active"
    assert client.post("/api/auth/logout", headers=headers).status_code == 200
    login = client.post("/api/auth/login", json=credentials)
    assert login.status_code == 200
    latest = {"Authorization": f"Bearer {login.json()['access_token']}"}
    repeated = client.post("/api/subscriptions", headers={**latest, "Idempotency-Key": key}, json=purchase)
    assert repeated.status_code == 201 and repeated.json() == first.json()
    assert get_json(client, SUBSCRIPTION, latest) == before
    with SessionLocal() as db:
        assert db.query(Payment).filter_by(user_id=user_id).count() == 1
