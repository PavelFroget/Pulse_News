import hmac
import json
from uuid import uuid4

import pytest

from backend.app.config import settings
from backend.db.database import SessionLocal
from backend.db.models import Bookmark, News, Payment, PaymentEvent, SavedFilter, Subscription, User
from backend.parsers import runner


class DuplicateSavedFilter(AssertionError):
    """The repeated request inserts a second saved filter (QA27-BE-01)."""


def test_bookmark_retries_leave_one_row_then_none(client, retry_account, news_factory):
    news_id = news_factory()
    headers = retry_account["headers"]
    first = client.post("/api/bookmarks", json={"news_id": news_id}, headers=headers)
    repeat = client.post("/api/bookmarks", json={"news_id": news_id}, headers=headers)
    assert first.status_code == repeat.status_code == 201
    assert first.json()["created"] is True
    assert repeat.json()["created"] is False
    assert first.json()["id"] == repeat.json()["id"]
    with SessionLocal() as db:
        assert db.query(Bookmark).filter_by(user_id=retry_account["id"], news_id=news_id).count() == 1

    path = f"/api/bookmarks/{news_id}"
    assert client.delete(path, headers=headers).status_code == 200
    assert client.delete(path, headers=headers).status_code == 404
    with SessionLocal() as db:
        assert db.query(Bookmark).filter_by(user_id=retry_account["id"], news_id=news_id).count() == 0


def test_password_change_cannot_be_repeated_with_revoked_session(client, retry_account):
    headers = retry_account["headers"]
    path = "/api/auth/change-password"
    new_password = "QA27-Changed456!"
    payload = {"current_password": retry_account["password"], "new_password": new_password}
    assert client.post(path, json=payload, headers=headers).status_code == 200
    with SessionLocal() as db:
        first_hash = db.get(User, retry_account["id"]).password_hash

    assert client.post(path, json=payload, headers=headers).status_code == 401
    with SessionLocal() as db:
        assert db.get(User, retry_account["id"]).password_hash == first_hash
    assert client.post("/api/auth/login", json={"email": retry_account["email"], "password": new_password}).status_code == 200


def test_email_change_rejects_a_second_change_to_the_same_address(client, retry_account):
    headers = retry_account["headers"]
    new_email = f"qa27-changed-{uuid4().hex}@example.test"
    payload = {"new_email": new_email, "password": retry_account["password"]}
    path = "/api/auth/change-email"
    first = client.post(path, json=payload, headers=headers)
    assert first.status_code == 200
    assert first.json()["email"] == new_email
    with SessionLocal() as db:
        first_update = db.get(User, retry_account["id"]).updated_at

    assert client.post(path, json=payload, headers=headers).status_code == 400
    with SessionLocal() as db:
        user = db.get(User, retry_account["id"])
        assert user.email == new_email
        assert user.updated_at == first_update


@pytest.mark.xfail(strict=True, raises=DuplicateSavedFilter, reason="QA27-BE-01: saved filter is created twice")
def test_saved_filter_replay_with_the_same_key_keeps_one_record(client, retry_account):
    headers = {**retry_account["headers"], "Idempotency-Key": str(uuid4())}
    payload = {"name": "QA27 filter", "filter_payload": {"query": "QA27"}}
    path = "/api/users/saved-filters"
    first = client.post(path, json=payload, headers=headers)
    repeat = client.post(path, json=payload, headers=headers)
    assert first.status_code == repeat.status_code == 201

    with SessionLocal() as db:
        ids = {row.id for row in db.query(SavedFilter).filter_by(user_id=retry_account["id"], name=payload["name"])}
    first_id, repeat_id = first.json()["id"], repeat.json()["id"]
    if first_id != repeat_id and ids == {first_id, repeat_id}:
        raise DuplicateSavedFilter(f"Both POSTs returned 201; DB contains two filters with IDs {sorted(ids)}")
    assert ids == {first_id}, f"Expected one saved filter in the DB, got {len(ids)}"
    assert repeat.json() == first.json()


