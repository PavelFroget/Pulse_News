import csv
import io
import secrets
import time
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import httpx
import pytest
from fastapi import HTTPException
from starlette.requests import Request as StarletteRequest

from backend.app.config import Settings, settings
from backend.app.rate_limiter import LoginRateLimiter, login_rate_limiter
from backend.app.schemas import BookmarkCreate
from backend.app.security import hash_token
from backend.db.database import SessionLocal, engine as db_engine
from backend.db.models import (
    Bookmark,
    Category,
    News,
    Subscription,
    Role,
    User,
    UserConsent,
    UserPreference,
    ViewHistory,
)
from backend.parsers import web_parser, telegram_parser
from backend.parsers.base import HTMLParser
from backend.ml_models.service import detect_date

ROOT = Path(__file__).resolve().parents[2]


def _register(client, prefix="sec"):
    email = f"{prefix}_{uuid.uuid4().hex[:12]}@test.local"
    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": "Secure123!", "consent": True},
    )
    assert response.status_code == 201, response.text
    payload = response.json()
    return payload["user"]["id"], payload["user"]["email"], {
        "Authorization": f"Bearer {payload['access_token']}"
    }


def _delete_user(user_id):
    with SessionLocal() as db:
        user = db.get(User, user_id)
        if user is not None:
            db.delete(user)
            db.commit()


def _client_request(host="203.0.113.10", headers=None):
    headers = headers or {}
    return SimpleNamespace(
        client=SimpleNamespace(host=host),
        headers={k.lower(): v for k, v in headers.items()},
    )


# ---------------- Configuration & CORS ----------------
def test_settings_safe_defaults(monkeypatch):
    for key in (
        "SECRET_KEY",
        "ENV",
        "COOKIE_SECURE",
        "CORS_ORIGINS",
        "FRONTEND_URL",
        "TRUSTED_PROXIES",
        "ML_RATE_LIMIT_ENABLED",
        "ML_RATE_LIMIT_PER_MINUTE",
        "ML_RATE_LIMIT_WINDOW_SECONDS",
    ):
        monkeypatch.delenv(key, raising=False)

    first = Settings(_env_file=None)
    second = Settings(_env_file=None)
    assert isinstance(first.SECRET_KEY, str)
    assert len(first.SECRET_KEY) >= 32
    assert first.SECRET_KEY != second.SECRET_KEY
    assert not hasattr(first, "DEMO_MODE")
    assert first.ENV == "development"
    assert first.is_production is False
    assert first.cookie_secure is False
    assert first.ML_RATE_LIMIT_ENABLED is True
    assert first.ML_RATE_LIMIT_PER_MINUTE == 60
    assert first.ML_RATE_LIMIT_WINDOW_SECONDS == 60
    assert first.cors_origins == []
    assert first.cors_allow_credentials is True
    configured = Settings(_env_file=None, CORS_ORIGINS="http://localhost:5173,http://127.0.0.1:5173")
    assert configured.cors_origins == ["http://localhost:5173", "http://127.0.0.1:5173"]
    assert configured.cors_allow_credentials is True

    production = Settings(_env_file=None, ENV="production", SECRET_KEY=secrets.token_urlsafe(48))
    assert production.is_production is True
    assert production.cookie_secure is True
    forced = Settings(
        _env_file=None,
        ENV="development",
        COOKIE_SECURE=True,
        SECRET_KEY=secrets.token_urlsafe(48),
    )
    assert forced.cookie_secure is True

    wildcard = Settings(_env_file=None, CORS_ORIGINS="*")
    assert wildcard.cors_origins == ["*"]
    assert wildcard.cors_allow_credentials is False

    empty = Settings(_env_file=None, CORS_ORIGINS="")
    assert empty.cors_origins == []


