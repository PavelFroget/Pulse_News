from uuid import uuid4

import pytest


@pytest.fixture
def retry_account(client):
    email = f"qa27-{uuid4().hex}@example.test"
    password = "QA27-Initial123!"
    response = client.post("/api/auth/register", json={"email": email, "password": password, "consent": True})
    assert response.status_code == 201
    account = response.json()
    return {
        "id": account["user"]["id"],
        "email": email,
        "password": password,
        "headers": {"Authorization": f"Bearer {account['access_token']}"},
    }
