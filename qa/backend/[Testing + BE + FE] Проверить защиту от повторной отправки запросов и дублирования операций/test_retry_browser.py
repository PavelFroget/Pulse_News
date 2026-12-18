import re
import socket
from pathlib import Path
from threading import Thread
from time import monotonic, sleep
from uuid import uuid4

import pytest
import uvicorn
from fastapi import FastAPI

from backend.app.frontend import install_frontend
from backend.db.database import SessionLocal
from backend.db.models import Bookmark, Payment, Subscription, Tag, User, UserSession
from backend.main import app

pw = pytest.importorskip("playwright.sync_api")
expect = pw.expect


class RegistrationRetryRejected(AssertionError):
    """The UI repeats registration without a key after losing the first response."""


class PasswordSubmitNotLocked(AssertionError):
    """A second click submits another password change before the first response."""


class ProfileEmailNotSaved(AssertionError):
    """The profile claims success without saving the email on the server."""


class BookmarkSubmitNotLocked(AssertionError):
    """The article sends a second request to add the same bookmark."""


@pytest.fixture(scope="module")
def local_site(prepare_database):
    dist = Path(__file__).resolve().parents[3] / "frontend" / "dist"
    assert (dist / "index.html").is_file(), "Build the frontend as described in README.md"
    site = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    install_frontend(site, dist, api_prefix="/api")

    async def application(scope, receive, send):
        # Serve the built SPA and the real API from the same origin. The shared
        # pytest fixture has already created and populated the temporary DB.
        handler = app if scope["path"].startswith("/api/") else site
        await handler(scope, receive, send)

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        port = listener.getsockname()[1]
        config = uvicorn.Config(application, interface="asgi3", lifespan="off", log_level="warning")
        server = uvicorn.Server(config)
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            deadline = monotonic() + 10
            while not server.started and thread.is_alive() and monotonic() < deadline:
                sleep(0.02)
            assert server.started, "The local QA server did not start"
            yield f"http://127.0.0.1:{port}"
        finally:
            server.should_exit = True
            thread.join(timeout=10)
            assert not thread.is_alive(), "The local QA server did not stop"


@pytest.fixture(scope="module")
def browser():
    with pw.sync_playwright() as playwright:
        instance = playwright.chromium.launch()
        try:
            yield instance
        finally:
            instance.close()


@pytest.fixture
def page(browser, local_site):
    with browser.new_context(base_url=local_site, locale="ru-RU") as context:
        def local_requests_only(route):
            if route.request.url.startswith(f"{local_site}/"):
                route.fallback()
            else:
                route.abort()

        context.route("**/*", local_requests_only)
        yield context.new_page()


def registration_form(page):
    email = f"qa27-ui-{uuid4().hex}@example.test"
    page.goto("/auth")
    page.get_by_role("button", name="Регистрация", exact=True).click()
    page.get_by_label("Email").fill(email)
    password = page.get_by_label("Пароль", exact=True)
    password.fill("QA27-Browser123!")
    return email, page.locator("form").filter(has=password).locator("button[type=submit]")


def login(page, account):
    page.goto("/auth")
    page.get_by_label("Email").fill(account["email"])
    page.get_by_label("Пароль", exact=True).fill(account["password"])
    page.get_by_role("button", name="Войти в аккаунт", exact=True).click()
    expect(page.get_by_role("button", name=re.compile(re.escape(account["email"])))).to_be_visible()


def account_sessions(email):
    with SessionLocal() as db:
        users = db.query(User).filter_by(email=email).all()
        assert len(users) == 1, f"Expected one account, got {len(users)}"
        return db.query(UserSession).filter_by(user_id=users[0].id).count()


def hold_requests(page, pattern, method=None):
    held = []

    def hold(route):
        if method and route.request.method != method:
            route.continue_()
            return
        held.append(route)

    page.route(pattern, hold)
    return held


def test_registration_double_click_sends_one_request(page):
    email, submit = registration_form(page)
    pattern = "**/api/auth/register"
    held = hold_requests(page, pattern)
    with page.expect_request(pattern):
        submit.dblclick()
    expect(submit).to_be_disabled()
    assert len(held) == 1
    held[0].continue_()
    expect(page.get_by_role("button", name=re.compile(re.escape(email)))).to_be_visible()
    assert len(held) == account_sessions(email) == 1


