"""Проверки отказоустойчивости БД и ML, алертов и восстановления (#74)."""
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from backend.app import alerts
from backend.app.config import settings
from backend.app.security import create_access_token
from backend.db import database
from backend.db.database import Base
from backend.db.models import News, Source, Tag
from backend.db.session import build_engine
from backend.main import app
from backend.ml_models import service as ml_service
from backend.parsers import runner


def _alert_lines(caplog):
    return [record.getMessage() for record in caplog.records
            if record.name == "pulsenews.alerts" and record.getMessage().startswith("ALERT ")]


def _reset_db_alert_latch():
    if hasattr(app.state, "db_alert_latched"):
        app.state.db_alert_latched = False


def test_database_outage_returns_503_alerts_and_recovers(tmp_path, monkeypatch, caplog):
    directory = tmp_path / "online"
    offline = tmp_path / "offline"
    monkeypatch.setattr(settings, "DATABASE_URL", f"sqlite:///{(directory / 'test.db').as_posix()}")
    monkeypatch.setattr(settings, "RECONNECT_BACKOFF", 0.05)
    engine = build_engine()
    monkeypatch.setattr(database, "engine", engine)
    monkeypatch.setattr(database, "SessionLocal", sessionmaker(bind=engine))
    _reset_db_alert_latch()
    caplog.set_level(logging.INFO)

    def assert_down(client):
        started = time.monotonic()
        for path in ("/api/health", "/api/news?query=user@example.com&secret=topsecret-value", "/api/tags"):
            response = client.get(path)
            assert response.status_code == 503, (path, response.status_code, response.text)
            assert "Traceback" not in response.text
            assert "topsecret-value" not in response.text
            assert "user@example.com" not in response.text
        assert time.monotonic() - started < 3, "503 must be returned without hanging"
        assert client.get("/api/health").json() == {"db": "down"}
        assert client.get("/api/news").json() == {"detail": "База данных временно недоступна"}

    try:
        with TestClient(app) as client:
            assert_down(client)
            alerts_after_first_outage = _alert_lines(caplog)
            assert any("database.unavailable" in line for line in alerts_after_first_outage)
            # Repeated calls during a long outage do not spam one alert per request.
            for _ in range(8):
                assert client.get("/api/news").status_code == 503
            assert len(_alert_lines(caplog)) == len(alerts_after_first_outage)

            directory.mkdir()
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline:
                health = client.get("/api/health")
                if health.status_code == 200:
                    break
                time.sleep(0.05)
            else:
                raise AssertionError("Database did not recover")
            assert health.json()["db"] == "up"
            assert client.get("/api/news").status_code == 200
            lines = _alert_lines(caplog)
            assert any("database.recovered" in line for line in lines)

            # A second outage is reported again after recovery.
            engine.dispose()
            directory.rename(offline)
            assert client.get("/api/health").status_code == 503
            assert sum("database.unavailable" in line for line in _alert_lines(caplog)) >= 2
            offline.rename(directory)
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline:
                if client.get("/api/health").status_code == 200:
                    break
                time.sleep(0.05)
            else:
                raise AssertionError("Database did not recover after second outage")
    finally:
        engine.dispose()
        _reset_db_alert_latch()
        app.state.initializing = False

    backend_logged = "\n".join(
        record.getMessage() for record in caplog.records
        if record.name.startswith(("pulsenews", "uvicorn"))
    )
    assert "topsecret-value" not in backend_logged
    assert "user@example.com" not in backend_logged
    assert settings.SECRET_KEY not in caplog.text
    assert "Traceback" not in caplog.text


