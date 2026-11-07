"""Проверки текущего GET /api/news на сидированных и изолированных данных."""

import json
from datetime import datetime, timedelta
from uuid import uuid4

import pytest

from backend.db.database import SessionLocal
from backend.db.models import Bookmark, News, Source, Tag, User


def feed(client, params=None, headers=None):
    response = client.get("/api/news", params=params or {}, headers=headers or {})
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture()
def sample():
    with SessionLocal() as db:
        news = db.query(News).filter(News.content_status == "active", News.canonical_news_id.is_(None)).first()
        return {"category_id": news.category_id, "tag_id": news.tags[0].id,
                "region_id": news.region_id, "source_id": news.source_id,
                "language_code": news.language_code}


@pytest.fixture()
def isolated_feed():
    """Уникальный поисковый маркер отделяет набор от сидированной ленты."""
    marker = f"qa{uuid4().hex}"
    with SessionLocal() as db:
        sources = db.query(Source).order_by(Source.id).limit(3).all()
        tag = db.query(Tag).first()
        now = datetime.utcnow().replace(microsecond=0)
        items = []
        for i in range(15):
            news = News(title=f"{marker} item {i}", content=f"{marker} body", snippet=f"{marker} snippet",
                        source_id=sources[i % 3].id, content_hash=uuid4().hex,
                        original_url=f"https://example.com/{marker}/{i}", published_at=now - timedelta(hours=i),
                        views_count=100 - i, tags=[tag], cluster_id=765432)
            items.append(news)
            db.add(news)
        db.flush()
        for i, status in enumerate(["blocked", "deleted", "draft", "restricted"], start=10):
            items[i].content_status = status
        items[14].canonical_news_id = items[0].id
        db.commit()
        result = {"marker": marker, "ids": [item.id for item in items],
                  "visible_ids": {item.id for item in items[:10]}, "source_ids": [s.id for s in sources],
                  "tag_id": tag.id, "now": now}
    yield result
    with SessionLocal() as db:
        db.query(Bookmark).filter(Bookmark.news_id.in_(result["ids"])).delete(synchronize_session=False)
        # Сначала убрать ссылку дубля на каноническую запись.
        for news in db.query(News).filter(News.id.in_(result["ids"])).all():
            news.canonical_news_id = None
        db.flush()
        for news in db.query(News).filter(News.id.in_(result["ids"])).all():
            db.delete(news)
        db.commit()


@pytest.mark.parametrize("role", ["guest", "user", "premium", "admin"])
def test_feed_contract_for_roles(client, request, role):
    headers = {} if role == "guest" else request.getfixturevalue(f"{role}_headers")
    data = feed(client, headers=headers)
    assert data["page"] == 1 and data["limit"] == 12
    assert len(data["items"]) == 12
    assert data["total"] >= 100
    assert data["total_pages"] == (data["total"] + 11) // 12
    assert data["next_cursor"] == 2
    item = data["items"][0]
    assert isinstance(item["id"], int)
    assert item["title"] and item["snippet"]
    assert datetime.fromisoformat(item["published_at"])
    assert isinstance(item["source"]["id"], int)
    assert isinstance(item["tags"], list)
    assert isinstance(item["is_bookmarked"], bool)
    assert item["content_status"] == "active"
    assert item["canonical_news_id"] is None


@pytest.mark.parametrize("parameter", ["category_id", "tag_id", "region_id", "source_id", "language_code"])
def test_single_filter(client, sample, parameter):
    data = feed(client, {parameter: sample[parameter], "limit": 50})
    assert data["items"]
    for item in data["items"]:
        if parameter == "tag_id":
            assert sample[parameter] in {tag["id"] for tag in item["tags"]}
        elif parameter == "language_code":
            assert item[parameter] == sample[parameter]
        else:
            assert item[parameter.removesuffix("_id")]["id"] == sample[parameter]


