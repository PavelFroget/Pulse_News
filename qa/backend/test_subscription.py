import hashlib
import hmac
import json
from datetime import datetime, timedelta
from uuid import uuid4

import pytest

from backend.app.security import create_access_token, decode_token
from backend.app.config import settings
from backend.db.database import SessionLocal
from backend.db.models import Payment, PaymentEvent, Subscription
from backend.services.subscription import renew_due


@pytest.fixture
def buyer(client):
    response = client.post("/api/auth/register", json={
        "email": f"{uuid4().hex}@example.test", "password": "Subscription123!",
    })
    assert response.status_code == 201
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def buy(client, buyer, key="checkout", plan="monthly", token="pm_demo"):
    return client.post("/api/subscriptions", headers={**buyer, "Idempotency-Key": key},
                       json={"plan_id": plan, "payment_method_token": token})


def notify(client, monkeypatch, payment, kind, event_id, *, amount=None, signed=True):
    monkeypatch.setattr(settings, "PAYMENT_WEBHOOK_SECRET", "test-webhook-secret")
    body = json.dumps({"status": kind, "event_id": event_id, "payment_id": payment.id,
                       "amount": payment.amount if amount is None else amount, "currency": "RUB"}).encode()
    signature = hmac.new(b"test-webhook-secret", body, hashlib.sha256).hexdigest()
    return client.post("/api/subscriptions/webhook", content=body, headers={"X-Payment-Signature": signature if signed else "invalid"})


def test_checkout_cancel_access(client, buyer, user_headers):
    plans = client.get("/api/subscriptions/plans").json()
    assert [p["id"] for p in plans] == ["monthly", "annual"]
    assert all(p["features"] and p["price"] > 0 for p in plans)
    assert client.get("/api/subscriptions/me", headers=buyer).status_code == 404
    optional = client.get("/api/subscriptions/me?allow_missing=true", headers=buyer)
    assert optional.status_code == 200 and optional.json() is None
    first = buy(client, buyer)
    assert first.status_code == 201, first.text
    sub = first.json()
    assert sub["status"] == "active" and sub["auto_renew"]
    assert buy(client, buyer).json() == sub
    assert buy(client, buyer, plan="annual").status_code == 409
    assert buy(client, buyer, key="another").status_code == 409
    assert client.get("/api/subscriptions/me", headers=user_headers).status_code == 404
    assert client.get("/api/subscriptions/me", headers=buyer).json() == {k: v for k, v in sub.items() if k != "payment_id"}
    canceled = client.delete("/api/subscriptions/me", headers=buyer).json()
    assert canceled["status"] == "canceled" and not canceled["auto_renew"]
    assert canceled["expires_at"] == sub["expires_at"]
    assert client.get("/api/bookmarks/export", headers=buyer).status_code == 200
    with SessionLocal.begin() as db:
        row = db.get(Subscription, sub["subscription_id"])
        assert db.query(Payment).filter_by(subscription_id=row.id).count() == 1
        row.expires_at = datetime.utcnow() - timedelta(seconds=1)
    assert client.get("/api/subscriptions/me", headers=buyer).json()["status"] == "expired"
    assert client.get("/api/bookmarks/export", headers=buyer).status_code == 403


def test_invalid_checkout(client, buyer):
    assert buy(client, {}).status_code == 401
    for method in ("get", "delete"):
        assert getattr(client, method)("/api/subscriptions/me").status_code == 401
    assert buy(client, buyer, plan="missing").status_code == 422
    assert buy(client, buyer, token="invalid").status_code == 422
    assert buy(client, buyer, token="pm_declined").status_code == 402
    assert buy(client, buyer, key="second").status_code == 201


@pytest.mark.parametrize("expected", ["succeeded", "failed"])
def test_webhooks(client, buyer, monkeypatch, expected):
    response = buy(client, buyer, token="pm_pending")
    assert response.status_code == 202
    with SessionLocal() as db:
        p = db.get(Payment, response.json()["payment_id"])
    event = str(uuid4())
    for _ in range(2):
        assert notify(client, monkeypatch, p, expected, event).status_code == 200
    with SessionLocal() as db:
        assert db.get(Payment, p.id).status == expected
        assert db.query(PaymentEvent).filter_by(event_id=event).count() == 1
    if expected == "succeeded":
        assert client.get("/api/subscriptions/me", headers=buyer).json()["status"] == "active"
        assert notify(client, monkeypatch, p, "refunded", str(uuid4())).status_code == 200
        assert client.get("/api/subscriptions/me", headers=buyer).json()["status"] == "expired"
    else:
        assert client.get("/api/bookmarks/export", headers=buyer).status_code == 403
    assert client.post("/api/subscriptions/webhook", json={}).status_code == 401