def test_cors_rejects_unknown_origin(client):
    evil = client.get("/api/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in evil.headers

    local = client.get("/api/health", headers={"Origin": "http://localhost:5173"})
    assert local.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert local.headers.get("access-control-allow-credentials") == "true"


# ---------------- Parser access & SSRF protection ----------------
def test_parser_status_requires_admin(client, user_headers, admin_headers):
    assert client.get("/api/parser/status").status_code == 401
    assert client.get("/api/parser/status", headers=user_headers).status_code == 403
    assert client.get("/api/parser/status", headers=admin_headers).status_code == 200


def test_parser_test_requires_admin_and_validates_url(monkeypatch, client, user_headers, admin_headers):
    from backend.parsers import runner

    def must_not_run(**kwargs):
        raise AssertionError("parser runner must not be called for unauthorized requests")

    monkeypatch.setattr(runner, "test_parse_url", must_not_run)
    anon = client.post("/api/parser/test", json={"url": "http://127.0.0.1:9/"})
    assert anon.status_code == 401
    user = client.post("/api/parser/test", json={"url": "http://127.0.0.1:9/"}, headers=user_headers)
    assert user.status_code == 403

    monkeypatch.undo()
    monkeypatch.setattr(
        web_parser,
        "_fetch",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("SSRF fetch attempted")),
    )
    admin = client.post(
        "/api/parser/test",
        json={"url": "http://127.0.0.1:9/"},
        headers=admin_headers,
    )
    assert admin.status_code == 200
    data = admin.json()
    assert data["success"] is False
    assert "запрещ" in (data.get("error") or "").lower()


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "ftp://example.com/file",
        "http://localhost/",
        "http://127.0.0.1/",
        "http://10.0.0.1/",
        "http://169.254.169.254/latest/meta-data/",
        "http://[::1]/",
        "http://0.0.0.0/",
        "http://[::ffff:127.0.0.1]/",
        "http://user:pass@example.com/",
        "http://%31%32%37.0.0.1/",
        "example.com/path",
    ],
)
def test_url_guard_rejects_unsafe_urls(url):
    from backend.parsers import url_guard

    with pytest.raises(url_guard.UnsafeURLError):
        url_guard.validate_outbound_url(url)


def test_url_guard_allows_public_ip():
    from backend.parsers import url_guard

    assert url_guard.validate_outbound_url("https://1.1.1.1/path") == "https://1.1.1.1/path"


def test_safe_http_get_blocks_redirect_to_private_ip():
    from backend.parsers import url_guard

    class FakeClient:
        def __init__(self):
            self.calls = []

        def get(self, url, **kwargs):
            self.calls.append(url)
            if len(self.calls) > 1:
                raise AssertionError("redirect target must not be requested")
            return SimpleNamespace(
                status_code=302,
                headers={"location": "http://127.0.0.1/secret"},
            )

    fake = FakeClient()
    with pytest.raises(url_guard.UnsafeURLError):
        url_guard.safe_http_get(fake, "https://1.1.1.1/start")
    assert fake.calls == ["https://1.1.1.1/start"]


def _install_fake_httpx(monkeypatch, text="<html><body>ok</body></html>"):
    from backend.app import net_guard
    from backend.parsers import url_guard

    instances = []

    class FakeResponse:
        status_code = 200
        headers = {"content-type": "text/html"}
        is_redirect = False

        def __init__(self):
            self.content = text.encode("utf-8")

        @property
        def text(self):
            return text

        def json(self):
            return {}

    class FakeClient:
        def __init__(self, **kwargs):
            self.kwargs = kwargs
            self.calls = []
            instances.append(self)

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def get(self, url, **kwargs):
            self.calls.append((url, kwargs))
            return FakeResponse()

    monkeypatch.setattr(httpx, "Client", FakeClient)
    monkeypatch.setattr(url_guard, "validate_outbound_url", lambda url: url)
    monkeypatch.setattr(net_guard, "ensure_public_url", lambda url: url)
    return instances


def test_parsers_do_not_disable_tls_verification(monkeypatch):
    instances = _install_fake_httpx(monkeypatch)

    assert web_parser._fetch("https://example.com/page") is not None
    assert instances[-1].kwargs.get("verify", True) is not False

    assert HTMLParser(rate_limit_delay=0, max_retries=0).fetch("https://example.com/page") is not None
    assert instances[-1].kwargs.get("verify", True) is not False

    telegram_parser.parse_telegram_detailed("@demo")
    assert instances[-1].kwargs.get("verify", True) is not False


