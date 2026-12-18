import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, text
from sqlalchemy.exc import OperationalError, TimeoutError as PoolTimeout
from sqlalchemy.orm import sessionmaker

from backend.app.config import settings
from backend.db import database
from backend.db.models import Source, User
from backend.db.session import build_engine, is_unavailable
from backend.main import app
from backend.parsers import runner


def test_database_disappears_and_recovers(tmp_path, monkeypatch):
    directory = tmp_path / "online"
    offline = tmp_path / "offline"
    monkeypatch.setattr(settings, "DATABASE_URL", f"sqlite:///{(directory / 'test.db').as_posix()}")
    monkeypatch.setattr(settings, "RECONNECT_BACKOFF", 0.05)
    engine = build_engine()
    monkeypatch.setattr(database, "engine", engine)
    monkeypatch.setattr(database, "SessionLocal", sessionmaker(bind=engine))

    def assert_down(client):
        health = client.get("/api/health")
        assert health.status_code == 503
        assert health.json() == {"db": "down"}
        for route in ("/api/news", "/api/tags"):
            response = client.get(route)
            assert response.status_code == 503
            assert response.json() == {"detail": "База данных временно недоступна"}

    def await_recovery(client):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            response = client.get("/api/health")
            if response.status_code == 200:
                assert response.json()["db"] == "up"
                assert client.get("/api/news").status_code == 200
                return
            time.sleep(0.05)
        raise AssertionError("Database did not recover")

    try:
        with TestClient(app) as client:
            assert_down(client)
            directory.mkdir()
            await_recovery(client)
            engine.dispose()
            directory.rename(offline)
            assert_down(client)
            offline.rename(directory)
            await_recovery(client)
    finally:
        engine.dispose()


def test_disconnect_rolls_back_registration(client, caplog):
    email = "rollback@example.com"

    def disconnect(conn, cursor, statement, parameters, context, executemany):
        if statement.lower().startswith("insert into user_sessions"):
            cursor.connection.close()

    event.listen(database.engine, "before_cursor_execute", disconnect)
    try:
        response = client.post("/api/auth/register", json={
            "email": email, "password": "Secure123!", "consent": True,
        })
    finally:
        event.remove(database.engine, "before_cursor_execute", disconnect)

    assert response.status_code == 503
    assert email not in caplog.text
    assert email not in response.text
    with database.SessionLocal() as db:
        assert db.query(User).filter_by(email=email).first() is None
    assert client.get("/api/health").status_code == 200


def test_pool_and_statement_timeouts(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATABASE_URL", f"sqlite:///{(tmp_path / 'pool.db').as_posix()}")
    monkeypatch.setattr(settings, "DB_TIMEOUT", 1)
    monkeypatch.setattr(settings, "POOL_SIZE", 1)
    engine = build_engine()
    try:
        with engine.connect() as conn:
            with pytest.raises(PoolTimeout):
                engine.connect()
            with pytest.raises(OperationalError) as failure:
                conn.execute(text(
                    "WITH RECURSIVE seq(n) AS (VALUES(1) UNION ALL SELECT n+1 FROM seq) "
                    "SELECT sum(n) FROM seq"
                ))
            assert is_unavailable(failure.value)
            stale = conn.connection.driver_connection
        stale.close()
        with engine.connect() as conn:
            assert conn.connection.driver_connection is not stale
            assert conn.execute(text("SELECT 1")).scalar_one() == 1
    finally:
        engine.dispose()


def test_parser_batch_rolls_back_completed_source(client, admin_headers, monkeypatch):
    processed = []

    def parse_source(db, source, allow_telegram):
        if processed:
            db.connection().connection.driver_connection.close()
            db.execute(text("SELECT 1"))
        processed.append(source.id)
        source.status = "paused"
        db.flush()
        return {"created": 0, "duplicates": 0}

    monkeypatch.setattr(runner, "parse_source", parse_source)
    response = client.post("/api/parser/run-web", headers=admin_headers)
    assert response.status_code == 503
    assert len(processed) == 1
    with database.SessionLocal() as db:
        assert db.get(Source, processed[0]).status == "active"
