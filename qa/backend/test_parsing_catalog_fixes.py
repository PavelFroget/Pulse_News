import time
from datetime import datetime

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker

from backend.app.config import settings
from backend.db.database import Base, SessionLocal
from backend.db.models import (
    Bookmark,
    News,
    NewsFingerprint,
    ParseRun,
    Source,
    TelegramPostEvent,
    User,
    ViewHistory,
)
from backend.db.seed import seed_database
from backend.parsers import runner
from backend.services import parse_runs, parsing
from backend.services.parsing import load_sources_from_markdown, run_parsing


@pytest.fixture
def fresh_db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    try:
        yield session_factory
    finally:
        engine.dispose()


def _web_source(db, **overrides):
    values = dict(
        type="web",
        url="https://example.invalid/source",
        name="QA source",
        parse_frequency=30,
        status="active",
        legal_consent_flag=True,
        source_quality_score=0.8,
    )
    values.update(overrides)
    source = Source(**values)
    db.add(source)
    db.commit()
    return source


def test_seed_database_does_not_restore_deleted_source(fresh_db):
    with fresh_db() as db:
        seed_database(db)
        source = db.query(Source).filter(Source.url == "https://www.rbc.ru").one()
        source_id = source.id
        db.query(News).filter(News.source_id == source_id).delete(synchronize_session=False)
        db.delete(source)
        db.commit()

        seed_database(db)

        assert db.get(Source, source_id) is None
        assert db.query(Source).filter(Source.url == "https://www.rbc.ru").first() is None


def test_markdown_catalog_has_no_unsupported_sources():
    sources = load_sources_from_markdown()
    assert sources
    assert all(item["type"] in {"web", "rss", "atom", "xml", "telegram"} for item in sources)
    rbc = next(item for item in sources if item["name"] == "РБК")
    assert rbc["type"] == "web"
    assert rbc["url"] == "https://www.rbc.ru"


def test_rbc_known_feed_is_not_used():
    from backend.parsers.web_parser import KNOWN_FEEDS

    assert "rbc.ru" not in KNOWN_FEEDS
    assert "www.rbc.ru" not in KNOWN_FEEDS


def test_parse_source_keeps_source_active_on_transient_error(fresh_db, monkeypatch):
    monkeypatch.setattr(
        runner,
        "parse_web_source_detailed",
        lambda url, source_type: ([], {"error": "temporary timeout"}),
    )
    with fresh_db() as db:
        source = _web_source(db)

        result = runner.parse_source(db, source, allow_telegram=False)
        db.commit()

        assert result["error"] == "temporary timeout"
        assert source.status == "active"


def test_parse_all_active_retries_legacy_error_sources(fresh_db, monkeypatch):
    with fresh_db() as db:
        source = _web_source(db, status="error")
        processed = []

        def fake_parse(db_session, item, allow_telegram=False):
            processed.append(item.id)
            return {
                "source_id": item.id,
                "source": item.name,
                "fetched": 0,
                "created": 0,
                "duplicates": 0,
                "items": [],
            }

        monkeypatch.setattr(runner, "parse_source", fake_parse)
        summary = runner.parse_all_active(db=db, include_telegram=False)

        assert processed == [source.id]
        assert summary["sources_processed"] == 1


def test_parse_source_caps_web_items_and_enrichment(fresh_db, monkeypatch):
    drafts = [
        {
            "title": f"Title {index}",
            "content": "short",
            "original_url": f"https://example.invalid/news/{index}",
            "published_at": datetime.utcnow(),
        }
        for index in range(40)
    ]
    monkeypatch.setattr(
        runner,
        "parse_web_source_detailed",
        lambda url, source_type: (drafts, {"detected_format": "test"}),
    )
    processed = []
    enrich_flags = []

    def fake_process(db, source, draft, *, persist, enrich=True, preview=False):
        processed.append(draft["title"])
        enrich_flags.append(enrich)
        return None

    monkeypatch.setattr(runner, "_process_draft", fake_process)
    with fresh_db() as db:
        source = _web_source(db)
        runner.parse_source(db, source, allow_telegram=False)

        assert len(processed) == settings.PARSER_MAX_ITEMS_PER_SOURCE
        assert sum(enrich_flags) == settings.PARSER_ENRICH_LIMIT


def test_run_parsing_uses_unified_web_parser(fresh_db, monkeypatch):
    calls = []

    def fake_parse(db, source, allow_telegram=False, dry_run=False, limit=None):
        calls.append({"url": source.url, "limit": limit})
        return {
            "source_id": source.id,
            "source": source.name,
            "type": source.type,
            "fetched": 1,
            "created": 1,
            "duplicates": 0,
            "deleted": 0,
            "items": [],
        }

    monkeypatch.setattr(parsing, "parse_source", fake_parse)
    with fresh_db() as db:
        source = _web_source(db)
        summary = run_parsing(db=db, include_telegram=False)

        assert calls == [{"url": source.url, "limit": None}]
        assert summary["sources_processed"] == 1
        assert summary["created"] == 1