def test_idempotency_conflict_is_logged(client, admin_headers, caplog):
    slug = f"qa27-{uuid4().hex}"
    payload = {"name": slug, "slug": slug}
    headers = {**admin_headers, "Idempotency-Key": str(uuid4())}
    first = client.post("/api/tags", json=payload, headers=headers)
    assert first.status_code == 201
    try:
        with caplog.at_level("WARNING", logger="pulsenews.requests"):
            conflict = client.post("/api/tags", json={**payload, "name": f"{slug}-other"}, headers=headers)
        assert conflict.status_code == 409
        assert any(
            record.name == "pulsenews.requests"
            and "POST" in record.getMessage()
            and "/tags" in record.getMessage()
            and record.getMessage().endswith(" 409")
            for record in caplog.records
        )
    finally:
        assert client.delete(f"/api/tags/{first.json()['id']}", headers=admin_headers).status_code == 204


def test_ingesting_the_same_article_twice_publishes_one_feed_item(client, admin_headers, entity_factory, monkeypatch):
    source = entity_factory("sources", type="web")
    url = f"{source['url']}/article"
    draft = {"original_url": url, "title": "QA27 local rail service update", "content": "A synthetic article for QA."}
    monkeypatch.setattr(runner, "parse_web_source_detailed", lambda *_: ([draft.copy()], {}))
    monkeypatch.setattr(runner, "enrich_draft_if_needed", lambda _: None)
    path = f"/api/sources/{source['id']}/parse"

    try:
        first = client.post(path, headers=admin_headers)
        repeat = client.post(path, headers=admin_headers)
        assert first.status_code == repeat.status_code == 200
        assert (first.json()["created"], first.json()["duplicates"]) == (1, 0)
        assert (repeat.json()["created"], repeat.json()["duplicates"]) == (0, 1)
        feed = client.get("/api/news", params={"source_id": source["id"]})
        assert feed.status_code == 200
        assert [item["original_url"] for item in feed.json()["items"]] == [url]
        with SessionLocal() as db:
            assert db.query(News).filter_by(source_id=source["id"], original_url=url).count() == 1
    finally:
        assert client.delete(f"/api/sources/{source['id']}", headers=admin_headers).status_code == 204


def test_repeated_payment_webhook_does_not_extend_premium_twice(client, retry_account, monkeypatch):
    secret = "qa27-local-webhook-secret"
    monkeypatch.setattr(settings, "PAYMENT_MODE", "test")
    monkeypatch.setattr(settings, "PAYMENT_WEBHOOK_SECRET", secret)
    headers = retry_account["headers"]
    pending = client.post(
        "/api/subscriptions",
        json={"plan_id": "monthly", "payment_method_token": "pm_pending"},
        headers={**headers, "Idempotency-Key": str(uuid4())},
    )
    assert pending.status_code == 202
    assert client.get("/api/bookmarks/export", headers=headers).status_code == 403
    payment_id = pending.json()["payment_id"]
    with SessionLocal() as db:
        amount = db.get(Payment, payment_id).amount

    body = json.dumps({
        "event_id": str(uuid4()), "payment_id": payment_id,
        "status": "succeeded", "amount": amount, "currency": "RUB",
    }).encode()
    signature = {"X-Payment-Signature": hmac.digest(secret.encode(), body, "sha256").hex()}
    assert client.post("/api/subscriptions/webhook", content=body, headers=signature).status_code == 200
    active = client.get("/api/subscriptions/me", headers=headers)
    assert active.status_code == 200
    assert active.json()["status"] == "active"
    assert client.get("/api/bookmarks/export", headers=headers).status_code == 200

    assert client.post("/api/subscriptions/webhook", content=body, headers=signature).status_code == 200
    after_repeat = client.get("/api/subscriptions/me", headers=headers)
    assert after_repeat.status_code == 200
    assert after_repeat.json() == active.json()  # In particular, the expiry cannot be extended again.
    with SessionLocal() as db:
        assert db.query(PaymentEvent).filter_by(payment_id=payment_id).count() == 1
        assert db.query(Payment).filter_by(user_id=retry_account["id"]).count() == 1
        assert db.query(Subscription).filter_by(user_id=retry_account["id"]).count() == 1
