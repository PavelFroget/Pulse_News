import pytest


@pytest.mark.parametrize("field,limit", [("favorite_tags", 50), ("muted_sources", 200)])
def test_preference_boundaries(client, user_headers, field, limit):
    url = "/api/users/preferences"
    before = client.get(url, headers=user_headers).json()
    values = list(range(1, limit + 1))
    try:
        saved = client.put(url, headers=user_headers, json={field: values})
        assert saved.status_code == 200, saved.text
        assert client.get(url, headers=user_headers).json()[field] == values
        rejected = client.put(url, headers=user_headers, json={field: values + [limit + 1]})
        assert rejected.status_code == 400, rejected.text
        assert client.get(url, headers=user_headers).json()[field] == values
    finally:
        assert client.put(url, headers=user_headers, json={field: before[field]}).status_code == 200
