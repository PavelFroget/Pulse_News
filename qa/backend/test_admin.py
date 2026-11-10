from datetime import datetime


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