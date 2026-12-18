"""Regression tests for the security hardening of the staging release."""
import socket

import pytest

from backend.app.config import Settings
from backend.app.net_guard import UnsafeUrl, ensure_public_url


def test_parser_requires_authentication(client):
    response = client.post("/api/parser/run-web")
    assert response.status_code == 401


def test_parser_rejects_non_admin(client, user_headers):
    response = client.post("/api/parser/test", json={"url": "https://example.com"}, headers=user_headers)
    assert response.status_code == 403


def test_parser_status_is_available_to_admin(client, admin_headers):
    response = client.get("/api/parser/status", headers=admin_headers)
    assert response.status_code == 200


def test_parser_test_blocks_a_private_url(client, admin_headers):
    response = client.post("/api/parser/test", json={"url": "http://127.0.0.1:8000/"}, headers=admin_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is False
    assert "non-public" in body["error"]


@pytest.mark.parametrize("url", [
    "http://127.0.0.1/",
    "http://127.0.0.1:8000/api/health",
    "http://169.254.169.254/latest/meta-data",
    "http://[::1]/",
    "http://10.0.0.5/",
    "http://192.168.1.1/",
    "file:///etc/passwd",
    "ftp://example.com/",
    "https://user:pass@example.com/",
])
def test_net_guard_blocks_unsafe_targets(url):
    with pytest.raises(UnsafeUrl):
        ensure_public_url(url)


def test_net_guard_allows_a_public_host(monkeypatch):
    def resolve(host, port, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]

    monkeypatch.setattr(socket, "getaddrinfo", resolve)
    assert ensure_public_url("https://example.com/feed") == "https://example.com/feed"


def test_cors_is_closed_by_default(monkeypatch):
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    assert Settings(_env_file=None).cors_origins == []


def test_postgres_requires_private_secret():
    with pytest.raises(RuntimeError, match="private SECRET_KEY"):
        Settings(
            REQUIRE_POSTGRES=True,
            DATABASE_URL="postgresql://pulse:secret@db/pulse",
            SECRET_KEY="short",
            _env_file=None,
        )


def test_production_requires_private_secret():
    with pytest.raises(RuntimeError, match="private SECRET_KEY"):
        Settings(ENV="production", SECRET_KEY="", _env_file=None)