def test_registration_repeated_enter_sends_one_request(page):
    email, submit = registration_form(page)
    password = page.get_by_label("Пароль", exact=True)
    pattern = "**/api/auth/register"
    held = hold_requests(page, pattern)
    with page.expect_request(pattern):
        password.press("Enter")
    password.press("Enter")
    page.wait_for_timeout(300)
    expect(submit).to_be_disabled()
    assert len(held) == 1
    held[0].continue_()
    expect(page.get_by_role("button", name=re.compile(re.escape(email)))).to_be_visible()
    assert len(held) == account_sessions(email) == 1


def test_registration_retry_after_response_loss_recovers_the_account(page):
    email, submit = registration_form(page)
    pattern = "**/api/auth/register"
    held = hold_requests(page, pattern)
    with page.expect_request(pattern):
        submit.click()
    first = held[0].fetch()
    assert first.status == 201
    held[0].abort("timedout")
    expect(submit).to_be_enabled()

    with page.expect_request(pattern):
        submit.click()
    assert len(held) == 2
    second = held[1].fetch()
    held[1].fulfill(response=second)
    keys = [route.request.headers.get("idempotency-key") for route in held]
    assert account_sessions(email) == 1
    if keys == [None, None] and second.status == 400 and "уже зарегистрирован" in second.text():
        raise RegistrationRetryRejected("The first POST committed (201); the same UI submission returned 400")
    assert keys[0] and keys[0] == keys[1]
    assert second.status == 201 and first.json() == second.json()
    expect(page.get_by_role("button", name=re.compile(re.escape(email)))).to_be_visible()


def test_tag_double_click_then_retry_after_response_loss(page):
    login(page, {"email": "admin@pulsenews.local", "password": "PnAdmin!6Hs2yL9c"})
    page.goto("/admin")
    page.get_by_role("button", name="ТЕГИ", exact=True).click()
    unique = f"qa27-tag-{uuid4().hex}"
    name_input = page.get_by_label("Название тега")
    slug_input = page.get_by_label("Slug", exact=True)
    expect(name_input).to_be_visible()
    name_input.fill(unique)
    slug_input.fill(unique)
    submit = page.locator("form").filter(has_text="add://tag").locator("button[type=submit]")

    pattern = "**/api/tags"
    held = hold_requests(page, pattern, method="POST")
    try:
        with page.expect_request(lambda request: request.method == "POST" and request.url.endswith("/api/tags")):
            submit.dblclick()
        expect(submit).to_be_disabled()
        assert len(held) == 1

        first = held[0].fetch()
        assert first.status == 201
        held[0].abort("timedout")
        expect(submit).to_be_enabled()

        with page.expect_request(lambda request: request.method == "POST" and request.url.endswith("/api/tags")):
            submit.click()
        assert len(held) == 2
        keys = [route.request.headers.get("idempotency-key") for route in held]
        assert keys[0] and keys[0] == keys[1]
        assert held[0].request.post_data == held[1].request.post_data
        second = held[1].fetch()
        assert second.status == 201 and second.json() == first.json()
        held[1].fulfill(response=second)
        expect(page.get_by_text("Тег успешно создан")).to_be_visible()
        with SessionLocal() as db:
            assert db.query(Tag).filter_by(slug=unique.lower()).count() == 1
    finally:
        page.unroute(pattern)
        with SessionLocal() as db:
            db.query(Tag).filter_by(slug=unique.lower()).delete()
            db.commit()


