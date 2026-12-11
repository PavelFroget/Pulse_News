import logging
from datetime import timedelta

import pytest

from backend.api import auth
from backend.app.security import create_access_token
from backend.app.rate_limiter import LoginRateLimiter


@pytest.mark.parametrize("params", [
    {"limit": 0}, {"limit": 51}, {"limit": "bad"}, {"page": 2**64},
    {"cursor": "bad"}, {"cursor": 0}, {"date_from": "not-a-date"},
    {"source_id": 2**64}, {"query": "x" * 4096}, {"unexpected": "private-marker"},
])
def test_feed_invalid(client, params, caplog):
    response = client.get("/api/news", params=params)
    assert response.status_code == 422
    errors = response.json()["detail"]
    assert errors and all(set(error) == {"type", "loc", "msg"} for error in errors)
    assert "private-marker" not in response.text
    records = [r for r in caplog.records if r.name == "pulsenews.requests"]
    assert records and all("private-marker" not in r.getMessage() for r in records)


def test_feed_boundaries(client):
    response = client.get("/api/news", params={"query": "x" * 500, "limit": 50})
    assert response.status_code == 200
    assert response.json()["items"] == []
    assert client.get("/api/news?cursor=2").json() == client.get("/api/news?page=2").json()
    assert client.get("/api/news/9223372036854775807").status_code == 404
    assert client.get("/api/news/9223372036854775808").status_code == 422


@pytest.mark.parametrize("body", [b"{", b"{}", b'{"email":"bad","password":"private-marker"}',
                                  b'{"email":[],"password":null}'])
def test_login_validation(client, body):
    response = client.post("/api/auth/login", content=body, headers={"Content-Type": "application/json"})
    assert response.status_code == 422
    assert response.json()["detail"]
    assert "private-marker" not in response.text


def test_catalog_boundaries_and_rollback(admin_client):
    url = "/api/categories"
    for name in ("", None, "x" * 101):
        assert admin_client.post(url, json={"name": name, "slug": "boundary"}).status_code == 422
    first = admin_client.post(url, json={"name": "x" * 100, "slug": "boundary-one"})
    second = admin_client.post(url, json={"name": "Boundary two", "slug": "boundary-two"})
    assert first.status_code == second.status_code == 201
    item = f"{url}/{second.json()['id']}"
    assert admin_client.put(item, json={"slug": None}).status_code == 422
    conflict = admin_client.put(item, json={"slug": "boundary-one"})
    assert conflict.status_code == 409
    assert set(conflict.json()) == {"detail"}
    assert admin_client.get(item).json()["slug"] == "boundary-two"


def test_login_rate_limit_http(client, monkeypatch):
    limiter = LoginRateLimiter(max_failed_attempts=2, enabled=True)
    monkeypatch.setattr(auth, "login_rate_limiter", limiter)
    payload = {"email": "missing-boundary@example.test", "password": "invalid"}
    for _ in range(2):
        assert client.post("/api/auth/login", json=payload).status_code == 401
    response = client.post("/api/auth/login", json=payload)
    assert response.status_code == 429
    assert int(response.headers["Retry-After"]) > 0
    assert isinstance(response.json()["detail"], str)

def test_expired_access(client):
    token = create_access_token({"sub": "1"}, timedelta(seconds=-1))
    response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401
    assert token not in response.text


def test_preferences_empty_and_invalid_ids(user_client):
    url = "/api/users/preferences"
    initial = user_client.get(url).json()["favorite_tags"]
    try:
        response = user_client.put(url, json={"favorite_tags": []})
        assert response.status_code == 200
        assert response.json()["favorite_tags"] == []
        assert user_client.put(url, json={"favorite_tags": [2**64]}).status_code == 422
        assert user_client.get("/api/users/history?limit=-1").status_code == 422
    finally:
        assert user_client.put(url, json={"favorite_tags": initial}).status_code == 200


def test_uvicorn_error_access_line_is_private(caplog):
    logger = logging.getLogger("uvicorn.access")
    with caplog.at_level(logging.INFO, logger=logger.name):
        logger.info('%s - "%s %s HTTP/%s" %d', "test-client", "GET", "/?q=private-marker", "1.1", 422)
    assert "private-marker" not in caplog.text
