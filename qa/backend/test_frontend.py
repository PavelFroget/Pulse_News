import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app.frontend import install_frontend


@pytest.fixture
def site(tmp_path):
    index = '<!doctype html><div id="root"></div>'
    (tmp_path / "index.html").write_text(index, encoding="utf-8")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "index-build.js").write_text("export {};", encoding="utf-8")
    (tmp_path / "robots.txt").write_text("User-agent: *", encoding="utf-8")
    app = FastAPI(docs_url="/api/docs", openapi_url="/api/openapi.json")
    app.get("/api/health")(lambda: {"db": "up"})
    app.post("/api/auth/login")(lambda: {"login": "ok"})
    install_frontend(app, tmp_path, api_prefix="/api")
    with TestClient(app) as client:
        yield client, index


def test_api_only_root(client):
    assert client.get("/").json()["docs"] == "/api/docs"


@pytest.mark.parametrize("path", ["/", "/auth", "/news/1", "/profile", "/unknown-page"])
def test_site_routes_return_index(site, path):
    client, index = site
    response = client.get(path)
    assert response.status_code == 200
    assert response.text == index
    assert response.headers["cache-control"] == "no-cache"
    assert response.headers["x-robots-tag"] == "noindex"
    assert client.head(path).status_code == 200


def test_static_assets_have_correct_content_and_do_not_fall_back(site):
    client, _ = site
    response = client.get("/assets/index-build.js")
    assert response.status_code == 200
    assert "javascript" in response.headers["content-type"]
    assert "immutable" in response.headers["cache-control"]
    assert response.text == "export {};"
    assert client.get("/robots.txt").text == "User-agent: *"
    for path in ("/assets/missing.js", "/assets/missing", "/favicon.ico"):
        assert client.get(path).status_code == 404


def test_site_does_not_capture_api_routes(site):
    client, _ = site
    assert client.get("/api/health").json() == {"db": "up"}
    assert client.get("/api/health/", follow_redirects=False).status_code == 307
    assert client.get("/api/auth/login").status_code == 405
    assert "SwaggerUIBundle" in client.get("/api/docs").text
    assert "/" not in client.get("/api/openapi.json").json()["paths"]
    assert client.post("/auth").status_code == 404
    for path in ("/api", "/api/missing"):
        response = client.get(path)
        assert response.status_code == 404
        assert response.json() == {"detail": "Not Found"}
