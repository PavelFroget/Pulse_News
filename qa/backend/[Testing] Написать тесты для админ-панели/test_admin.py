from datetime import datetime

import pytest

from backend.db.database import SessionLocal
from backend.db.models import News, news_tags

CATALOGS = ["tags", "regions", "languages", "sources"]


@pytest.mark.parametrize("kind", CATALOGS)
def test_catalog_crud(admin_client, anon_client, entity_factory, kind):
    item = entity_factory(kind)
    path = f"/api/{kind}/{item['id']}"
    assert anon_client.get(path).json() == item
    listing = anon_client.get(f"/api/{kind}")
    assert listing.status_code == 200
    assert item in listing.json()
    updated_name = item["name"] + " edited"
    response = admin_client.put(path, json={"name": updated_name})
    assert response.status_code == 200
    assert response.json()["name"] == updated_name
    assert anon_client.get(path).json()["name"] == updated_name
    assert admin_client.delete(path).status_code == 204
    assert anon_client.get(path).status_code == 404
    assert all(row["id"] != item["id"] for row in anon_client.get(f"/api/{kind}").json())


@pytest.mark.parametrize("kind", CATALOGS)
@pytest.mark.parametrize("actor,status", [("user_client", 403), ("anon_client", 401)])
@pytest.mark.parametrize("method", ["post", "put", "delete"])
def test_catalog_write_access(request, entity_factory, kind, actor, status, method):
    item = entity_factory(kind)
    api_client = request.getfixturevalue(actor)
    path = f"/api/{kind}" if method == "post" else f"/api/{kind}/{item['id']}"
    kwargs = {} if method == "delete" else {"json": {k: v for k, v in item.items() if k != "id"}}
    assert getattr(api_client, method)(path, **kwargs).status_code == status
    assert api_client.get(f"/api/{kind}/{item['id']}").json() == item


@pytest.mark.parametrize("kind", CATALOGS)
@pytest.mark.parametrize("payload", [{}, {"name": 123}])
def test_catalog_create_validation(admin_client, kind, payload):
    assert admin_client.post(f"/api/{kind}", json=payload).status_code == 422


@pytest.mark.parametrize("kind", CATALOGS)
def test_catalog_update_validation(admin_client, entity_factory, kind):
    item = entity_factory(kind)
    path = f"/api/{kind}/{item['id']}"
    assert admin_client.put(path, json={"name": {"invalid": True}}).status_code == 422
    assert admin_client.get(path).json() == item


@pytest.mark.parametrize("kind,key", [("tags", "slug"), ("tags", "name"),
    ("regions", "code"), ("regions", "name"), ("languages", "code"),
    ("languages", "name"), ("sources", "url")])
def test_catalog_duplicate_create(admin_client, entity_factory, kind, key):
    from uuid import uuid4
    item = entity_factory(kind)
    payload = {k: v for k, v in item.items() if k != "id"}
    if key != "name":
        payload["name"] = uuid4().hex
    else:
        payload["slug" if kind == "tags" else "code"] = uuid4().hex[:8]
    before = admin_client.get(f"/api/{kind}").json()
    assert admin_client.post(f"/api/{kind}", json=payload).status_code == 400
    assert admin_client.get(f"/api/{kind}").json() == before


@pytest.mark.parametrize("kind", CATALOGS)
@pytest.mark.parametrize("method", ["get", "put", "delete"])
def test_catalog_missing_record(admin_client, kind, method):
    kwargs = {"json": {"name": "missing"}} if method == "put" else {}
    assert getattr(admin_client, method)(f"/api/{kind}/2147483647", **kwargs).status_code == 404


@pytest.mark.parametrize("actor,status", [("admin_client", 200), ("user_client", 403), ("anon_client", 401)])
@pytest.mark.parametrize("path", ["stats", "users", "sources/health"])
def test_admin_read_access(request, actor, status, path):
    assert request.getfixturevalue(actor).get(f"/api/admin/{path}").status_code == status


def test_delete_linked_tag_preserves_news(admin_client, entity_factory, news_factory):
    tag = entity_factory("tags")
    news_id = news_factory(tag_ids=[tag["id"]])
    assert admin_client.delete(f"/api/tags/{tag['id']}").status_code == 204
    detail = admin_client.get(f"/api/news/{news_id}")
    assert detail.status_code == 200
    assert tag["id"] not in [row["id"] for row in detail.json()["tags"]]
    with SessionLocal() as db:
        assert db.query(news_tags).filter(news_tags.c.tag_id == tag["id"]).count() == 0


@pytest.mark.parametrize("kind", ["regions", "languages"])
def test_delete_used_catalog_is_blocked(admin_client, entity_factory, news_factory, kind):
    item = entity_factory(kind)
    fields = {"region_id": item["id"]} if kind == "regions" else {"language_code": item["code"]}
    news_id = news_factory(**fields)
    assert admin_client.delete(f"/api/{kind}/{item['id']}").status_code == 409
    assert admin_client.get(f"/api/{kind}/{item['id']}").status_code == 200
    assert admin_client.get(f"/api/news/{news_id}").status_code == 200


def test_source_delete_block_then_cascade(admin_client, entity_factory, news_factory):
    source = entity_factory("sources")
    news_id = news_factory(source_id=source["id"])
    path = f"/api/sources/{source['id']}"
    assert admin_client.delete(path, params={"cascade": False}).status_code == 409
    assert admin_client.get(f"/api/news/{news_id}").status_code == 200
    assert admin_client.delete(path, params={"cascade": True}).status_code == 204
    assert admin_client.get(path).status_code == 404
    with SessionLocal() as db:
        assert db.get(News, news_id) is None


def test_source_requires_consent(admin_client):
    response = admin_client.post("/api/sources", json={"name": "QA consent", "url": "https://example.invalid/consent", "legal_consent_flag": False})
    assert response.status_code == 400


def test_admin_stats_forbidden_for_user(client, user_headers):
    response = client.get("/api/admin/stats", headers=user_headers)
    assert response.status_code == 403


def test_admin_stats(client, admin_headers):
    response = client.get("/api/admin/stats", headers=admin_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["news_total"] >= 100
    assert data["sources_total"] >= 8
    assert data["users_total"] >= 3
    assert data["categories_total"] >= 7


def test_admin_users_list(client, admin_headers):
    response = client.get("/api/admin/users", headers=admin_headers)
    assert response.status_code == 200
    emails = [user["email"] for user in response.json()]
    assert "admin@pulsenews.local" in emails


def test_admin_update_user_role_and_status(client, admin_headers):
    email = f"managed_{datetime.utcnow().timestamp():.0f}@test.local"
    created = client.post(
        "/api/auth/register",
        json={"email": email, "password": "Managed123!", "consent": True},
    )
    user_id = created.json()["user"]["id"]

    updated = client.put(
        f"/api/admin/users/{user_id}",
        json={"role": "premium", "status": "inactive"},
        headers=admin_headers,
    )
    assert updated.status_code == 200
    assert updated.json()["role"]["name"] == "premium"
    assert updated.json()["status"] == "inactive"


def test_sources_health(client, admin_headers):
    response = client.get("/api/admin/sources/health", headers=admin_headers)
    assert response.status_code == 200
    assert len(response.json()) >= 8