def test_tag_changed_form_data_gets_new_idempotency_key(page):
    login(page, {"email": "admin@pulsenews.local", "password": "PnAdmin!6Hs2yL9c"})
    page.goto("/admin")
    page.get_by_role("button", name="ТЕГИ", exact=True).click()
    first_unique = f"qa27-tag-{uuid4().hex}"
    second_unique = f"qa27-tag-{uuid4().hex}"
    name_input = page.get_by_label("Название тега")
    slug_input = page.get_by_label("Slug", exact=True)
    expect(name_input).to_be_visible()
    name_input.fill(first_unique)
    slug_input.fill(first_unique)
    submit = page.locator("form").filter(has_text="add://tag").locator("button[type=submit]")

    pattern = "**/api/tags"
    held = hold_requests(page, pattern, method="POST")
    try:
        with page.expect_request(lambda request: request.method == "POST" and request.url.endswith("/api/tags")):
            submit.click()
        assert len(held) == 1
        first = held[0].fetch()
        assert first.status == 201
        held[0].abort("timedout")
        expect(submit).to_be_enabled()

        name_input.fill(second_unique)
        slug_input.fill(second_unique)
        with page.expect_request(lambda request: request.method == "POST" and request.url.endswith("/api/tags")):
            submit.click()
        assert len(held) == 2
        first_key = held[0].request.headers.get("idempotency-key")
        second_key = held[1].request.headers.get("idempotency-key")
        assert first_key and second_key and first_key != second_key
        assert held[0].request.post_data != held[1].request.post_data
        second = held[1].fetch()
        assert second.status == 201
        held[1].fulfill(response=second)
        expect(page.get_by_text("Тег успешно создан")).to_be_visible()
        with SessionLocal() as db:
            assert db.query(Tag).filter_by(slug=first_unique.lower()).count() == 1
            assert db.query(Tag).filter_by(slug=second_unique.lower()).count() == 1
    finally:
        page.unroute(pattern)
        with SessionLocal() as db:
            for slug in (first_unique.lower(), second_unique.lower()):
                db.query(Tag).filter_by(slug=slug).delete()
            db.commit()


def test_tag_repeated_enter_sends_one_request(page):
    login(page, {"email": "admin@pulsenews.local", "password": "PnAdmin!6Hs2yL9c"})
    page.goto("/admin")
    page.get_by_role("button", name="ТЕГИ", exact=True).click()
    unique = f"qa27-tag-{uuid4().hex}"
    name_input = page.get_by_label("Название тега")
    slug_input = page.get_by_label("Slug", exact=True)
    expect(name_input).to_be_visible()
    name_input.fill(unique)
    slug_input.fill(unique)

    pattern = "**/api/tags"
    held = hold_requests(page, pattern, method="POST")
    try:
        with page.expect_request(lambda request: request.method == "POST" and request.url.endswith("/api/tags")):
            name_input.press("Enter")
        name_input.press("Enter")
        page.wait_for_timeout(300)
        submit = page.locator("form").filter(has_text="add://tag").locator("button[type=submit]")
        expect(submit).to_be_disabled()
        assert len(held) == 1
        result = held[0].fetch()
        assert result.status == 201
        held[0].fulfill(response=result)
        expect(page.get_by_text("Тег успешно создан")).to_be_visible()
        with SessionLocal() as db:
            assert db.query(Tag).filter_by(slug=unique.lower()).count() == 1
    finally:
        page.unroute(pattern)
        with SessionLocal() as db:
            db.query(Tag).filter_by(slug=unique.lower()).delete()
            db.commit()


def test_premium_double_click_then_retry_after_response_loss(page, retry_account):
    login(page, retry_account)
    page.goto("/premium")
    page.get_by_role("button", name=re.compile("^Поддержать проект")).click()
    dialog = page.get_by_role("dialog", name="Оформление Premium")
    dialog.get_by_role("checkbox").check()
    submit = dialog.locator("button[type=submit]")

    pattern = "**/api/subscriptions"
    held = hold_requests(page, pattern)
    with page.expect_request(pattern):
        submit.dblclick()
    expect(submit).to_be_disabled()
    assert len(held) == 1
    paid = held[0].fetch()
    assert paid.status == 201
    held[0].abort("timedout")
    expect(dialog.get_by_role("alert")).to_contain_text("Подтверждение не получено")

    with page.expect_request(pattern):
        submit.click()
    assert len(held) == 2
    first_key, second_key = [route.request.headers.get("idempotency-key") for route in held]
    assert first_key and second_key == first_key
    repeated = held[1].fetch()
    assert repeated.status == 201 and repeated.json() == paid.json()
    held[1].fulfill(response=repeated)
    expect(page.get_by_role("heading", name="Оплата прошла успешно")).to_be_visible()
    page.reload()
    expect(page.get_by_role("heading", name="Ваша подписка активна")).to_be_visible()
    assert len(held) == 2
    with SessionLocal() as db:
        assert db.query(Subscription).filter_by(user_id=retry_account["id"]).count() == 1
        assert db.query(Payment).filter_by(user_id=retry_account["id"]).count() == 1