def test_init_db_skips_migration_on_unsupported_dialect(monkeypatch):
    from backend.db import database

    conn = MagicMock()
    conn.dialect.name = "mysql"
    fake_engine = MagicMock()
    fake_engine.begin.return_value.__enter__.return_value = conn
    monkeypatch.setattr(database, "engine", fake_engine)
    monkeypatch.setattr(database.Base.metadata, "create_all", lambda **kwargs: None)

    database.init_db()

    fake_engine.begin.assert_called_once()
    conn.exec_driver_sql.assert_not_called()


# ---------------- Rate limiter & consent ----------------
def test_rate_limit_status_requires_admin_and_hides_personal_data(client, user_headers, admin_headers):
    login_rate_limiter.reset()
    req = _client_request("198.51.100.77")
    try:
        for _ in range(login_rate_limiter.max_failed_attempts):
            login_rate_limiter.record_failure(req, email="victim-secret@example.com")

        assert client.get("/api/auth/rate-limit-status").status_code == 401
        assert client.get("/api/auth/rate-limit-status", headers=user_headers).status_code == 403
        response = client.get("/api/auth/rate-limit-status", headers=admin_headers)
        assert response.status_code == 200
        data = response.json()
        assert "lockouts" not in data
        assert "victim-secret@example.com" not in response.text
        assert "198.51.100.77" not in response.text
    finally:
        login_rate_limiter.reset()


def test_rate_limiter_ignores_spoofed_headers_from_untrusted_peer():
    limiter = LoginRateLimiter()
    req = _client_request(
        "203.0.113.10",
        headers={"x-forwarded-for": "198.51.100.5", "x-real-ip": "198.51.100.6"},
    )
    assert limiter.get_client_ip(req) == "203.0.113.10"

    trusted = _client_request(
        "127.0.0.1",
        headers={"x-forwarded-for": "203.0.113.195, 198.51.100.1"},
    )
    assert limiter.get_client_ip(trusted) == "203.0.113.195"


def test_rate_limiter_prunes_expired_attempts_and_lockouts():
    limiter = LoginRateLimiter(max_failed_attempts=2, lockout_seconds=0.05, window_seconds=0.05)
    req = _client_request("198.51.100.9")
    limiter.record_failure(req, email="expired@example.com")
    limiter.record_failure(req, email="expired@example.com")
    time.sleep(0.15)

    stats = limiter.get_stats()
    assert stats["active_lockouts_count"] == 0
    assert stats["tracked_keys_count"] == 0
    assert limiter._attempts == {}
    assert limiter._lockouts == {}


def test_register_stores_hashed_consent_ip_and_ignores_forwarded_headers(client):
    email = f"consent_{uuid.uuid4().hex[:12]}@test.local"
    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": "Secure123!", "consent": True},
        headers={"X-Forwarded-For": "198.51.100.200", "X-Real-IP": "198.51.100.201"},
    )
    assert response.status_code == 201, response.text
    user_id = response.json()["user"]["id"]
    try:
        with SessionLocal() as db:
            consent = db.query(UserConsent).filter(UserConsent.user_id == user_id).first()
            assert consent is not None
            assert consent.ip_hash == hash_token("testclient")
            assert consent.ip_hash != hash_token("198.51.100.200")
            assert consent.ip_hash != hash_token("198.51.100.201")
    finally:
        _delete_user(user_id)


# ---------------- News / history / bookmarks ----------------
def test_history_limit_validation(client, user_headers, news_factory):
    news_id = news_factory()
    with SessionLocal() as db:
        user = db.query(User).filter(User.email == "user@pulsenews.local").first()
        db.add(ViewHistory(user_id=user.id, news_id=news_id))
        db.commit()
    assert client.get("/api/users/history?limit=-1", headers=user_headers).status_code == 422
    assert client.get("/api/users/history?limit=0", headers=user_headers).json() == []


def test_share_links_reject_untrusted_base_url(client, news_factory):
    news_id = news_factory()
    evil = client.get(f"/api/news/{news_id}/share", params={"base_url": "https://evil.example"})
    assert evil.status_code == 400
    userinfo = client.get(
        f"/api/news/{news_id}/share",
        params={"base_url": "http://localhost:5173@evil.example"},
    )
    assert userinfo.status_code == 400

    local = client.get(
        f"/api/news/{news_id}/share",
        params={"base_url": "http://localhost:5173/"},
    )
    assert local.status_code == 200
    assert local.json()["url"] == f"http://localhost:5173/news/{news_id}"


