def test_bookmark_requires_auth(client):
    assert client.get("/api/bookmarks").status_code == 401
    assert client.post("/api/bookmarks", json={"news_id": 1}).status_code == 401


def test_bookmark_lifecycle(client, user_headers):
    news_id = 5
    created = client.post("/api/bookmarks", json={"news_id": news_id}, headers=user_headers)
    assert created.status_code == 201, created.text

    items = client.get("/api/bookmarks", headers=user_headers).json()
    assert any(item["news_id"] == news_id for item in items)

    duplicate = client.post("/api/bookmarks", json={"news_id": news_id}, headers=user_headers)
    assert duplicate.status_code == 201
    assert duplicate.json()["created"] is False

    removed = client.delete(f"/api/bookmarks/{news_id}", headers=user_headers)
    assert removed.status_code == 200
    items_after = client.get("/api/bookmarks", headers=user_headers).json()
    assert all(item["news_id"] != news_id for item in items_after)


def test_export_forbidden_for_user(client, user_headers):
    response = client.get("/api/bookmarks/export?format=csv", headers=user_headers)
    assert response.status_code == 403


def test_export_csv_for_premium(client, premium_headers):
    response = client.get("/api/bookmarks/export?format=csv", headers=premium_headers)
    assert response.status_code == 200
    assert "text/csv" in response.headers["content-type"]
    assert "attachment" in response.headers["content-disposition"]


def test_export_json_for_premium(client, premium_headers):
    response = client.get("/api/bookmarks/export?format=json", headers=premium_headers)
    assert response.status_code == 200
    assert isinstance(response.json(), list)