def test_ml_outage_degrades_other_features_still_work_and_recovers(client, user_headers, monkeypatch, caplog):
    breaker = ml_service.ml_circuit_breaker
    original_analyze = ml_service._raw_analyze
    original_summary = ml_service._raw_generate_summary
    original_timeout = breaker.recovery_timeout
    breaker.reset()
    breaker.recovery_timeout = 30.0
    caplog.set_level(logging.INFO)
    pii_error = "ML backend failed: password=Sup3rSecret user@example.com token=abc123"

    def broken(*args, **kwargs):
        raise RuntimeError(pii_error)

    monkeypatch.setattr(ml_service, "_raw_analyze", broken)
    monkeypatch.setattr(ml_service, "_raw_generate_summary", broken)
    payload = {
        "title": "Нейросеть в Москве: user@example.com",
        "content": "Технологическая новость с телефоном +79990000000.",
    }
    try:
        for _ in range(breaker.failure_threshold):
            response = client.post("/api/ml/analyze", json=payload, headers=user_headers)
            assert response.status_code == 200, response.text
            body = response.json()
            assert body["status"] == "fallback" and body["is_fallback"] is True
            assert body["category"] and body["tags"]

        status = client.get("/api/ml/status", headers=user_headers).json()
        assert status["state"] == "OPEN" and status["healthy"] is False
        lines = _alert_lines(caplog)
        assert any("ml.degraded" in line and "circuit_open" in line for line in lines)

        # Other features do not depend on ML and continue serving requests.
        assert client.get("/api/news").status_code == 200
        assert client.get("/api/health").json()["ml_status"] == "OPEN"
        summary = client.post("/api/ml/summary", json=payload, headers=user_headers)
        assert summary.status_code == 200
        assert summary.json()["status"] == "fallback"

        # Automatic recovery after the timeout: first successful probe closes the breaker.
        breaker.recovery_timeout = 0.05
        time.sleep(0.08)
        monkeypatch.setattr(ml_service, "_raw_analyze", original_analyze)
        monkeypatch.setattr(ml_service, "_raw_generate_summary", original_summary)
        recovered = client.post("/api/ml/analyze", json=payload, headers=user_headers)
        assert recovered.status_code == 200
        assert recovered.json().get("status") != "fallback"
        status = client.get("/api/ml/status", headers=user_headers).json()
        assert status["state"] == "CLOSED" and status["healthy"] is True
        assert any("ml.recovered" in line for line in _alert_lines(caplog))
    finally:
        breaker.reset()
        breaker.recovery_timeout = original_timeout

    logged = caplog.text
    assert "Sup3rSecret" not in logged
    assert "abc123" not in logged
    assert "user@example.com" not in logged
    assert "+79990000000" not in logged


def test_ml_works_when_database_is_unavailable(tmp_path, monkeypatch, caplog):
    directory = tmp_path / "online"
    monkeypatch.setattr(settings, "DATABASE_URL", f"sqlite:///{(directory / 'test.db').as_posix()}")
    monkeypatch.setattr(settings, "RECONNECT_BACKOFF", 0.05)
    engine = build_engine()
    monkeypatch.setattr(database, "engine", engine)
    monkeypatch.setattr(database, "SessionLocal", sessionmaker(bind=engine))
    breaker = ml_service.ml_circuit_breaker
    breaker.reset()
    _reset_db_alert_latch()
    try:
        with TestClient(app) as client:
            # Give the startup reconnect a brief chance to fail on the missing directory.
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                if client.get("/api/health").status_code == 503:
                    break
                time.sleep(0.05)
            assert client.get("/api/news").status_code == 503

            headers = {"Authorization": f"Bearer {create_access_token({'sub': '1', 'sid': 1, 'role': 'user'})}"}
            ml_response = client.post("/api/ml/analyze", headers=headers, json={
                "title": "Нейросеть и стартап в Москве",
                "content": "Искусственный интеллект и новые технологии.",
            })
            assert ml_response.status_code == 200, ml_response.text
            assert ml_response.json()["category"]
            assert ml_response.json().get("status") != "fallback"
            assert any("database.unavailable" in line for line in _alert_lines(caplog))
    finally:
        breaker.reset()
        engine.dispose()
        _reset_db_alert_latch()
        app.state.initializing = False