@pytest.mark.xfail(strict=True, raises=PasswordSubmitNotLocked, reason="QA27-FE-02: form accepts a second click")
def test_password_form_blocks_a_second_submission(page, retry_account):
    login(page, retry_account)
    page.goto("/profile")
    page.get_by_placeholder("Введите старый пароль").fill(retry_account["password"])
    page.get_by_placeholder("Введите новый пароль").fill("QA27-BrowserNew456!")
    submit = page.get_by_role("button", name="Сохранить новый пароль")
    pattern = "**/api/auth/change-password"
    held = hold_requests(page, pattern)
    with page.expect_request(pattern):
        submit.click()
    if submit.is_enabled():
        with page.expect_request(pattern):
            submit.click()
        assert len(held) == 2
        raise PasswordSubmitNotLocked("Two POSTs were issued before any response")
    expect(submit).to_be_disabled()
    assert len(held) == 1
    held[0].continue_()
    expect(page.get_by_text(re.compile("Пароль изменён"))).to_be_visible()


@pytest.mark.xfail(strict=True, raises=ProfileEmailNotSaved, reason="QA27-FE-03: profile change stays in localStorage")
def test_profile_email_change_survives_reload(page, retry_account):
    login(page, retry_account)
    page.goto("/profile")
    new_email = f"qa27-ui-changed-{uuid4().hex}@example.test"
    form = page.locator("form").filter(has=page.get_by_role("button", name="Сохранить новую почту"))
    form.get_by_placeholder("new@example.com").fill(new_email)
    form.locator("input[type=password]").fill(retry_account["password"])
    sent = []

    def observe_change(route):
        sent.append(route.request.method)
        route.continue_()

    page.route("**/api/auth/change-email", observe_change)
    form.get_by_role("button", name="Сохранить новую почту").click()
    expect(form.get_by_text(new_email, exact=False)).to_be_visible()
    page.reload()
    email_input = form.locator("input[type=email]").first
    expect(email_input).to_be_visible()
    if not sent and email_input.input_value() == retry_account["email"]:
        raise ProfileEmailNotSaved("No change-email request; the old address remains after reload")
    assert sent == ["POST"]
    expect(email_input).to_have_value(new_email)


@pytest.mark.xfail(strict=True, raises=BookmarkSubmitNotLocked, reason="QA27-FE-04: bookmark button accepts a second click")
def test_story_bookmark_is_locked_until_response_and_survives_reload(page, retry_account, news_factory):
    news_id = news_factory()
    login(page, retry_account)
    page.goto(f"/news/{news_id}")
    submit = page.get_by_role("button", name="Сохранить в закладки", exact=True)
    pattern = "**/api/bookmarks"
    held = hold_requests(page, pattern)
    with page.expect_request(pattern):
        submit.click()
    if submit.is_enabled():
        with page.expect_request(pattern):
            submit.click()
        assert len(held) == 2
    else:
        expect(submit).to_be_disabled()
        assert len(held) == 1

    # Release the pending submissions in order so the browser check is not a DB race test.
    for route in held:
        assert route.request.method == "POST"
        result = route.fetch()
        assert result.status == 201
        route.fulfill(response=result)

    bookmarked = page.get_by_role("button", name="В закладках", exact=True)
    expect(bookmarked).to_be_visible()
    page.reload()
    expect(bookmarked).to_be_visible()
    with SessionLocal() as db:
        assert db.query(Bookmark).filter_by(user_id=retry_account["id"], news_id=news_id).count() == 1
    if len(held) == 2:
        raise BookmarkSubmitNotLocked("The browser sent two POSTs; the API still saved only one bookmark")
    assert len(held) == 1
