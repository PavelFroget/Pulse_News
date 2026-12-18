"""Сквозные проверки Telegram-источника и публикации поста в ленту (#73)."""
from datetime import datetime, timedelta
from uuid import uuid4

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app.config import settings
from backend.db.database import Base, SessionLocal
from backend.db.models import News, NewsFingerprint, Source, TelegramPostEvent
from backend.parsers import runner, telegram_parser


def _draft(token: str, post_id: int):
    return {
        "title": f"Telegram launch {token}",
        "content": f"Нейросеть и технологии: релиз платформы {token}.",
        "snippet": f"Нейросеть и технологии: релиз платформы {token}.",
        "original_url": f"https://t.me/qa_{token}/{post_id}",
        "external_message_id": f"qa_{token}/{post_id}",
        "published_at": datetime(2026, 12, 18, 12, 0),
        "telegram_metadata": {
            "entities": [{"type": "bold", "offset": 0, "length": 9}],
            "media": [],
            "forward_origin": None,
            "post_kind": "text",
        },
    }


def test_source_api_requires_consent_and_stores_access_method(client, admin_headers):
    token = uuid4().hex[:8]
    without_consent = client.post("/api/sources", headers=admin_headers, json={
        "type": "telegram", "url": f"https://t.me/no_{token}", "name": f"No consent {token}",
        "legal_consent_flag": False,
    })
    assert without_consent.status_code == 400

    created = client.post("/api/sources", headers=admin_headers, json={
        "type": "telegram", "url": f"https://t.me/qa_{token}", "name": f"QA {token}",
        "telegram_channel_id": f"qa_{token}", "legal_consent_flag": True,
        "access_method": "preview", "status": "active",
    })
    assert created.status_code == 201, created.text
    source = created.json()
    try:
        assert source["status"] == "active"
        assert source["legal_consent_flag"] is True
        assert source["access_method"] == "preview"
        assert source["telegram_channel_id"] == f"qa_{token}"
    finally:
        with SessionLocal() as db:
            db.query(Source).filter_by(id=source["id"]).delete()
            db.commit()


def test_telegram_source_publish_and_feed_card(client, admin_headers):
    token = uuid4().hex[:8]
    created = client.post("/api/sources", headers=admin_headers, json={
        "type": "telegram", "url": f"https://t.me/qa_{token}", "name": f"QA {token}",
        "telegram_channel_id": f"qa_{token}", "legal_consent_flag": True,
        "access_method": "preview", "status": "active",
    })
    assert created.status_code == 201, created.text
    source_id = created.json()["id"]
    news_id = None
    try:
        with SessionLocal() as db:
            source = db.get(Source, source_id)
            news = runner.save_draft(db, source, _draft(token, 1))
            assert news is not None
            news_id = news.id
            event = db.query(TelegramPostEvent).filter_by(news_id=news_id).one()
            assert event.event_type == "telegram.post.created"
            assert event.raw_message_ref == f"telegram:qa_{token}/1"
            assert db.query(News).filter_by(raw_message_ref=event.raw_message_ref).count() == 1
            db.commit()

        response = client.get("/api/news", params={"limit": 50, "query": token})
        assert response.status_code == 200, response.text
        card = next(item for item in response.json()["items"] if item["id"] == news_id)
        assert card["raw_message_ref"] == f"telegram:qa_{token}/1"
        assert card["deleted"] is False
        assert card["source"]["type"] == "telegram"
        assert card["category"]["name"]
        assert card["snippet"]
        assert card["telegram_metadata"]["post_kind"] == "text"
    finally:
        with SessionLocal() as db:
            if news_id is not None:
                db.query(TelegramPostEvent).filter_by(news_id=news_id).delete()
                db.query(NewsFingerprint).filter_by(news_id=news_id).delete()
                db.query(News).filter_by(id=news_id).delete()
            db.query(Source).filter_by(id=source_id).delete()
            db.commit()


def test_gap_and_suspension_state_transitions():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as db:
            source = Source(
                type="telegram", url="https://t.me/qa_state", name="QA state",
                telegram_channel_id="qa_state", status="active", legal_consent_flag=True,
                access_method="preview", auth_error_count=0,
            )
            db.add(source)
            db.flush()
            source.pending_gap_ids = [2, 3]
            source.gap_started_at = datetime.utcnow() - timedelta(hours=25)
            db.flush()
            assert runner._missing_post_ids({1, 4}) == [2, 3]
            assert runner._missing_post_ids({1, 4}, cutoff=4) == []
            assert runner._telegram_access_method() in {"preview", "mtproto"}
            assert settings.MAX_TEXT_LENGTH == 20_000
            truncated = telegram_parser._make_draft(
                "qa_state", 1, "x" * 25_000, datetime(2026, 1, 1), [], []
            )
            assert len(truncated["content"]) == 20_000
            assert truncated["telegram_metadata"]["post_kind"] == "text"
    finally:
        engine.dispose()