def test_combined_filters(client, sample):
    data = feed(client, {**sample, "limit": 50})
    assert data["items"]
    for item in data["items"]:
        assert all(item[key]["id"] == sample[f"{key}_id"] for key in ("category", "region", "source"))
        assert item["language_code"] == sample["language_code"]
        assert sample["tag_id"] in {tag["id"] for tag in item["tags"]}


def test_date_range_inclusive(client, isolated_feed):
    start = isolated_feed["now"] - timedelta(hours=5)
    end = isolated_feed["now"] - timedelta(hours=2)
    data = feed(client, {"query": isolated_feed["marker"], "date_from": start.isoformat(), "date_to": end.isoformat()})
    assert {item["id"] for item in data["items"]} == set(isolated_feed["ids"][2:6])
    assert all(start <= datetime.fromisoformat(item["published_at"]) <= end for item in data["items"])


@pytest.mark.parametrize("field", ["title", "content", "snippet"])
def test_search_in_each_text_field(client, isolated_feed, field):
    term = f"unique{uuid4().hex}"
    with SessionLocal() as db:
        setattr(db.get(News, isolated_feed["ids"][0]), field, term.upper())
        db.commit()
    data = feed(client, {"query": f"  {term}  "})
    assert [item["id"] for item in data["items"]] == [isolated_feed["ids"][0]]


def test_empty_results(client):
    data = feed(client, {"query": uuid4().hex})
    assert data["items"] == []
    assert data["total"] == 0
    assert data["total_pages"] == 1
    assert data["next_cursor"] is None


@pytest.mark.parametrize("params", [
    {"page": 0}, {"page": -1}, {"page": "bad"}, {"limit": 0}, {"limit": 51},
    {"limit": "bad"}, {"sort_by": "unknown"}, {"date_from": "bad"},
    {"date_to": "bad"}, {"tag_id": "bad"}, {"source_id": "bad"},
    {"category_id": "bad"}, {"region_id": "bad"},
])
def test_invalid_parameters_return_422(client, params):
    response = client.get("/api/news", params=params)
    assert response.status_code == 422
    assert response.json()["detail"]


def test_maximum_page_size(client):
    data = feed(client, {"limit": 50})
    assert len(data["items"]) == 50
    assert data["limit"] == 50


def test_pagination_has_no_duplicates_or_omissions(client, isolated_feed):
    page = 1
    ids = []
    while page is not None:
        data = feed(client, {"query": isolated_feed["marker"], "limit": 3, "page": page})
        assert data["page"] == page
        assert data["total"] == 10 and data["total_pages"] == 4
        assert len(data["items"]) == (1 if page == 4 else 3)
        ids.extend(item["id"] for item in data["items"])
        assert data["next_cursor"] == (None if page == 4 else page + 1)
        page = data["next_cursor"]
    assert len(ids) == len(set(ids)) == 10
    assert set(ids) == isolated_feed["visible_ids"]


def test_page_beyond_end(client, isolated_feed):
    data = feed(client, {"query": isolated_feed["marker"], "page": 100})
    assert data["items"] == [] and data["total"] == 10
    assert data["next_cursor"] is None


def test_statuses_and_canonical_duplicates_excluded(client, isolated_feed):
    data = feed(client, {"query": isolated_feed["marker"], "limit": 50})
    assert {item["id"] for item in data["items"]} == isolated_feed["visible_ids"]
    assert all(item["content_status"] == "active" and item["canonical_news_id"] is None for item in data["items"])


def test_diversification_when_alternative_sources_exist(client, isolated_feed):
    with SessionLocal() as db:
        for index, news_id in enumerate(isolated_feed["ids"][:10]):
            db.get(News, news_id).source_id = isolated_feed["source_ids"][0 if index < 5 else 1]
        db.commit()
    data = feed(client, {"query": isolated_feed["marker"], "limit": 10})
    sources = [item["source"]["id"] for item in data["items"]]
    assert len(sources) == 10
    assert all(len(set(sources[i:i + 3])) > 1 for i in range(len(sources) - 2)), sources


