from uuid import uuid4

import pytest


@pytest.fixture
def account_factory(client):
    def create():
        payload = {"email": f"qa68-{uuid4().hex}@example.test", "password": "QA68-Temporary123!"}
        response = client.post("/api/auth/register", json={**payload, "consent": True})
        assert response.status_code == 201
        data = response.json()
        return data["user"]["id"], payload, {"Authorization": f"Bearer {data['access_token']}"}

    return create