def test_source_delete_cascades_all_dependent_rows(admin_client, entity_factory, news_factory):
    source = entity_factory("sources")
    news_id = news_factory(source_id=source["id"])
    with SessionLocal() as db:
        user = db.query(User).filter(User.email == "user@pulsenews.local").one()
        db.add(Bookmark(user_id=user.id, news_id=news_id))
        db.add(ViewHistory(user_id=user.id, news_id=news_id, viewed_at=datetime.utcnow()))
        db.add(NewsFingerprint(news_id=news_id, vector=[0.1, 0.2]))
        db.add(
            TelegramPostEvent(
                source_id=source["id"],
                news_id=news_id,
                raw_message_ref="qa/test",
                payload={"news_id": news_id},
            )
        )
        db.commit()

    response = admin_client.delete(f"/api/sources/{source['id']}?cascade=true")

    assert response.status_code == 204
    assert admin_client.get(f"/api/sources/{source['id']}").status_code == 404
    with SessionLocal() as db:
        assert db.get(News, news_id) is None
        assert db.query(Bookmark).filter(Bookmark.news_id == news_id).count() == 0
        assert db.query(ViewHistory).filter(ViewHistory.news_id == news_id).count() == 0
        assert db.query(NewsFingerprint).filter(NewsFingerprint.news_id == news_id).count() == 0
        assert db.query(TelegramPostEvent).filter(TelegramPostEvent.news_id == news_id).count() == 0


def test_admin_parse_runs_in_background_with_persisted_status(client, admin_headers, monkeypatch):
    processed = []

    def fake_parse(db, source, allow_telegram=False):
        processed.append(source.id)
        return {
            "source_id": source.id,
            "source": source.name,
            "type": source.type,
            "fetched": 3,
            "created": 2,
            "duplicates": 1,
            "deleted": 0,
            "items": [],
        }

    monkeypatch.setattr(parse_runs, "parse_source", fake_parse)
    with SessionLocal() as db:
        expected = db.query(Source).filter(
            Source.status.in_(("active", "error")), Source.type != "telegram"
        ).count()

    try:
        response = client.post("/api/admin/parse", headers=admin_headers)
        assert response.status_code == 200, response.text
        payload = response.json()
        assert payload["run_id"] is not None
        assert payload["running"] is True

        run_id = payload["run_id"]
        deadline = time.time() + 5
        status_payload = None
        while time.time() < deadline:
            status_response = client.get("/api/admin/parse/status", headers=admin_headers)
            assert status_response.status_code == 200
            status_payload = status_response.json()
            if status_payload["run_id"] == run_id and not status_payload["running"]:
                break
            time.sleep(0.05)
        else:
            pytest.fail("background parse run did not finish in time")

        assert status_payload["status"] == "completed"
        assert status_payload["processed_sources"] == expected
        assert status_payload["created"] == expected * 2
        assert status_payload["duplicates"] == expected
        assert status_payload["errors"] == 0
        assert len(processed) == expected
    finally:
        with SessionLocal() as db:
            db.query(ParseRun).delete()
            db.commit()


def test_admin_parse_releases_db_transaction_before_source_fetch(
    client, admin_headers, monkeypatch
):
    states = []

    def fake_parse(db, source, allow_telegram=False):
        states.append(db.in_transaction())
        return {
            "source_id": source.id,
            "source": source.name,
            "type": source.type,
            "fetched": 0,
            "created": 0,
            "duplicates": 0,
            "deleted": 0,
            "items": [],
        }

    monkeypatch.setattr(parse_runs, "parse_source", fake_parse)
    try:
        response = client.post("/api/admin/parse", headers=admin_headers)
        assert response.status_code == 200, response.text
        run_id = response.json()["run_id"]
        deadline = time.time() + 5
        status_payload = None
        while time.time() < deadline:
            status_payload = client.get("/api/admin/parse/status", headers=admin_headers).json()
            if status_payload["run_id"] == run_id and not status_payload["running"]:
                break
            time.sleep(0.05)
        else:
            pytest.fail("background parse run did not finish in time")

        assert status_payload["status"] == "completed"
        assert states and not any(states)
    finally:
        with SessionLocal() as db:
            db.query(ParseRun).delete()
            db.commit()


def test_background_parse_retries_source_after_lost_db_connection(
    client, admin_headers, monkeypatch
):
    attempts = []
    first_failure = {"raised": False}

    def fake_parse(db, source, allow_telegram=False):
        attempts.append(source.id)
        if not first_failure["raised"]:
            first_failure["raised"] = True
            raise OperationalError(
                "SAVEPOINT sa_savepoint_1",
                {},
                Exception("SSL SYSCALL error: EOF detected"),
                connection_invalidated=True,
            )
        return {
            "source_id": source.id,
            "source": source.name,
            "type": source.type,
            "fetched": 1,
            "created": 0,
            "duplicates": 1,
            "deleted": 0,
            "items": [],
        }

    monkeypatch.setattr(parse_runs, "parse_source", fake_parse)
    with SessionLocal() as db:
        expected = db.query(Source).filter(
            Source.status.in_(("active", "error")), Source.type != "telegram"
        ).count()

    try:
        response = client.post("/api/admin/parse", headers=admin_headers)
        assert response.status_code == 200, response.text
        run_id = response.json()["run_id"]
        deadline = time.time() + 5
        status_payload = None
        while time.time() < deadline:
            status_payload = client.get(
                "/api/admin/parse/status", headers=admin_headers
            ).json()
            if status_payload["run_id"] == run_id and not status_payload["running"]:
                break
            time.sleep(0.05)
        else:
            pytest.fail("background parse run did not finish in time")

        assert status_payload["status"] == "completed"
        assert status_payload["processed_sources"] == expected
        assert status_payload["duplicates"] == expected
        assert status_payload["errors"] == 0
        assert len(attempts) == expected + 1
        assert attempts[0] == attempts[1]
    finally:
        with SessionLocal() as db:
            db.query(ParseRun).delete()
            db.commit()