def test_blocked_news_hidden_from_public_endpoints(client, user_headers, news_factory):
    news_id = news_factory(content_status="blocked")
    assert client.get(f"/api/news/{news_id}").status_code == 404
    assert client.get(f"/api/news/{news_id}/similar").status_code == 404
    assert client.get(f"/api/news/{news_id}/share").status_code == 404
    summary = client.post(f"/api/news/{news_id}/summary", headers=user_headers)
    assert summary.status_code == 404


def test_feed_search_escapes_like_wildcards(client, news_factory):
    key = uuid.uuid4().hex
    percent_id = news_factory(title=f"Скидка 100%{key}")
    plain_id = news_factory(title=f"Скидка 100 {key}")
    response = client.get("/api/news", params={"query": f"%{key}"})
    assert response.status_code == 200
    ids = [item["id"] for item in response.json()["items"]]
    assert ids == [percent_id]
    assert plain_id not in ids

    underscore_key = uuid.uuid4().hex
    underscore_id = news_factory(title=f"Код A_{underscore_key}")
    other_id = news_factory(title=f"Код AX{underscore_key}")
    response = client.get("/api/news", params={"query": f"_{underscore_key}"})
    assert response.status_code == 200
    ids = [item["id"] for item in response.json()["items"]]
    assert ids == [underscore_id]
    assert other_id not in ids


def test_news_views_increment_is_atomic(news_factory):
    from backend.api import news as news_api

    news_id = news_factory()
    with SessionLocal() as s1, SessionLocal() as s2:
        first_row = s1.get(News, news_id)
        second_row = s2.get(News, news_id)
        assert first_row.views_count == 0
        assert second_row.views_count == 0

        first = news_api.get_news_detail(news_id=news_id, db=s1, current_user=None)
        assert first.views_count == 1
        second = news_api.get_news_detail(news_id=news_id, db=s2, current_user=None)
        assert second.views_count == 2

    with SessionLocal() as db:
        assert db.get(News, news_id).views_count == 2


def test_ai_summary_quota_is_atomic(client, news_factory):
    from backend.api import news as news_api

    user_id, _, _ = _register(client, "quota")
    news_id = news_factory()
    try:
        with SessionLocal() as db:
            pref = db.get(UserPreference, user_id)
            pref.ai_usage_date = date.today().isoformat()
            pref.ai_usage_count = 4
            db.commit()

        with SessionLocal() as s1, SessionLocal() as s2:
            u1 = s1.get(User, user_id)
            u2 = s2.get(User, user_id)
            assert u1.preferences.ai_usage_count == 4
            assert u2.preferences.ai_usage_count == 4

            first = news_api.get_ai_summary(news_id=news_id, db=s1, current_user=u1)
            assert first.quota_left == 0

            with pytest.raises(HTTPException) as excinfo:
                news_api.get_ai_summary(news_id=news_id, db=s2, current_user=u2)
            assert excinfo.value.status_code == 429

        with SessionLocal() as db:
            pref = db.get(UserPreference, user_id)
            assert pref.ai_usage_count == 5
            assert pref.ai_usage_date == date.today().isoformat()
    finally:
        _delete_user(user_id)


def test_bookmark_integrity_error_race_returns_existing(client, news_factory):
    from backend.api import bookmarks as bookmarks_api
    from sqlalchemy.orm import Session

    user_id, _, _ = _register(client, "bookmark")
    news_id = news_factory()
    db = SessionLocal()
    other_id = {}
    try:
        user = db.get(User, user_id)
        original_commit = Session.commit
        triggered = {"done": False}

        def racing_commit(self, *args, **kwargs):
            if self is db and not triggered["done"]:
                triggered["done"] = True
                with SessionLocal() as other:
                    bookmark = Bookmark(user_id=user_id, news_id=news_id)
                    other.add(bookmark)
                    other.flush()
                    other_id["value"] = bookmark.id
                    other.commit()
            return original_commit(self, *args, **kwargs)

        with patch.object(Session, "commit", racing_commit):
            result = bookmarks_api.add_bookmark(
                payload=BookmarkCreate(news_id=news_id),
                current_user=user,
                db=db,
            )

        assert result["created"] is False
        assert result["id"] == other_id["value"]
    finally:
        db.close()
        with SessionLocal() as cleanup:
            cleanup.query(Bookmark).filter(
                Bookmark.user_id == user_id, Bookmark.news_id == news_id
            ).delete()
            cleanup.commit()
        _delete_user(user_id)


