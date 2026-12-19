from uuid import uuid4


def _register(client):
    credentials = {'email': f'qa66-{uuid4().hex}@example.test', 'password': 'DemoTravel24!'}
    response = client.post('/api/auth/register', json={**credentials, 'consent': True})
    assert response.status_code == 201
    return credentials, response.json()['user']['id']


def _login(client, credentials):
    response = client.post('/api/auth/login', json=credentials)
    assert response.status_code == 200
    return {'Authorization': 'Bearer ' + response.json()['access_token']}


def test_registration_to_profile(client):
    credentials, user_id = _register(client)
    client.cookies.clear()
    headers = _login(client, credentials)
    response = client.get('/api/auth/me', headers=headers)
    assert response.status_code == 200
    assert response.json()['id'] == user_id
    assert response.json()['email'] == credentials['email']
    assert response.json()['role']['name'] == 'user'


def test_filter_to_article(client):
    response = client.get('/api/news', params={'limit': 12})
    assert response.status_code == 200
    item = next(row for row in response.json()['items'] if row.get('category'))
    category_id = item['category']['id']
    filtered = client.get('/api/news', params={'category_id': category_id, 'limit': 12})
    assert filtered.status_code == 200
    items = filtered.json()['items']
    assert items and all(row['category']['id'] == category_id for row in items)
    selected = items[0]
    detail = client.get(f"/api/news/{selected['id']}")
    assert detail.status_code == 200
    assert detail.json()['title'] == selected['title']
    assert detail.json()['original_url'] == selected['original_url']


def test_bookmark_and_history_survive_new_login(client):
    credentials, _ = _register(client)
    headers = _login(client, credentials)
    feed = client.get('/api/news', params={'limit': 1})
    assert feed.status_code == 200
    news_id = feed.json()['items'][0]['id']
    assert client.get(f'/api/news/{news_id}', headers=headers).status_code == 200
    assert client.post('/api/bookmarks', json={'news_id': news_id}, headers=headers).status_code == 201
    client.cookies.clear()
    headers = _login(client, credentials)
    bookmarks = client.get('/api/bookmarks', headers=headers)
    history = client.get('/api/users/history', headers=headers)
    assert bookmarks.status_code == history.status_code == 200
    assert [row['news_id'] for row in bookmarks.json()] == [news_id]
    assert [row['id'] for row in history.json()] == [news_id]
    assert client.delete(f'/api/bookmarks/{news_id}', headers=headers).status_code == 200
    after = client.get('/api/bookmarks', headers=headers)
    assert after.status_code == 200 and after.json() == []


def test_checkout_unlocks_premium_export(client):
    credentials, _ = _register(client)
    headers = _login(client, credentials)
    assert client.get('/api/bookmarks/export?format=csv', headers=headers).status_code == 403
    plans = client.get('/api/subscriptions/plans')
    assert plans.status_code == 200 and any(row['id'] == 'monthly' for row in plans.json())
    checkout = client.post('/api/subscriptions', headers={**headers, 'Idempotency-Key': str(uuid4())},
                           json={'plan_id': 'monthly', 'payment_method_token': 'pm_demo'})
    assert checkout.status_code == 201
    active = client.get('/api/subscriptions/me', headers=headers)
    assert active.status_code == 200 and active.json()['status'] == 'active'
    export = client.get('/api/bookmarks/export?format=csv', headers=headers)
    assert export.status_code == 200 and 'text/csv' in export.headers['content-type']


def test_guest_reads_feed_but_cannot_open_private_sections(anon_client):
    assert anon_client.get('/api/news', params={'limit': 1}).status_code == 200
    for path in ('/api/bookmarks', '/api/users/history'):
        assert anon_client.get(path).status_code == 401
