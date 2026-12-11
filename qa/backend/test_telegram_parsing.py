from datetime import datetime
from unittest.mock import Mock

import pytest
from pydantic import SecretStr
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app.config import settings
from backend.db.database import Base
from backend.db.models import News, Source
from backend.parsers import runner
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
