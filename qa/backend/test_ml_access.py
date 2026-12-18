"""JWT authentication and per-user rate limiting for /api/ml/* endpoints."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from backend.app.config import settings
from backend.app.rate_limiter import ml_rate_limiter
from backend.app.security import create_access_token, decode_token
from backend.main import app

ML_REQUESTS = [
    ("GET", "/api/ml/status", None),
    ("POST", "/api/ml/analyze", {"title": "Нейросеть и ИИ", "content": "Текст новости"}),
    ("POST", "/api/ml/summary", {"title": "Нейросеть и ИИ", "content": "Текст новости"}),
    ("POST", "/api/ml/deduplicate", {"title1": "Новость", "title2": "Новость"}),
    ("POST", "/api/ml/simhash", {"text": "Текст для хеширования"}),
]


@pytest.fixture(autouse=True)
def _reset_ml_rate_limiter():
    ml_rate_limiter.reset()
    yield
    ml_rate_limiter.reset()


def _call(client, method, path, payload=None, headers=None):
    kwargs = {"headers": headers or {}}
    if payload is not None:
        kwargs["json"] = payload
    return client.request(method, path, **kwargs)


@pytest.mark.parametrize("method,path,payload", ML_REQUESTS)
def test_ml_endpoints_require_jwt(client, method, path, payload):
    response = _call(client, method, path, payload)
    assert response.status_code == 401, response.text
    assert response.headers.get("www-authenticate") == "Bearer"


@pytest.mark.parametrize("kind", ["malformed", "expired", "wrong_signature"])
def test_ml_endpoints_reject_invalid_access_tokens(client, user_headers, kind):
    token = user_headers["Authorization"].split(" ", 1)[1]
    if kind == "malformed":
        token = "not-a-jwt"
    elif kind == "expired":
        token = create_access_token(decode_token(token), expires_delta=timedelta(seconds=-60))
    else:
        head, payload, signature = token.split(".")
        token = f"{head}.{payload}.{'A' if signature[0] != 'A' else 'B'}{signature[1:]}"
    response = _call(
        client,
        "POST",
        "/api/ml/analyze",
        {"title": "Нейросеть", "content": "Текст"},
        {"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 401


def test_ml_endpoints_reject_refresh_token_and_revoked_access(client):
    fresh = TestClient(app)
    login = fresh.post(
        "/api/auth/login",
        json={"email": "user@pulsenews.local", "password": "PnUser!7Kx9mQ2v"},
    )
    assert login.status_code == 200, login.text
    access = login.json()["access_token"]
    refresh = fresh.cookies.get("refresh_token")

    refresh_attempt = fresh.post(
        "/api/ml/analyze",
        json={"title": "Нейросеть", "content": "Текст"},
        headers={"Authorization": f"Bearer {refresh}"},
    )
    assert refresh_attempt.status_code == 401

    csrf = fresh.cookies.get("csrf_token")
    logout = fresh.post("/api/auth/logout", headers={"X-CSRF-Token": csrf})
    assert logout.status_code == 200
    revoked = fresh.post(
        "/api/ml/analyze",
        json={"title": "Нейросеть", "content": "Текст"},
        headers={"Authorization": f"Bearer {access}"},
    )
    assert revoked.status_code == 401


def test_ml_valid_token_succeeds_and_reports_rate_limit_headers(client, user_headers):
    response = client.post(
        "/api/ml/analyze",
        json={"title": "Нейросеть установила рекорд", "content": "Искусственный интеллект"},
        headers=user_headers,
    )
    assert response.status_code == 200, response.text
    assert response.headers["X-RateLimit-Limit"] == "60"
    assert int(response.headers["X-RateLimit-Remaining"]) == 59


def test_ml_rate_limit_returns_429_after_configured_requests(client, user_headers, monkeypatch):
    monkeypatch.setattr(settings, "ML_RATE_LIMIT_PER_MINUTE", 3)
    for index in range(3):
        response = client.post(
            "/api/ml/simhash",
            json={"text": "Текст"},
            headers=user_headers,
        )
        assert response.status_code == 200, response.text
        assert response.headers["X-RateLimit-Limit"] == "3"
        assert response.headers["X-RateLimit-Remaining"] == str(2 - index)

    limited = client.post("/api/ml/simhash", json={"text": "Текст"}, headers=user_headers)
    assert limited.status_code == 429
    assert int(limited.headers["Retry-After"]) >= 1
    assert limited.headers["X-RateLimit-Limit"] == "3"
    assert limited.headers["X-RateLimit-Remaining"] == "0"
    assert "лимит" in limited.json()["detail"].lower()


def test_ml_rate_limit_is_per_user(client, user_headers, premium_headers, monkeypatch):
    monkeypatch.setattr(settings, "ML_RATE_LIMIT_PER_MINUTE", 1)
    first = client.post("/api/ml/simhash", json={"text": "Текст"}, headers=user_headers)
    assert first.status_code == 200
    exhausted = client.post("/api/ml/simhash", json={"text": "Текст"}, headers=user_headers)
    assert exhausted.status_code == 429

    other = client.post("/api/ml/simhash", json={"text": "Текст"}, headers=premium_headers)
    assert other.status_code == 200


def test_ml_denied_requests_do_not_consume_quota(client, user_headers):
    for _ in range(5):
        assert client.get("/api/ml/status").status_code == 401
    allowed = client.get("/api/ml/status", headers=user_headers)
    assert allowed.status_code == 200
    assert allowed.headers["X-RateLimit-Remaining"] == "59"


def test_openapi_marks_all_ml_endpoints_as_protected(client):
    schema = client.get("/api/openapi.json").json()
    ml_paths = {
        path: operations
        for path, operations in schema["paths"].items()
        if path.startswith("/api/ml")
    }
    assert ml_paths
    schemes = schema.get("components", {}).get("securitySchemes", {})
    assert schemes

    for path, operations in ml_paths.items():
        for method, operation in operations.items():
            if method not in {"get", "post", "put", "delete", "patch"}:
                continue
            security = operation.get("security")
            assert security, f"{method.upper()} {path} missing OpenAPI security"
            assert any(
                requirement and set(requirement).issubset(schemes)
                for requirement in security
            ), f"{method.upper()} {path} references unknown security scheme"
