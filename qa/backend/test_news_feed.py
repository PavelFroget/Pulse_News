def test_feed_first_page(client):
    response = client.get("/api/news?page=1&limit=10")
    assert response.status_code == 200
    data = response.json()
    assert len(data["items"]) == 10
    assert data["total"] >= 100
    assert data["page"] == 1
    assert data["total_pages"] >= 10
    item = data["items"][0]
    assert item["title"] and item["snippet"] and item["source"] and item["category"]


def test_feed_limit_is_capped(client):
    assert client.get("/api/news?limit=51").status_code == 422


def test_feed_filter_by_category(client):
    category = client.get("/api/categories").json()[0]
    response = client.get(f"/api/news?category_id={category['id']}&limit=50")
    assert response.status_code == 200
    items = response.json()["items"]
    assert items
    assert all(item["category"]["id"] == category["id"] for item in items)


def test_feed_search(client):
    response = client.get("/api/news?query=нейросет&limit=50")
    assert response.status_code == 200
    for item in response.json()["items"]:
        haystack = f"{item['title']} {item['snippet']}".lower()
        assert "нейросет" in haystack


def test_feed_sort_popular(client):
    items = client.get("/api/news?sort_by=popular&limit=5").json()["items"]
    views = [item["views_count"] for item in items]
    assert views == sorted(views, reverse=True)


def test_news_detail_increments_views(client):
    before = client.get("/api/news/1").json()["views_count"]
    after = client.get("/api/news/1").json()["views_count"]
    assert after == before + 1


def test_news_detail_404(client):
    assert client.get("/api/news/999999").status_code == 404


def test_similar_news(client):
    response = client.get("/api/news/1/similar")
    assert response.status_code == 200
    assert isinstance(response.json(), list)


def test_share_links(client):
    response = client.get("/api/news/1/share")
    assert response.status_code == 200
    data = response.json()
    assert data["url"].endswith("/news/1")
    assert "t.me/share" in data["telegram_url"]
    assert "vk.com/share" in data["vk_url"]


def test_ai_summary_requires_auth(client):
    assert client.post("/api/news/1/summary").status_code == 401


def test_ai_summary_for_user(client, user_headers):
    response = client.post("/api/news/1/summary", headers=user_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["summary"]
    assert len(data["key_points"]) >= 1
    assert data["quota_left"] is not None


def test_ml_analyze(client, user_headers):
    response = client.post(
        "/api/ml/analyze",
        json={"title": "Нейросеть установила рекорд в обработке данных", "content": "Искусственный интеллект ..."},
        headers=user_headers,
    )
    assert response.status_code == 200
    data = response.json()
    assert data["language"] == "ru"
    assert data["category"] in {"Технологии", "Наука", "Общество"}
    assert isinstance(data["tags"], list)


def test_news_cannot_be_created_manually(client, admin_headers):
    from backend.main import app

    schema = app.openapi()
    assert "post" not in schema["paths"]["/api/news"]
    assert "NewsCreate" not in schema["components"]["schemas"]
    assert client.post("/api/news", headers=admin_headers, json={}).status_code == 405
    assert client.post("/api/news", json={}).status_code == 405
    assert client.get("/api/news").status_code == 200
