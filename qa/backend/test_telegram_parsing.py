from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from pydantic import SecretStr
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from telethon import types
from telethon.errors import AuthKeyUnregisteredError, FloodWaitError

from backend.app.config import settings
from backend.db.database import Base
from backend.db.models import News, Source, TelegramPostEvent
from backend.parsers import runner, telegram_parser
from backend.services.parsing import run_parsing, sync_markdown_sources_to_db


@pytest.fixture
def parser_db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as db:
            yield db
    finally:
        engine.dispose()


def _draft(post_id):
    return {
        "title": "News update",
        "content": " 📰 News update about local train service\n",
        "original_url": f"https://t.me/testchannel/{post_id}",
        "external_message_id": f"testchannel/{post_id}",
        "published_at": datetime(2026, 1, 1),
        "telegram_metadata": {"entities": [{"type": "bold", "offset": 4, "length": 4}], "media": []},
    }


def test_telegram_preview_saves_text_and_post_metadata(parser_db, monkeypatch):
    draft = _draft(1)
    fetch = Mock(return_value=([draft], {"handle": "testchannel", "provider": "preview"}))
    enrich = Mock()
    monkeypatch.setattr(runner, "parse_telegram_detailed", fetch)
    monkeypatch.setattr(runner, "enrich_draft_if_needed", enrich)

    result = runner.test_parse_url("@TestChannel", db=parser_db, save_to_db=True)

    assert result["success"], result
    assert result["created_count"] == 1
    assert result["items"][0]["telegram_metadata"] == draft["telegram_metadata"]
    post = parser_db.query(News).one()
    assert post.external_message_id == "testchannel/1"
    assert post.content == " 📰 News update about local train service\n"
    assert post.telegram_metadata == draft["telegram_metadata"]
    enrich.assert_not_called()

    # Legacy rows can have a non-canonical URL and use an underscore in the post ID.
    post.original_url += "?single=1"
    post.original_url_key = None
    post.external_message_id = "TestChannel_1"
    parser_db.flush()
    assert runner.save_draft(parser_db, post.source, _draft(1)) is None
    assert parser_db.query(News).count() == 1


def test_confirmed_telegram_deletion_promotes_cluster_member(parser_db, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "TELEGRAM_SESSION", SecretStr("mock-session"))
    monkeypatch.setattr(settings, "DEDUP_MODE", "apply")
    sources_file = tmp_path / "sources.md"
    sources_file.write_text(
        "| Test channel | https://t.me/s/TestChannel/ | telegram | HTML | Transport | World | en |\n",
        encoding="utf-8",
    )
    assert sync_markdown_sources_to_db(parser_db, sources_file) == 1
    source = parser_db.query(Source).one()
    assert source.telegram_channel_id == "testchannel"

    canonical = runner.save_draft(parser_db, source, _draft(1))
    assert canonical is not None
    runner.save_draft(parser_db, source, _draft(2))
    member = parser_db.query(News).filter_by(external_message_id="testchannel/2").one()
    assert member.canonical_news_id == canonical.id
    parser_db.commit()

    fetch = Mock(return_value=([], {"provider": "preview", "deleted_post_ids": [1]}))
    monkeypatch.setattr(runner, "parse_telegram_detailed", fetch)
    options = dict(db=parser_db, sources_file=sources_file, include_telegram=True, limit_per_source=5)

    assert run_parsing(**options)["deleted"] == 0
    assert not canonical.deleted
    fetch.return_value = ([], {"provider": "mtproto", "deleted_post_ids": [1]})
    assert run_parsing(**options, dry_run=True)["deleted"] == 1
    assert not canonical.deleted

    summary = run_parsing(**options)
    fetch.assert_called_with("testchannel", use_api=True, since_id=2, known_post_ids={1, 2}, limit=5)
    assert summary["errors"] == 0
    assert summary["deleted"] == 1
    assert canonical.deleted
    assert member.canonical_news_id is None


def _telegram_source(db, **overrides):
    values = dict(
        type="telegram", url="https://t.me/testchannel", name="Test channel",
        telegram_channel_id="testchannel", status="active", legal_consent_flag=True,
        access_method="preview", parse_frequency=60, source_quality_score=0.8,
    )
    values.update(overrides)
    source = Source(**values)
    db.add(source)
    db.flush()
    return source


