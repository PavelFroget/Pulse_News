def test_regions_crud(client, admin_headers):
    payload = {"name": "Тестовый регион", "code": "test-region", "description": "Для автотеста"}
    created = client.post("/api/regions", json=payload, headers=admin_headers)
    assert created.status_code == 201, created.text
    region_id = created.json()["id"]

    assert any(item["id"] == region_id for item in client.get("/api/regions").json())

    updated = client.put(
        f"/api/regions/{region_id}",
        json={"description": "Обновлено"},
        headers=admin_headers,
    )
    assert updated.status_code == 200
    assert updated.json()["description"] == "Обновлено"

    assert client.delete(f"/api/regions/{region_id}", headers=admin_headers).status_code == 204
    assert client.get(f"/api/regions/{region_id}").status_code == 404


def test_regions_write_requires_admin(client, user_headers):
    response = client.post(
        "/api/regions",
        json={"name": "Запрещённый регион", "code": "forbidden-region"},
        headers=user_headers,
    )
    assert response.status_code == 403


def test_tags_crud(client, admin_headers):
    created = client.post(
        "/api/tags",
        json={"name": "Тестовый тег", "slug": "test-tag", "is_system": False},
        headers=admin_headers,
    )
    assert created.status_code == 201
    tag_id = created.json()["id"]

    duplicate = client.post(
        "/api/tags",
        json={"name": "Тестовый тег", "slug": "test-tag", "is_system": False},
        headers=admin_headers,
    )
    assert duplicate.status_code == 400

    updated = client.put(f"/api/tags/{tag_id}", json={"name": "Тестовый тег 2"}, headers=admin_headers)
    assert updated.status_code == 200
    assert updated.json()["name"] == "Тестовый тег 2"

    assert client.delete(f"/api/tags/{tag_id}", headers=admin_headers).status_code == 204


def test_languages_crud(client, admin_headers):
    created = client.post(
        "/api/languages",
        json={"name": "Немецкий", "code": "de"},
        headers=admin_headers,
    )
    assert created.status_code == 201
    language_id = created.json()["id"]
    assert client.delete(f"/api/languages/{language_id}", headers=admin_headers).status_code == 204


def test_categories_crud(client, admin_headers):
    created = client.post(
        "/api/categories",
        json={"name": "Тестовая категория", "slug": "test-category"},
        headers=admin_headers,
    )
    assert created.status_code == 201
    category_id = created.json()["id"]
    assert client.delete(f"/api/categories/{category_id}", headers=admin_headers).status_code == 204


def test_catalog_public_read(client):
    for path in ["/api/regions", "/api/languages", "/api/tags", "/api/categories", "/api/sources"]:
        response = client.get(path)
        assert response.status_code == 200, path
        assert isinstance(response.json(), list)