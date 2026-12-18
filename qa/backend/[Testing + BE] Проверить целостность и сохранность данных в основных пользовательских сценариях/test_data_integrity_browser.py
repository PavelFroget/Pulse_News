import re
import socket
from pathlib import Path
from threading import Thread
from time import monotonic, sleep

import pytest
import uvicorn
from fastapi import FastAPI

from backend.app.frontend import install_frontend
from backend.main import app

pw = pytest.importorskip("playwright.sync_api")
expect = pw.expect


@pytest.fixture(scope="module")
def local_site(prepare_database):
    dist = Path(__file__).resolve().parents[3] / "frontend" / "dist"
    assert (dist / "index.html").is_file(), "Build the frontend as described in README.md"
    site = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    install_frontend(site, dist, api_prefix="/api")

    async def application(scope, receive, send):
        handler = app if scope["path"].startswith("/api/") else site
        await handler(scope, receive, send)

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        server = uvicorn.Server(uvicorn.Config(application, interface="asgi3", lifespan="off", log_level="warning"))
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            deadline = monotonic() + 10
            while not server.started and thread.is_alive() and monotonic() < deadline:
                sleep(0.02)
            assert server.started
            yield f"http://127.0.0.1:{listener.getsockname()[1]}"
        finally:
            server.should_exit = True
            thread.join(timeout=10)
            assert not thread.is_alive()


@pytest.fixture(scope="module")
def browser(local_site):
    with pw.sync_playwright() as playwright, playwright.chromium.launch() as instance:
        yield instance


def sign_in(browser, site, credentials):
    context = browser.new_context(base_url=site, locale="ru-RU")

    def local_only(route):
        if route.request.url.startswith(f"{site}/"):
            route.continue_()
        else:
            route.abort()

    context.route("**/*", local_only)
    page = context.new_page()
    page.goto("/auth")
    page.get_by_label("Email").fill(credentials["email"])
    page.get_by_label("Пароль", exact=True).fill(credentials["password"])
    page.get_by_role("button", name="Войти в аккаунт", exact=True).click()
    expect(page.get_by_role("button", name=re.compile(re.escape(credentials["email"])))).to_be_visible()
    return context, page


def test_bookmarks_history_and_interests_match_api_across_browser_contexts(client, account_factory, news_factory, entity_factory, browser, local_site):
    _, credentials, headers = account_factory()
    _, other, _ = account_factory()
    tag = entity_factory("tags")
    title = "QA68 cross-session article"
    news_id = news_factory(title=title)

    context, page = sign_in(browser, local_site, credentials)
    with context:
        page.goto(f"/news/{news_id}")
        page.get_by_role("button", name="Сохранить в закладки", exact=True).click()
        expect(page.get_by_role("button", name="В закладках", exact=True)).to_be_visible()
        page.goto("/profile")
        page.get_by_role("button", name=f"#{tag['name']}", exact=True).click()
        page.get_by_role("button", name="Сохранить настройки").click()
        expect(page.get_by_text("Настройки интересов сохранены", exact=False)).to_be_visible()

    assert [row["news_id"] for row in client.get("/api/bookmarks", headers=headers).json()] == [news_id]
    assert [row["id"] for row in client.get("/api/users/history", headers=headers).json()] == [news_id]
    assert client.get("/api/users/preferences", headers=headers).json()["favorite_tags"] == [tag["id"]]

    context, page = sign_in(browser, local_site, credentials)
    with context:
        for path in ("/bookmarks", "/history"):
            page.goto(path)
            expect(page.locator("article").filter(has_text=title)).to_have_count(1)
            page.reload()
            expect(page.locator("article").filter(has_text=title)).to_have_count(1)
        page.goto("/profile")
        expect(page.get_by_role("button", name=f"#{tag['name']}", exact=True)).to_have_class(re.compile(r"\bchip-active\b"))

    context, page = sign_in(browser, local_site, other)
    with context:
        for path, empty in [("/bookmarks", "Закладок пока нет"), ("/history", "История пуста")]:
            page.goto(path)
            expect(page.get_by_text(empty, exact=True)).to_be_visible()
        page.goto("/profile")
        expect(page.get_by_role("button", name=f"#{tag['name']}", exact=True)).to_have_class(re.compile(r"^\s*chip\s*$"))


def test_premium_status_matches_purchase_after_reload_and_new_login(client, account_factory, browser, local_site):
    _, credentials, headers = account_factory()
    context, page = sign_in(browser, local_site, credentials)
    with context:
        page.goto("/premium")
        page.get_by_role("button", name=re.compile("^Поддержать проект")).click()
        dialog = page.get_by_role("dialog", name="Оформление Premium")
        dialog.get_by_role("checkbox").check()
        dialog.locator("button[type=submit]").click()
        expect(page.get_by_role("heading", name="Оплата прошла успешно")).to_be_visible()
        page.reload()
        expect(page.get_by_role("heading", name="Ваша подписка активна")).to_be_visible()

    response = client.get("/api/subscriptions/me", headers=headers)
    assert response.status_code == 200
    subscription = response.json()
    assert subscription["status"] == "active"
    context, page = sign_in(browser, local_site, credentials)
    with context:
        page.goto("/premium")
        expect(page.get_by_role("heading", name="Ваша подписка активна")).to_be_visible()
        expect(page.get_by_text(subscription["plan"]["name"], exact=True).first).to_be_visible()
