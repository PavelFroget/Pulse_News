import re
import socket
from pathlib import Path
from threading import Thread
from time import monotonic, sleep
from uuid import uuid4

import pytest
import uvicorn
from fastapi import FastAPI
from playwright.sync_api import expect, sync_playwright

from backend.app.frontend import install_frontend
from backend.db import database
from backend.db.models import User, UserSession
from backend.db.session import DatabaseUnavailable
from backend.main import app
from backend.parsers import runner


@pytest.fixture(scope='module')
def site(prepare_database):
    frontend = FastAPI()
    dist = Path(__file__).resolve().parents[3] / 'frontend' / 'dist'
    assert (dist / 'index.html').is_file(), 'Run npm --prefix frontend run build'
    install_frontend(frontend, dist, api_prefix='/api')

    async def application(scope, receive, send):
        handler = app if scope['path'].startswith('/api/') else frontend
        await handler(scope, receive, send)

    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        listener.listen()
        port = listener.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(application, lifespan='off', log_level='warning'))
        thread = Thread(target=server.run, kwargs={'sockets': [listener]}, daemon=True)
        thread.start()
        try:
            deadline = monotonic() + 10
            while not server.started and thread.is_alive() and monotonic() < deadline:
                sleep(.02)
            assert server.started
            yield f'http://127.0.0.1:{port}'
        finally:
            server.should_exit = True
            thread.join(10)
            assert not thread.is_alive()


@pytest.fixture(scope='module')
def chromium(site):
    with sync_playwright() as pw, pw.chromium.launch() as browser:
        yield browser


@pytest.fixture
def page(chromium, site):
    context = chromium.new_context(base_url=site)
    try:
        yield context.new_page()
    finally:
        context.close()


def login(page, role='admin'):
    from os import environ

    password = environ[f'QA_ADMIN_WIKI_{role.upper()}_PASSWORD']
    page.goto('/auth')
    page.locator('input[type=email]').fill(f'{role}@pulsenews.local')
    page.locator('#auth-password').fill(password)
    page.get_by_role('button', name='Войти в аккаунт', exact=True).click()
    page.wait_for_url('**/')


def open_admin(page):
    login(page)
    page.goto('/admin')
    expect(page.get_by_role('heading', name='Панель управления')).to_be_visible()


def test_admin_01_guest_redirect(page):
    page.goto('/admin')
    expect(page).to_have_url(re.compile(r'/auth\?next=%2Fadmin$'))


@pytest.mark.parametrize('role', ['user', 'premium'])
def test_admin_02_non_admin_redirect(page, role):
    login(page, role)
    page.goto('/admin')
    expect(page).to_have_url(re.compile(r'/403$'))


def test_admin_03_unknown_route(page):
    login(page)
    page.goto('/admin/qa-no-such-page')
    expect(page.get_by_role('heading', name='Страница не найдена')).to_be_visible()


def test_admin_04_expired_session(page):
    from datetime import datetime, timedelta, timezone

    open_admin(page)
    with database.SessionLocal.begin() as db:
        admin_id = db.query(User.id).filter_by(email='admin@pulsenews.local').scalar()
        assert db.query(UserSession).filter_by(user_id=admin_id, is_active=True).update(
            {'expires_at': datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=1)}
        ) > 0
    with page.expect_response(lambda r: '/api/auth/refresh' in r.url) as refresh:
        page.reload()
    assert refresh.value.status == 401
    expect(page).to_have_url(re.compile(r'/auth\?next=%2Fadmin$'))


@pytest.mark.parametrize('path', ['admin/stats', 'sources', 'admin/users', 'admin/sources/health'])
def test_admin_05_load_failure(page, path):
    login(page)
    page.route(re.compile(rf'/api/{path}(?:\?.*)?$'), lambda route: route.fulfill(
        status=503, json={'detail': 'QA: ошибка загрузки'}))
    page.goto('/admin')
    expect(page.get_by_text(re.compile(r'ERR://.*QA: ошибка загрузки'))).to_be_visible()
    expect(page.get_by_role('button', name='Запустить парсинг', exact=True)).to_be_enabled()