def test_list_bookmarks_avoids_n_plus_one_queries(client, entity_factory, news_factory):
    from sqlalchemy import event
    from backend.api import bookmarks as bookmarks_api

    user_id, _, _ = _register(client, "nplus")
    tag = entity_factory("tags")
    with SessionLocal() as db:
        category_id = db.query(Category.id).first()[0]
        region_id = db.query(News.region_id).filter(News.region_id.isnot(None)).first()
        region_id = region_id[0] if region_id else None
    news_ids = [
        news_factory(category_id=category_id, region_id=region_id, tag_ids=[tag["id"]])
        for _ in range(3)
    ]
    try:
        with SessionLocal() as db:
            for news_id in news_ids:
                db.add(Bookmark(user_id=user_id, news_id=news_id))
            db.commit()

        with SessionLocal() as db:
            user = db.get(User, user_id)
            statements = []

            def before_cursor(conn, cursor, statement, parameters, context, executemany):
                if statement.lstrip().upper().startswith("SELECT"):
                    statements.append(statement)

            event.listen(db_engine, "before_cursor_execute", before_cursor)
            try:
                result = bookmarks_api.list_bookmarks(current_user=user, db=db)
            finally:
                event.remove(db_engine, "before_cursor_execute", before_cursor)

            assert len(result) == 3
            assert len(statements) <= 6, f"too many SELECTs: {len(statements)}"
            assert all(item.news.source is not None for item in result)
    finally:
        with SessionLocal() as cleanup:
            cleanup.query(Bookmark).filter(Bookmark.user_id == user_id).delete()
            cleanup.commit()
        _delete_user(user_id)


def test_csv_export_neutralizes_formula_injection(client, news_factory):
    user_id, _, headers = _register(client, "csv")
    news_id = news_factory(title=f'=HYPERLINK("http://evil.example","click") {uuid.uuid4().hex}')
    now = datetime.utcnow()
    try:
        with SessionLocal() as db:
            db.add(Subscription(
                id=f"csv-{uuid.uuid4().hex}",
                user_id=user_id,
                owner_slot=user_id,
                plan_id="monthly",
                started_at=now,
                expires_at=now + timedelta(days=30),
                auto_renew=False,
            ))
            db.add(Bookmark(user_id=user_id, news_id=news_id))
            db.commit()

        response = client.get("/api/bookmarks/export", params={"format": "csv"}, headers=headers)
        assert response.status_code == 200
        rows = list(csv.DictReader(io.StringIO(response.text.lstrip("\ufeff"))))
        assert len(rows) == 1
        assert rows[0]["title"].startswith("'=")
    finally:
        with SessionLocal() as cleanup:
            cleanup.query(Subscription).filter(Subscription.user_id == user_id).delete()
            cleanup.query(Bookmark).filter(Bookmark.user_id == user_id).delete()
            cleanup.commit()
        _delete_user(user_id)


# ---------------- Admin / catalog invariants ----------------
def test_last_active_admin_cannot_be_demoted_or_deactivated(client, admin_headers):
    with SessionLocal() as db:
        admin_role = db.query(Role).filter(Role.name == "admin").first()
        user_role = db.query(Role).filter(Role.name == "user").first()
        admin = db.query(User).filter(User.email == "admin@pulsenews.local").first()
        admin_id = admin.id
        original_role_id = admin.role_id
        original_status = admin.status
        assert original_role_id == admin_role.id

    for payload in ({"role": "user"}, {"status": "inactive"}, {"status": "banned"}):
        try:
            response = client.put(f"/api/admin/users/{admin_id}", json=payload, headers=admin_headers)
            assert response.status_code == 400
            with SessionLocal() as db:
                current = db.get(User, admin_id)
                assert current.status == "active"
                assert current.role_id == admin_role.id
        finally:
            with SessionLocal() as db:
                current = db.get(User, admin_id)
                current.role_id = original_role_id
                current.status = original_status
                db.commit()
    assert user_role.id != admin_role.id


