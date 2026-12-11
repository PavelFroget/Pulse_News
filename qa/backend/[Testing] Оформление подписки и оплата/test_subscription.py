"""Role-based Premium access. No checkout/payment implementation exists."""
import csv
import io
from datetime import date, timedelta

import pytest
from backend.db.database import SessionLocal
from backend.db.models import UserPreference


@pytest.mark.parametrize('role', ['premium', 'admin'])
@pytest.mark.parametrize('fmt', ['json', 'csv'])
def test_export_allowed(client, account_factory, news_id, role, fmt):
    account = account_factory(role)
    assert client.post('/api/bookmarks', headers=account['headers'], json={'news_id': news_id}).status_code == 201
    response = client.get('/api/bookmarks/export', headers=account['headers'], params={'format': fmt})
    assert response.status_code == 200
    assert f'bookmarks.{fmt}' in response.headers['content-disposition']
    rows = response.json() if fmt == 'json' else list(csv.DictReader(io.StringIO(response.text.lstrip('\ufeff'))))
    assert len(rows) == 1
    assert int(rows[0]['id']) == news_id


@pytest.mark.parametrize('fmt', ['json', 'csv'])
def test_user_export_forbidden(client, account_factory, fmt):
    account = account_factory()
    response = client.get('/api/bookmarks/export', headers=account['headers'], params={'format': fmt})
    assert response.status_code == 403
    assert 'Premium' in response.json()['detail']


@pytest.mark.parametrize('endpoint', ['/api/bookmarks/export', '/api/news/1/summary'])
def test_guest_denied(client, endpoint):
    response = client.post(endpoint) if endpoint.endswith('summary') else client.get(endpoint)
    assert response.status_code == 401


@pytest.mark.parametrize('role', ['premium', 'admin'])
def test_empty_export(client, account_factory, role):
    assert client.get('/api/bookmarks/export', headers=account_factory(role)['headers']).json() == []


@pytest.mark.parametrize('role,limit', [('user', 5), ('premium', 50), ('admin', 50)])
def test_summary_quota_boundary(client, account_factory, news_id, mock_summary, role, limit):
    account = account_factory(role)
    with SessionLocal() as db:
        pref = db.get(UserPreference, account['id'])
        pref.ai_usage_date, pref.ai_usage_count = date.today().isoformat(), limit - 1
        db.commit()
    path = f'/api/news/{news_id}/summary'
    allowed = client.post(path, headers=account['headers'])
    assert allowed.status_code == 200
    assert allowed.json()['quota_left'] == 0
    denied = client.post(path, headers=account['headers'])
    assert denied.status_code == 429
    assert str(limit) in denied.json()['detail']
    mock_summary.assert_called_once()
    with SessionLocal() as db:
        assert db.get(UserPreference, account['id']).ai_usage_count == limit


@pytest.mark.parametrize('role,limit', [('user', 5), ('premium', 50), ('admin', 50)])
def test_summary_daily_reset(client, account_factory, news_id, mock_summary, role, limit):
    account = account_factory(role)
    with SessionLocal() as db:
        pref = db.get(UserPreference, account['id'])
        pref.ai_usage_date = (date.today() - timedelta(days=1)).isoformat()
        pref.ai_usage_count = limit
        db.commit()
    response = client.post(f'/api/news/{news_id}/summary', headers=account['headers'])
    assert response.status_code == 200
    assert response.json()['quota_left'] == limit - 1
    with SessionLocal() as db:
        pref = db.get(UserPreference, account['id'])
        assert pref.ai_usage_date == date.today().isoformat()
        assert pref.ai_usage_count == 1


def test_role_change_alone_does_not_create_subscription(client, account_factory):
    admin, account = account_factory('admin'), account_factory()
    path = f"/api/admin/users/{account['id']}"
    for role, status in [('premium', 403), ('user', 403), ('admin', 200)]:
        changed = client.put(path, headers=admin['headers'], json={'role': role})
        assert changed.status_code == 200
        assert client.get('/api/auth/me', headers=account['headers']).json()['role']['name'] == role
        assert client.get('/api/bookmarks/export', headers=account['headers']).status_code == status


def test_user_cannot_self_promote(client, account_factory):
    account = account_factory()
    response = client.put(f"/api/admin/users/{account['id']}", headers=account['headers'], json={'role': 'premium'})
    assert response.status_code == 403
    assert client.get('/api/auth/me', headers=account['headers']).json()['role']['name'] == 'user'
    assert client.get('/api/bookmarks/export', headers=account['headers']).status_code == 403


def test_export_is_private(client, account_factory, news_id):
    owner, other = account_factory('premium'), account_factory('premium')
    assert client.post('/api/bookmarks', headers=owner['headers'], json={'news_id': news_id}).status_code == 201
    assert len(client.get('/api/bookmarks/export', headers=owner['headers']).json()) == 1
    assert client.get('/api/bookmarks/export', headers=other['headers']).json() == []