def test_telegram_source_registration_and_event_outbox(parser_db, monkeypatch):
    draft = _draft(1)
    fetch = Mock(return_value=([draft], {"handle": "testchannel", "provider": "preview"}))
    monkeypatch.setattr(runner, "parse_telegram_detailed", fetch)
    parsed = runner.test_parse_url("@TestChannel", db=parser_db, save_to_db=True)
    assert parsed["success"] and parsed["created_count"] == 1

    source = parser_db.query(Source).one()
    assert source.type == "telegram"
    assert source.status == "active"
    assert source.legal_consent_flag is True
    assert source.telegram_channel_id == "testchannel"
    assert source.access_method in {"preview", "mtproto"}

    news = parser_db.query(News).one()
    assert news.raw_message_ref == "telegram:testchannel/1"
    event = parser_db.query(TelegramPostEvent).one()
    assert event.event_type == "telegram.post.created"
    assert event.news_id == news.id and event.source_id == source.id
    assert event.raw_message_ref == news.raw_message_ref
    assert event.payload["external_message_id"] == "testchannel/1"

    # Re-parsing the same post is idempotent: no duplicate row and no second event.
    runner.save_draft(parser_db, source, _draft(1))
    parser_db.flush()
    assert parser_db.query(News).count() == 1
    assert parser_db.query(TelegramPostEvent).count() == 1


def test_telegram_preview_normalization_redaction_and_truncation(monkeypatch):
    long_text = "Заголовок поста\n" + ("А" * 25_000)
    html = f"""
    <html><body>
      <div class="tgme_channel_info_header_title">Test Channel</div>
      <div class="tgme_widget_message" data-post="testchannel/7">
        <div class="tgme_widget_message_forwarded_from">Секретный автор @private_user +79990000000</div>
        <div class="tgme_widget_message_text"><b>Заголовок</b> поста
          <a href="https://example.com/a">ссылка</a><br>{'А' * 21_000}</div>
        <div class="tgme_widget_message_photo_wrap" style="background-image:url('https://cdn.example.com/p.jpg')"></div>
        <div class="tgme_widget_message_reply">Комментарий не должен попасть в текст</div>
        <time datetime="2026-12-18T12:30:00+00:00"></time>
      </div>
    </body></html>
    """
    response = SimpleNamespace(status_code=200, is_redirect=False, text=html)
    client = Mock()
    client.__enter__ = Mock(return_value=client)
    client.__exit__ = Mock(return_value=False)
    client.get.return_value = response
    monkeypatch.setattr(telegram_parser.httpx, "Client", Mock(return_value=client))

    drafts, meta = telegram_parser.parse_telegram_detailed("@testchannel")
    assert meta["provider"] == "preview" and len(drafts) == 1
    draft = drafts[0]
    assert len(draft["content"]) == settings.MAX_TEXT_LENGTH == 20_000
    assert "Комментарий не должен попасть" not in draft["content"]
    assert draft["published_at"] == datetime(2026, 12, 18, 12, 30)
    meta_data = draft["telegram_metadata"]
    assert meta_data["post_kind"] == "caption"
    assert {"type": "bold", "offset": 0, "length": 9, "url": None} in meta_data["entities"]
    assert meta_data["media"] == [{"type": "photo", "url": "https://cdn.example.com/p.jpg"}]
    assert meta_data["forward_origin"] == {"type": "channel", "forwarded": True}
    assert "private_user" not in repr(draft["telegram_metadata"])
    assert "79990000000" not in repr(draft["telegram_metadata"])
    assert draft["image_url"] == "https://cdn.example.com/p.jpg"


def test_api_forward_origin_exposes_only_coarse_type():
    message = SimpleNamespace(fwd_from=SimpleNamespace(
        from_id=types.PeerChannel(channel_id=123456), from_name="Иван Иванов",
        channel_post=99, saved_from=None,
    ))
    assert telegram_parser._api_forward_origin(message) == {"type": "channel", "forwarded": True}
    user_message = SimpleNamespace(fwd_from=SimpleNamespace(
        from_id=types.PeerUser(user_id=777), from_name="Иван Иванов",
    ))
    assert telegram_parser._api_forward_origin(user_message) == {"type": "hidden_user", "forwarded": True}
    assert telegram_parser._api_forward_origin(SimpleNamespace(fwd_from=None)) is None


