"""Проверки актуального контракта GET /api/news/{news_id}."""

from datetime import datetime, timedelta
from uuid import uuid4

import pytest

from backend.db.database import SessionLocal
from backend.db.models import Bookmark, News, ViewHistory


@pytest.fixture()
def detail_news():
    """Отдельная новость: проверки не меняют сидированные записи."""
    with SessionLocal() as db:
        source = db.query(News).filter(News.content_status == "active").first()
        news = News(
            title="QA: получение новости",
            content="Полный текст тестовой новости",
            snippet="Краткий текст",
            original_url="https://example.com/qa-news",
            content_hash=uuid4().hex,
            published_at=datetime.utcnow(),
            source_id=source.source_id,
            category_id=source.category_id,
            region_id=source.region_id,
            tags=list(source.tags),
            is_explicit=True,
            cluster_id=987654,
        )
        db.add(news)
        db.commit()
        news_id = news.id
    yield news_id
    with SessionLocal() as db:
        db.query(Bookmark).filter_by(news_id=news_id).delete()
        db.query(ViewHistory).filter_by(news_id=news_id).delete()
        db.delete(db.get(News, news_id))
        db.commit()


@pytest.mark.parametrize("role", ["guest", "user", "premium", "admin"])
def test_detail_contract_for_roles(client, request, detail_news, role):
    headers = {} if role == "guest" else request.getfixturevalue(f"{role}_headers")
    response = client.get(f"/api/news/{detail_news}", headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == detail_news
    assert data["title"] == "QA: получение новости"
    assert data["content"] == "Полный текст тестовой новости"
    assert data["snippet"] == "Краткий текст"
    assert data["original_url"] == "https://example.com/qa-news"
    assert datetime.fromisoformat(data["published_at"])
    assert datetime.fromisoformat(data["created_at"])
    assert data["language_code"] == "ru"
    assert data["content_status"] == "active"
    assert data["is_explicit"] is True
    assert data["is_bookmarked"] is False
    assert data["views_count"] == 1
    assert data["cluster_id"] == 987654
    assert data["canonical_news_id"] is None
    assert isinstance(data["clickbait_score"], (int, float))
    with SessionLocal() as db:
        news = db.get(News, detail_news)
        assert data["source"]["id"] == news.source_id
        assert data["category"]["id"] == news.category_id
        assert data["region"]["id"] == news.region_id
        assert {tag["id"] for tag in data["tags"]} == {tag.id for tag in news.tags}
        assert news.views_count == 1


@pytest.mark.parametrize("role", ["user", "premium", "admin"])
def test_detail_bookmark_is_personal(client, request, detail_news, role):
    headers = request.getfixturevalue(f"{role}_headers")
    me = client.get("/api/auth/me", headers=headers).json()
    with SessionLocal() as db:
        db.add(Bookmark(user_id=me["id"], news_id=detail_news))
        db.commit()
    assert client.get(f"/api/news/{detail_news}", headers=headers).json()["is_bookmarked"] is True
    assert client.get(f"/api/news/{detail_news}").json()["is_bookmarked"] is False
    other_role = "premium" if role == "user" else "user"
    other_headers = request.getfixturevalue(f"{other_role}_headers")
    assert client.get(f"/api/news/{detail_news}", headers=other_headers).json()["is_bookmarked"] is False


@pytest.mark.parametrize("role", ["user", "premium", "admin"])
def test_detail_history_deduplicates_for_30_seconds(client, request, detail_news, role):
    headers = request.getfixturevalue(f"{role}_headers")
    me = client.get("/api/auth/me", headers=headers).json()
    for _ in range(2):
        assert client.get(f"/api/news/{detail_news}", headers=headers).status_code == 200
    with SessionLocal() as db:
        history = db.query(ViewHistory).filter_by(user_id=me["id"], news_id=detail_news)
        assert history.count() == 1
        history.first().viewed_at = datetime.utcnow() - timedelta(seconds=31)
        db.commit()
    assert client.get(f"/api/news/{detail_news}", headers=headers).status_code == 200
    with SessionLocal() as db:
        assert db.query(ViewHistory).filter_by(user_id=me["id"], news_id=detail_news).count() == 2
        assert db.query(ViewHistory).filter(ViewHistory.news_id == detail_news, ViewHistory.user_id != me["id"]).count() == 0


def test_guest_does_not_create_history(client, detail_news):
    assert client.get(f"/api/news/{detail_news}").status_code == 200
    with SessionLocal() as db:
        assert db.query(ViewHistory).filter_by(news_id=detail_news).count() == 0


def test_deleted_news_returns_404(client, detail_news):
    with SessionLocal() as db:
        db.get(News, detail_news).content_status = "deleted"
        db.commit()
    response = client.get(f"/api/news/{detail_news}")
    assert response.status_code == 404
    assert response.json() == {"detail": "Новость не найдена"}
    with SessionLocal() as db:
        assert db.get(News, detail_news).views_count == 0


@pytest.mark.parametrize("news_id, expected_status", [(999999999, 404), ("invalid", 422)])
def test_invalid_or_missing_news(client, news_id, expected_status):
    response = client.get(f"/api/news/{news_id}")
    assert response.status_code == expected_status
    assert "detail" in response.json()