@pytest.mark.parametrize("sort_by", ["recent", "popular"])
def test_sort_order_on_controlled_data(client, isolated_feed, sort_by):
    data = feed(client, {"query": isolated_feed["marker"], "limit": 10, "sort_by": sort_by})
    values = [item["published_at"] if sort_by == "recent" else item["views_count"] for item in data["items"]]
    assert values == sorted(values, reverse=True)


@pytest.fixture()
def preferences():
    """Сохраняет настройки демо-аккаунтов и восстанавливает после теста."""
    saved = {}
    with SessionLocal() as db:
        for user in db.query(User).all():
            if user.preferences:
                saved[user.id] = (user.preferences.muted_sources, user.preferences.favorite_tags)
    yield
    with SessionLocal() as db:
        for user_id, (muted, favorites) in saved.items():
            pref = db.get(User, user_id).preferences
            pref.muted_sources, pref.favorite_tags = muted, favorites
        db.commit()


@pytest.mark.parametrize("role", ["user", "premium", "admin"])
def test_muted_sources_for_roles(client, request, isolated_feed, preferences, role):
    headers = request.getfixturevalue(f"{role}_headers")
    user_id = client.get("/api/auth/me", headers=headers).json()["id"]
    source_id = isolated_feed["source_ids"][0]
    with SessionLocal() as db:
        db.get(User, user_id).preferences.muted_sources = json.dumps([source_id])
        db.commit()
    params = {"query": isolated_feed["marker"], "limit": 50}
    data = feed(client, params, headers)
    expected = {news_id for i, news_id in enumerate(isolated_feed["ids"][:10]) if i % 3 != 0}
    assert {item["id"] for item in data["items"]} == expected
    assert all(item["source"]["id"] != source_id for item in data["items"])
    assert {item["id"] for item in feed(client, params)["items"]} == isolated_feed["visible_ids"]


@pytest.mark.parametrize("role", ["user", "premium", "admin"])
def test_recommendations_use_favorite_tags(client, request, isolated_feed, preferences, role):
    headers = request.getfixturevalue(f"{role}_headers")
    user_id = client.get("/api/auth/me", headers=headers).json()["id"]
    with SessionLocal() as db:
        pref = db.get(User, user_id).preferences
        pref.favorite_tags = json.dumps([isolated_feed["tag_id"]])
        pref.muted_sources = "[]"
        for news_id in isolated_feed["ids"][1:10]:
            db.get(News, news_id).tags = []
        db.commit()
    data = feed(client, {"query": isolated_feed["marker"], "sort_by": "recommendations"}, headers)
    assert [item["id"] for item in data["items"]] == [isolated_feed["ids"][0]]


def test_guest_recommendations_fall_back_to_recent(client, isolated_feed):
    params = {"query": isolated_feed["marker"], "limit": 10}
    assert feed(client, {**params, "sort_by": "recommendations"}) == feed(client, {**params, "sort_by": "recent"})


def test_no_favorite_tags_falls_back_to_recent(client, user_headers, isolated_feed, preferences):
    user_id = client.get("/api/auth/me", headers=user_headers).json()["id"]
    with SessionLocal() as db:
        pref = db.get(User, user_id).preferences
        pref.favorite_tags = "[]"
        pref.muted_sources = "[]"
        db.commit()
    params = {"query": isolated_feed["marker"], "limit": 10}
    assert feed(client, {**params, "sort_by": "recommendations"}, user_headers) == feed(client, {**params, "sort_by": "recent"}, user_headers)


def test_bookmark_flag_is_personal(client, user_headers, premium_headers, isolated_feed):
    user_id = client.get("/api/auth/me", headers=user_headers).json()["id"]
    with SessionLocal() as db:
        db.add(Bookmark(user_id=user_id, news_id=isolated_feed["ids"][0]))
        db.commit()
    params = {"query": isolated_feed["marker"], "limit": 50}
    own = feed(client, params, user_headers)
    assert {item["id"] for item in own["items"] if item["is_bookmarked"]} == {isolated_feed["ids"][0]}
    for headers in ({}, premium_headers):
        assert all(not item["is_bookmarked"] for item in feed(client, params, headers)["items"])