def test_automatic_renewal(client, buyer):
    sub_id = buy(client, buyer).json()["subscription_id"]
    with SessionLocal.begin() as db:
        db.get(Subscription, sub_id).expires_at = datetime.utcnow() - timedelta(seconds=5)
    renew_due()
    renew_due()
    with SessionLocal() as db:
        assert db.query(Payment).filter_by(subscription_id=sub_id, status="succeeded").count() == 2
        assert db.get(Subscription, sub_id).expires_at > datetime.utcnow() + timedelta(days=27)



def test_simulator_rejects_external_tokens_and_disabled_mode(client, buyer, monkeypatch):
    assert buy(client, buyer, token="pm_external").status_code == 422
    monkeypatch.setattr(settings, "PAYMENT_MODE", "disabled")
    assert buy(client, buyer).status_code == 503


def test_migration_on_existing_database():
    from sqlalchemy import create_engine, inspect
    from backend.db.migrations.subscriptions import upgrade

    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.exec_driver_sql("CREATE TABLE users (id INTEGER PRIMARY KEY)")
        conn.exec_driver_sql("INSERT INTO users VALUES (1)")
        upgrade(conn)
        upgrade(conn)
        assert set(inspect(conn).get_table_names()) == {"users", "plans", "subscriptions", "payments", "payment_events"}
        assert conn.exec_driver_sql("SELECT id FROM users").scalar_one() == 1

def test_confirmation_is_required_and_period_is_granted_once(client, buyer, monkeypatch):
    result = buy(client, buyer, token="pm_pending", plan="annual")
    assert result.status_code == 202
    with SessionLocal() as db:
        payment = db.get(Payment, result.json()["payment_id"])
    event = str(uuid4())
    assert notify(client, monkeypatch, payment, "succeeded", event, signed=False).status_code == 401
    assert notify(client, monkeypatch, payment, "succeeded", event, amount=1).status_code == 409
    assert client.get("/api/bookmarks/export", headers=buyer).status_code == 403
    assert notify(client, monkeypatch, payment, "succeeded", event).status_code == 200
    snapshot = client.get("/api/subscriptions/me", headers=buyer).json()
    for event_id in (event, str(uuid4())):
        assert notify(client, monkeypatch, payment, "succeeded", event_id).status_code == 200
        assert client.get("/api/subscriptions/me", headers=buyer).json() == snapshot
    assert client.get("/api/bookmarks/export", headers=buyer).status_code == 200
    with SessionLocal() as db:
        assert db.query(Payment).filter_by(subscription_id=snapshot["subscription_id"]).count() == 1


def test_expired_checkout_does_not_record_payment(client, buyer):
    claims = decode_token(buyer["Authorization"].split()[1])
    expired = create_access_token(claims, timedelta(seconds=-10))
    assert buy(client, {"Authorization": "Bearer " + expired}).status_code == 401
    assert buy(client, buyer, token="invalid").status_code == 422
    assert buy(client, buyer, token="pm_timeout").status_code == 504
    with SessionLocal() as db:
        assert db.query(Payment).filter_by(user_id=int(claims["sub"])).count() == 0
    assert client.get("/api/bookmarks/export", headers=buyer).status_code == 403
    assert buy(client, buyer).status_code == 201

def test_parallel_checkout_records_one_payment(client, buyer):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    gate = Barrier(2)

    def submit():
        gate.wait(timeout=10)
        response = buy(client, buyer)
        assert response.status_code == 201
        return response.json()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = [pool.submit(submit) for _ in range(2)]
        first, second = [result.result() for result in results]
    assert first == second
    with SessionLocal() as db:
        assert db.query(Payment).filter_by(subscription_id=first["subscription_id"]).count() == 1
