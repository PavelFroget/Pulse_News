from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.db.database import SessionLocal
from backend.db.models import IdempotencyKey, News, Region, Tag, User, UserSession
from backend.main import app


@pytest.fixture
def news_url():
    url = f"https://example.test/{uuid4().hex}"
    yield url
    with SessionLocal.begin() as db:
        db.query(News).filter_by(original_url=url).delete()


@pytest.mark.parametrize("route,model,lookup", [
    ("tags", Tag, "name"), ("regions", Region, "name"), ("news", News, "title"),
    ("auth/register", User, "email"),
])
def test_replay_and_conflict(client, admin_headers, route, model, lookup, news_url):
    unique = uuid4().hex[:16]
    payload = {
        "tags": {"name": unique, "slug": unique},
        "regions": {"name": unique, "code": unique},
        "news": {"title": unique, "original_url": news_url,
                 "source_id": client.get("/api/sources").json()[0]["id"]},
        "auth/register": {"email": unique + "@example.test", "password": "Test-strong123!"},
    }[route]
    key = str(uuid4())
    headers = {"Idempotency-Key": key}
    if route != "auth/register":
        headers.update(admin_headers)
    endpoint = "/api/" + route
    first = client.post(endpoint, json=payload, headers=headers)
    repeat = client.post(endpoint, json=dict(reversed(list(payload.items()))), headers=headers)
    assert first.status_code == repeat.status_code == 201, (first.text, repeat.text)
    assert first.json() == repeat.json()
    different = dict(payload)
    different[lookup] = "new" + different[lookup]
    assert client.post(endpoint, json=different, headers=headers).status_code == 409
    with SessionLocal() as db:
        assert db.query(model).filter_by(**{lookup: payload[lookup]}).count() == 1
        assert not db.query(model).filter_by(**{lookup: different[lookup]}).count()
        record = db.query(IdempotencyKey).filter_by(key=key).one()
        if route == "auth/register":
            assert db.query(UserSession).filter_by(user_id=first.json()["user"]["id"]).count() == 1
            assert "refresh_token" not in first.json()
            for value in (payload["password"], first.json()["access_token"]):
                assert value not in record.response and value not in record.request_hash
        else:
            assert client.post(endpoint, headers={"Idempotency-Key": key}, json=payload).status_code == 401


def test_parallel_posts(client, admin_headers):
    key = str(uuid4())
    payload = {"name": key, "slug": key}
    barrier = Barrier(2)

    def submit():
        with TestClient(app) as session:
            barrier.wait(timeout=10)
            response = session.post("/api/tags", headers={**admin_headers, "Idempotency-Key": key}, json=payload)
            assert response.status_code == 201, response.text
            return response.json()

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(submit) for _ in range(2)]
        assert futures[0].result() == futures[1].result()
    with SessionLocal() as db:
        assert db.query(Tag).filter_by(name=key).count() == 1


def test_ttl_and_failed_request(client, admin_headers):
    key = str(uuid4())
    headers = {**admin_headers, "Idempotency-Key": key}
    existing = client.get("/api/tags").json()[0]
    assert client.post("/api/tags", headers=headers, json=existing).status_code == 400
    payload = {"name": key, "slug": key}
    assert client.post("/api/tags", headers=headers, json=payload).status_code == 201
    with SessionLocal.begin() as db:
        db.query(IdempotencyKey).filter_by(key=key).one().created_at = datetime.utcnow() - timedelta(hours=25)
    payload["name"] += "2"
    payload["slug"] += "2"
    assert client.post("/api/tags", headers=headers, json=payload).status_code == 201


def test_key_format(client, admin_headers):
    assert client.post("/api/tags", headers={**admin_headers, "Idempotency-Key": "invalid"},
                       json={"name": "unused", "slug": "unused"}).status_code == 422


def test_key_is_scoped_to_endpoint(client, admin_headers):
    key = str(uuid4())
    headers = {**admin_headers, "Idempotency-Key": key}
    assert client.post("/api/tags", headers=headers, json={"name": key, "slug": key}).status_code == 201
    assert client.post("/api/regions", headers=headers, json={"name": key, "code": key[:16]}).status_code == 201