def test_dedup_ml_failure_degrades_to_url_identity_without_blocking(monkeypatch, caplog):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    caplog.set_level(logging.INFO)
    try:
        with Session(engine) as db:
            token = uuid4().hex[:10]
            source = Source(
                type="web", url=f"https://example.test/{token}", name="Resilience source",
                status="active", legal_consent_flag=True, parse_frequency=60,
                source_quality_score=0.8,
            )
            db.add(source)
            db.flush()

            def broken_dedup(*args, **kwargs):
                raise RuntimeError("secret=dedup-secret-987 email=user@example.com")

            monkeypatch.setattr(runner.dedup, "vectorize", broken_dedup)
            draft = {
                "title": f"Нейросеть и технологии {token}",
                "content": f"Искусственный интеллект и стартап в Москве представили платформу {token}.",
                "original_url": f"https://example.test/{token}/1",
                "published_at": datetime(2026, 12, 18, 12, 0),
            }
            news = runner.save_draft(db, source, draft)
            assert news is not None
            db.flush()
            assert db.query(News).filter_by(original_url=draft["original_url"]).count() == 1
            assert any("ml.degraded" in line and "dedup_fallback" in line for line in _alert_lines(caplog))
            assert "dedup-secret-987" not in caplog.text
            assert "user@example.com" not in caplog.text

            # Retry of the same post is idempotent and does not create a duplicate.
            repeated = runner.save_draft(db, source, draft)
            db.flush()
            assert repeated is None
            assert db.query(News).filter_by(original_url=draft["original_url"]).count() == 1
    finally:
        engine.dispose()


def test_ml_recovery_under_concurrent_load(monkeypatch, caplog):
    breaker = ml_service.ml_circuit_breaker
    original_analyze = ml_service._raw_analyze
    original_timeout = breaker.recovery_timeout
    breaker.reset()
    breaker.recovery_timeout = 0.05
    caplog.set_level(logging.INFO)

    def broken(*args, **kwargs):
        raise RuntimeError("secret=concurrent-secret user@example.com")

    monkeypatch.setattr(ml_service, "_raw_analyze", broken)
    barrier = threading.Barrier(8)

    def call_analyze():
        barrier.wait(timeout=10)
        return ml_service.analyze("Новость про нейросети и технологии", "Искусственный интеллект")

    try:
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(lambda _: call_analyze(), range(8)))
        assert all(result.get("category") and result.get("tags") for result in results)
        assert all(result.get("status") == "fallback" for result in results)
        assert breaker.state == "OPEN"
        assert any("ml.degraded" in line for line in _alert_lines(caplog))

        monkeypatch.setattr(ml_service, "_raw_analyze", original_analyze)
        time.sleep(0.08)
        with ThreadPoolExecutor(max_workers=8) as pool:
            recovered = list(pool.map(lambda _: call_analyze(), range(8)))
        assert all(result.get("status") != "fallback" for result in recovered)
        assert breaker.state == "CLOSED"
        assert any("ml.recovered" in line for line in _alert_lines(caplog))
    finally:
        breaker.reset()
        breaker.recovery_timeout = original_timeout

    assert "concurrent-secret" not in caplog.text
    assert "user@example.com" not in caplog.text


def test_alert_emitter_whitelists_fields_and_never_logs_payloads(caplog):
    caplog.set_level(logging.INFO, logger="pulsenews.alerts")
    alerts.emit_alert(
        "ml.degraded", reason="circuit_open", failures=3,
        email="user@example.com", password="secret", token="abc",
        route="/api/news", detail={"phone": "+79990000000"},
    )
    message = _alert_lines(caplog)[-1]
    assert "ml.degraded" in message and "circuit_open" in message
    assert "user@example.com" not in message
    assert "secret" not in message
    assert "abc" not in message
    assert "+79990000000" not in message


def test_idempotent_retry_after_recovery_creates_single_operation(client, admin_headers):
    key = str(uuid4())
    payload = {"name": f"Recovered {key}", "slug": key}
    headers = {**admin_headers, "Idempotency-Key": key}
    first = client.post("/api/tags", headers=headers, json=payload)
    second = client.post("/api/tags", headers=headers, json=payload)
    assert first.status_code == second.status_code == 201, (first.text, second.text)
    assert first.json() == second.json()
    try:
        with database.SessionLocal() as db:
            assert db.query(Tag).filter_by(name=payload["name"]).count() == 1
    finally:
        with database.SessionLocal() as db:
            db.query(Tag).filter_by(name=payload["name"]).delete()
            db.commit()
