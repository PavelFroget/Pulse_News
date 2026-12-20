"""Run only via pytest with qa/backend/conftest.py and its temporary SQLite DB."""
from datetime import timedelta

import pytest

from backend.db.database import SessionLocal
from backend.db.models import News, Source


def test_guest_combined_filters(client):
    with SessionLocal() as db:
        item = next(n for n in db.query(News).filter_by(content_status="active", canonical_news_id=None)
                    if n.category_id and n.tags and n.region_id and n.language_code and n.source_id and n.title)
        expected = item.id
        params = dict(category_id=item.category_id, tag_id=item.tags[0].id, source_id=item.source_id,
                      language_code=item.language_code, region_id=item.region_id, query=item.title[:80],
                      date_from=(item.published_at - timedelta(seconds=1)).isoformat(),
                      date_to=(item.published_at + timedelta(seconds=1)).isoformat(), sort_by="recommendations")
    response = client.get("/api/news", params=params)
    assert response.status_code == 200, response.text
    assert expected in [row["id"] for row in response.json()["items"]]
    for key in ("category_id", "tag_id", "region_id", "source_id"):
        assert client.get("/api/news", params={**params, key: 999999}).json()["total"] == 0


@pytest.mark.parametrize("sort_by", ["recent", "recommendations"])
@pytest.mark.parametrize("signed_in", [False, True])
def test_publication_order(client, user_headers, signed_in, sort_by):
    with SessionLocal() as db:
        rows = db.query(News).filter_by(content_status="active", canonical_news_id=None).order_by(
            News.published_at.desc(), News.id.desc()).limit(6).all()
        sources = db.query(Source).limit(2).all()
        original = [row.source_id for row in rows]
        try:
            for index, row in enumerate(rows):
                row.source_id = sources[index // 3].id
            db.commit()
            headers = user_headers if signed_in else {}
            data = client.get("/api/news", params={"limit": 6, "sort_by": sort_by}, headers=headers).json()
            assert [row["id"] for row in data["items"]] == [row.id for row in rows]
        finally:
            for row, source_id in zip(rows, original):
                row.source_id = source_id
            db.commit()