def test_catalog_update_rejects_duplicates_excluding_self(admin_client, entity_factory):
    cases = []
    for kind, keys in (
        ("tags", ("name", "slug")),
        ("regions", ("name", "code")),
        ("languages", ("name", "code")),
        ("sources", ("url",)),
    ):
        first = entity_factory(kind)
        second = entity_factory(kind)
        cases.append((kind, second, keys, first))

    created_categories = []
    try:
        for suffix in ("A", "B"):
            created = admin_client.post(
                "/api/categories",
                json={"name": f"QA cat {uuid.uuid4().hex} {suffix}", "slug": f"qa-cat-{uuid.uuid4().hex}"},
            )
            assert created.status_code == 201, created.text
            created_categories.append(created.json())
        cases.append(("categories", created_categories[1], ("name", "slug"), created_categories[0]))

        for kind, target, keys, other in cases:
            path = f"/api/{kind}/{target['id']}"
            for key in keys:
                response = admin_client.put(path, json={key: other[key]})
                expected = 409 if kind == "categories" else 400
                assert response.status_code == expected, f"{kind}.{key}: {response.text}"
                fresh = admin_client.get(path)
                assert fresh.status_code == 200
                assert fresh.json()[key] == target[key]
    finally:
        with SessionLocal() as db:
            for item in created_categories:
                row = db.get(Category, item["id"])
                if row is not None:
                    db.delete(row)
            db.commit()

    tag = entity_factory("tags")
    same = admin_client.put(f"/api/tags/{tag['id']}", json={"name": tag["name"], "slug": tag["slug"]})
    assert same.status_code == 200


def test_source_update_enforces_legal_consent(admin_client, entity_factory):
    source = entity_factory("sources")
    path = f"/api/sources/{source['id']}"

    rejected = admin_client.put(path, json={"legal_consent_flag": False})
    assert rejected.status_code == 400
    assert admin_client.get(path).json()["legal_consent_flag"] is True

    paused = admin_client.put(path, json={"legal_consent_flag": False, "status": "paused"})
    assert paused.status_code == 200
    assert paused.json()["legal_consent_flag"] is False
    assert paused.json()["status"] == "paused"

    reactivated = admin_client.put(path, json={"status": "active"})
    assert reactivated.status_code == 400
    assert admin_client.get(path).json()["status"] == "paused"

    allowed = admin_client.put(path, json={"status": "active", "legal_consent_flag": True})
    assert allowed.status_code == 200
    assert allowed.json()["status"] == "active"


# ---------------- ML input bounds & dates ----------------
@pytest.mark.parametrize(
    "path,payload",
    [
        ("/api/ml/analyze", {"title": "x" * 1001}),
        ("/api/ml/analyze", {"title": "ok", "content": "x" * 20001}),
        ("/api/ml/analyze", {"title": "ok", "raw_date": "x" * 101}),
        ("/api/ml/deduplicate", {"title1": "a", "title2": "b", "content1": "x" * 20001}),
        ("/api/ml/deduplicate", {"title1": "a", "title2": "b", "content2": "x" * 20001}),
        ("/api/ml/simhash", {"text": "x" * 20001}),
    ],
)
def test_ml_payload_bounds(client, user_headers, path, payload):
    response = client.post(path, json=payload, headers=user_headers)
    assert response.status_code == 422


def test_detect_date_normalizes_offsets_and_fractions():
    assert detect_date(raw_date="2026-03-20T11:30:00+03:00") == datetime(2026, 3, 20, 8, 30)
    assert detect_date(raw_date="2026-03-20T11:30:00Z") == datetime(2026, 3, 20, 11, 30)
    assert detect_date(raw_date="2026-03-20T11:30:00.123456Z") == datetime(
        2026, 3, 20, 11, 30, 0, 123456
    )