def test_flood_wait_and_authorization_errors_are_classified(monkeypatch):
    monkeypatch.setattr(settings, "TELEGRAM_API_ID", 1)
    monkeypatch.setattr(settings, "TELEGRAM_API_HASH", SecretStr("hash"))
    monkeypatch.setattr(settings, "TELEGRAM_SESSION", SecretStr("session"))

    async def raise_flood(*args, **kwargs):
        raise FloodWaitError(request=None, capture=42)

    monkeypatch.setattr(telegram_parser, "_parse_api", raise_flood)
    drafts, meta = telegram_parser.parse_telegram_detailed("@testchannel", use_api=True)
    assert drafts == [] and meta["flood_wait"] is True and meta["retry_after"] == 42

    async def raise_auth(*args, **kwargs):
        raise AuthKeyUnregisteredError(request=None)

    monkeypatch.setattr(telegram_parser, "_parse_api", raise_auth)
    drafts, meta = telegram_parser.parse_telegram_detailed("@testchannel", use_api=True)
    assert drafts == [] and meta["auth_error"] is True
    assert meta["error_code"] == "AuthKeyUnregisteredError"


def test_flood_wait_backoff_skips_next_poll(parser_db, monkeypatch):
    source = _telegram_source(parser_db)
    fetch = Mock(return_value=([], {"error": "Telegram ограничил частоту", "flood_wait": True, "retry_after": 120}))
    monkeypatch.setattr(runner, "parse_telegram_detailed", fetch)

    first = runner.parse_source(parser_db, source, allow_telegram=True)
    assert first["retry_after"] == 120
    assert source.retry_after_at is not None and source.retry_after_at > datetime.utcnow()
    parser_db.flush()

    second = runner.parse_source(parser_db, source, allow_telegram=True)
    assert second["skipped"] is True and second["retry_after"] > 0
    assert fetch.call_count == 1


def test_five_authorization_errors_suspend_source(parser_db, monkeypatch, caplog):
    source = _telegram_source(parser_db)
    fetch = Mock(return_value=([], {"error": "Ошибка авторизации", "auth_error": True}))
    monkeypatch.setattr(runner, "parse_telegram_detailed", fetch)

    for attempt in range(1, 6):
        result = runner.parse_source(parser_db, source, allow_telegram=True)
        assert result["auth_error"] is True
        assert result["auth_error_count"] == attempt
        assert (source.status == "suspended") is (attempt == 5)
    parser_db.flush()
    assert source.status == "suspended"
    assert "suspended" in caplog.text

    # Suspended sources are not selected by the regular parser run.
    fetch.reset_mock()
    summary = runner.parse_all_telegram(parser_db)
    assert summary["sources_processed"] == 0
    assert fetch.call_count == 0


def _unique_draft(post_id, channel="testchannel"):
    draft = _draft(post_id)
    draft["title"] = f"News update number {post_id}"
    draft["content"] = f"Unique local train service report number {post_id}"
    draft["original_url"] = f"https://t.me/{channel}/{post_id}"
    draft["external_message_id"] = f"{channel}/{post_id}"
    return draft