def test_admin_06_duplicate_source(page, entity_factory):
    source = entity_factory('sources')
    open_admin(page)
    page.get_by_role('button', name='ИСТОЧНИКИ', exact=True).click()
    page.get_by_placeholder('Например, Lenta.ru').fill('QA duplicate source')
    page.get_by_placeholder('https://example.com/rss').fill(source['url'])
    form = page.locator('form').filter(has=page.get_by_role('button', name='Добавить источник'))
    form.get_by_role('checkbox').check()
    with page.expect_response(lambda r: r.url.endswith('/api/sources') and r.request.method == 'POST') as response:
        form.get_by_role('button', name='Добавить источник').click()
    assert response.value.status == 400
    expect(page.get_by_text(re.compile(r'ERR://.*Источник с таким URL уже зарегистрирован'))).to_be_visible()


@pytest.mark.parametrize('key', ['name', 'slug'])
def test_admin_07_duplicate_tag(admin_client, entity_factory, key):
    existing = entity_factory('tags')
    data = {'name': f'QA {uuid4().hex}', 'slug': uuid4().hex, key: existing[key]}
    response = admin_client.post('/api/tags', json=data)
    assert response.status_code == 400
    assert response.json()['detail'] == 'Тег с таким названием или slug уже существует'


def test_admin_08_source_cascade(admin_client, entity_factory, news_factory):
    source = entity_factory('sources')
    news_id = news_factory(source_id=source['id'])
    path = f"/api/sources/{source['id']}"
    article = f'/api/news/{news_id}'
    assert admin_client.delete(path, params={'cascade': 'false'}).status_code == 409
    assert admin_client.get(path).status_code == admin_client.get(article).status_code == 200
    assert admin_client.delete(path, params={'cascade': 'true'}).status_code == 204
    assert admin_client.get(path).status_code == admin_client.get(article).status_code == 404


def test_admin_09_unknown_role(admin_client, user_headers, client):
    user = client.get('/api/auth/me', headers=user_headers).json()
    response = admin_client.put(f"/api/admin/users/{user['id']}", json={'role': 'qa-no-such-role'})
    assert response.status_code == 400
    assert response.json()['detail'] == 'Неизвестная роль'
    assert client.get('/api/auth/me', headers=user_headers).json()['role']['name'] == 'user'


def test_admin_10_last_admin(admin_client):
    admin = admin_client.get('/api/auth/me').json()
    response = admin_client.put(f"/api/admin/users/{admin['id']}", json={'role': 'user'})
    assert response.status_code == 400
    assert response.json()['detail'] in {
        'Нельзя понизить последнего администратора',
        'Нельзя понизить или заблокировать последнего активного администратора',
    }
    assert admin_client.get('/api/auth/me').json()['role']['name'] == 'admin'


@pytest.fixture
def unavailable_parser(monkeypatch):
    def fail(_db):
        raise DatabaseUnavailable()

    monkeypatch.setattr(runner, 'parse_all_active', fail)


def test_admin_11_parse_failure_visible(page, unavailable_parser):
    open_admin(page)
    with page.expect_response(lambda r: r.url.endswith('/api/admin/parse')) as response:
        page.get_by_role('button', name='Запустить парсинг', exact=True).click()
    assert response.value.status == 503
    expect(page.get_by_text(re.compile(r'ERR://.*База данных временно недоступна'))).to_be_visible()


def test_admin_12_database_error(admin_client, unavailable_parser):
    response = admin_client.post('/api/admin/parse')
    assert response.status_code == 503
    assert response.json()['detail'] == 'База данных временно недоступна'


@pytest.mark.parametrize('path', ['/api/admin/parse', '/api/parser/run-web'])
def test_admin_13_parse_requires_admin(anon_client, client, user_headers, premium_headers, path):
    assert anon_client.post(path).status_code == 401
    for headers in (user_headers, premium_headers):
        assert client.post(path, headers=headers).status_code == 403


def test_admin_14_parser_rejects_loopback(admin_client):
    response = admin_client.post('/api/parser/test', json={
        'url': 'http://localhost/', 'source_type': 'web', 'save_to_db': False,
    })
    assert response.status_code == 200
    result = response.json()
    assert result['success'] is False
    assert result['error']
    assert result['items'] == []