# ---------------- Deployment & CI static checks ----------------
def test_deploy_configs_do_not_embed_secrets_or_wildcard_cors():
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert "SECRET_KEY: ${SECRET_KEY:?" in compose
    assert "pulsenews-compose-secret" not in compose
    assert "DEMO_MODE" not in compose
    assert 'CORS_ORIGINS: "*"' not in compose
    assert "CORS_ORIGINS: ${CORS_ORIGINS:-http://localhost:5173}" in compose
    assert "ML_RATE_LIMIT_PER_MINUTE" in compose

    release = (ROOT / "deploy/yandex-cloud/release.py").read_text(encoding="utf-8")
    assert '"REQUIRE_POSTGRES": "true"' in release
    assert '"CORS_ORIGINS": ""' in release
    assert "DEMO_MODE" not in release
    assert '"SECRET_KEY"' in release
    assert "pulsenews-super-secret-key-2026" not in release

    workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert "ruff check backend deploy/yandex-cloud qa/load" in workflow
    assert "python -m pytest qa/backend/test_*.py" in workflow
    assert "python -m unittest discover -s deploy/yandex-cloud" in workflow
    assert "npm run build" in workflow
    assert "admin.config.js" in workflow
    assert "subscription.config.js" in workflow
    assert "CORS_ORIGINS=*" not in workflow
    assert "DEMO_MODE" not in workflow

    cd_workflow = (ROOT / ".github/workflows/cd-yandex-cloud.yml").read_text(encoding="utf-8")
    assert "id-token: write" in cd_workflow
    assert "persist-credentials: false" in cd_workflow
    assert "python deploy/yandex-cloud/release.py" in cd_workflow
    assert "CORS_ORIGINS=*" not in cd_workflow
    assert "DEMO_MODE" not in cd_workflow
    assert "secrets." not in cd_workflow

    env_example = (ROOT / "backend/.env.example").read_text(encoding="utf-8")
    assert "change-me" not in env_example
    assert "DEMO_MODE" not in env_example
    assert "SECRET_KEY=" in env_example
    assert "ENV=development" in env_example
    assert "ML_RATE_LIMIT_PER_MINUTE=60" in env_example
    assert "CORS_ORIGINS=*" not in env_example
    assert "CORS_ORIGINS=http://localhost:5173" in env_example
    assert "FRONTEND_URL=" in env_example
    assert "TRUSTED_PROXIES=" in env_example

    seed_script = (ROOT / "scripts/seed_dev.py").read_text(encoding="utf-8")
    assert "is_production" in seed_script
    assert "seed_dev_accounts" in seed_script

    seed_module = (ROOT / "backend/db/seed.py").read_text(encoding="utf-8")
    assert "seed_dev_accounts" in seed_module
    assert "Demo123!" not in seed_module
    assert "Admin123!" not in seed_module

    auth_page = (ROOT / "frontend/src/pages/AuthPage.jsx").read_text(encoding="utf-8")
    assert "DEMO_ACCOUNTS" not in auth_page
    assert "Demo123!" not in auth_page
    assert "Admin123!" not in auth_page

    api_js = (ROOT / "frontend/src/lib/api.js").read_text(encoding="utf-8")
    assert "localStorage" not in api_js
    assert "IDEMPOTENCY_STORAGE_PREFIX = 'pn_idempotency_'" in api_js
    session_lines = [line for line in api_js.splitlines() if "sessionStorage" in line]
    assert session_lines and all("bucketKey" in line for line in session_lines)
    assert "X-CSRF-Token" in api_js
    assert "credentials: 'include'" in api_js

    auth_context = (ROOT / "frontend/src/context/AuthContext.jsx").read_text(encoding="utf-8")
    assert "localStorage" not in auth_context
    assert "sessionStorage" not in auth_context
    assert "refreshAccessToken" in auth_context

    readme = (ROOT / "deploy/yandex-cloud/README.md").read_text(encoding="utf-8")
    assert "pulsenews-super-secret-key-2026" not in readme
    assert "не менее 32 байт" in readme
    assert "DEMO_MODE" not in readme

    dockerfile = (ROOT / "frontend/Dockerfile").read_text(encoding="utf-8")
    assert "COPY package.json package-lock.json ./" in dockerfile
    assert "npm ci" in dockerfile

    nginx = (ROOT / "frontend/nginx.conf").read_text(encoding="utf-8")
    assert "server_tokens off;" in nginx
    assert "X-Content-Type-Options" in nginx
    assert "X-Frame-Options" in nginx
    assert "Referrer-Policy" in nginx
    assert "X-Forwarded-For $remote_addr;" in nginx