def test_sequence_gap_is_filled_and_stale_gap_is_closed(parser_db, monkeypatch, caplog):
    monkeypatch.setattr(settings, "TELEGRAM_SESSION", SecretStr("mock-session"))
    source = _telegram_source(parser_db)
    runner.save_draft(parser_db, source, _unique_draft(1))
    runner.save_draft(parser_db, source, _unique_draft(4))
    parser_db.flush()
    monkeypatch.setattr(runner, "parse_telegram_detailed", Mock(
        return_value=([], {"provider": "mtproto", "deleted_post_ids": []})
    ))
    runner.parse_source(parser_db, source, allow_telegram=True)
    assert source.pending_gap_ids == [2, 3]
    assert source.gap_started_at is not None

    fill = Mock(return_value=(
        [_unique_draft(2), _unique_draft(3)],
        {"provider": "mtproto", "filled_gap_ids": [2, 3], "deleted_post_ids": []},
    ))
    monkeypatch.setattr(runner, "parse_telegram_detailed", fill)
    result = runner.parse_source(parser_db, source, allow_telegram=True)
    assert result["created"] == 2
    assert fill.call_args.kwargs["gap_ids"] == [2, 3]
    assert source.pending_gap_ids is None and source.gap_started_at is None
    assert parser_db.query(News).count() == 4

    # A gap older than 24h is closed with an alert and is not re-opened forever.
    stale = _telegram_source(
        parser_db, url="https://t.me/oldchannel", telegram_channel_id="oldchannel",
    )
    runner.save_draft(parser_db, stale, _unique_draft(5, "oldchannel"))
    runner.save_draft(parser_db, stale, _unique_draft(8, "oldchannel"))
    stale.gap_started_at = datetime.utcnow() - timedelta(hours=25)
    stale.pending_gap_ids = [6, 7]
    parser_db.flush()
    fetch = Mock(return_value=([], {"provider": "mtproto", "deleted_post_ids": []}))
    monkeypatch.setattr(runner, "parse_telegram_detailed", fetch)
    runner.parse_source(parser_db, stale, allow_telegram=True)
    assert stale.gap_started_at is None and stale.pending_gap_ids is None
    assert stale.gap_cutoff_id >= 8
    assert "closed after 24h" in caplog.text
    fetch.assert_called_once_with(
        "oldchannel", use_api=True, since_id=8, known_post_ids={5, 8}, limit=None,
    )


def test_telegram_post_is_published_to_feed(client, admin_headers):
    from uuid import uuid4

    from backend.db import database
    from backend.db.models import NewsFingerprint

    token = uuid4().hex[:10]
    title = f"Telegram technology launch {token}"
    content = f"Нейросеть и стартап в Москве представили новую платформу {token}."
    response = client.post("/api/sources", headers=admin_headers, json={
        "type": "telegram", "url": f"https://t.me/qa_{token}", "name": f"QA Telegram {token}",
        "telegram_channel_id": f"qa_{token}", "legal_consent_flag": True,
        "access_method": "preview", "status": "active",
    })
    assert response.status_code == 201, response.text
    source_id = response.json()["id"]
    news_id = None
    try:
        with database.SessionLocal() as db:
            source = db.get(Source, source_id)
            draft = {
                "title": title,
                "content": content,
                "image_url": "https://cdn.example.com/qa.jpg",
                "published_at": datetime.utcnow(),
                "original_url": f"https://t.me/qa_{token}/1",
                "external_message_id": f"qa_{token}/1",
                "telegram_metadata": {
                    "entities": [{"type": "bold", "offset": 0, "length": 8}],
                    "media": [{"type": "photo", "url": "https://cdn.example.com/qa.jpg"}],
                    "forward_origin": {"type": "channel", "forwarded": True},
                    "post_kind": "caption",
                },
            }
            news = runner.save_draft(db, source, draft)
            assert news is not None
            news_id = news.id
            db.commit()

        feed = client.get("/api/news", params={"limit": 50, "query": token})
        assert feed.status_code == 200, feed.text
        item = next(entry for entry in feed.json()["items"] if entry["id"] == news_id)
        assert item["title"] == title
        assert item["original_url"] == f"https://t.me/qa_{token}/1"
        assert item["deleted"] is False and item["content_status"] == "active"
        assert item["raw_message_ref"] == f"telegram:qa_{token}/1"
        assert item["source"]["id"] == source_id
        assert item["category"]["name"] and item["tags"]
        assert item["telegram_metadata"]["forward_origin"] == {"type": "channel", "forwarded": True}
        assert item["telegram_metadata"]["post_kind"] == "caption"
        assert item["image_url"] == "https://cdn.example.com/qa.jpg"
    finally:
        with database.SessionLocal() as db:
            if news_id is not None:
                db.query(TelegramPostEvent).filter_by(news_id=news_id).delete()
                db.query(NewsFingerprint).filter_by(news_id=news_id).delete()
                db.query(News).filter_by(id=news_id).delete()
            db.query(Source).filter_by(id=source_id).delete()
            db.commit()
