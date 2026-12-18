import os
import sys
import tempfile
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
os.environ.update(DATABASE_URL=f"sqlite:///{Path(tempfile.mkdtemp(prefix='premium-qa-'), 'test.db').as_posix()}",
                  SEED_ON_START="false", ENABLE_SCHEDULER="false",
                  API_RATE_LIMIT_ENABLED="false",
                  SECRET_KEY="premium-tests-secret-at-least-32-characters")

import pytest
from fastapi.testclient import TestClient
from backend.main import app
from backend.db.database import Base, SessionLocal, engine
from backend.db.seed import seed_database, seed_dev_accounts
from backend.db.models import User, Role, News, Payment, Subscription


@pytest.fixture(scope="session")
def client():
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        seed_database(db)
        seed_dev_accounts(db)
    with TestClient(app) as api:
        yield api


@pytest.fixture
def account_factory(client):
    ids = []

    def create(role="user"):
        response = client.post('/api/auth/register', json={
            'email': f'premium_{uuid4().hex}@test.local', 'password': 'Testing123!'})
        assert response.status_code == 201, response.text
        data = response.json()
        uid = data['user']['id']
        ids.append(uid)
        with SessionLocal() as db:
            db.get(User, uid).role_id = db.query(Role).filter_by(name=role).one().id
            db.commit()
        headers = {'Authorization': f"Bearer {data['access_token']}"}
        if role == "premium":
            purchase = client.post("/api/subscriptions", headers={**headers, "Idempotency-Key": uuid4().hex},
                                   json={"plan_id": "monthly", "payment_method_token": "pm_demo"})
            assert purchase.status_code == 201
        return {'id': uid, 'headers': headers}

    yield create
    with SessionLocal() as db:
        for uid in ids:
            db.query(Payment).filter_by(user_id=uid).delete()
            db.query(Subscription).filter_by(user_id=uid).delete()
            db.delete(db.get(User, uid))
        db.commit()


@pytest.fixture
def news_id(client):
    with SessionLocal() as db:
        return db.query(News).filter_by(content_status='active').first().id


@pytest.fixture
def mock_summary(monkeypatch):
    from unittest.mock import Mock
    generator = Mock(return_value={'summary': 'QA summary', 'key_points': ['QA'], 'model_version': 'qa'})
    monkeypatch.setattr('backend.api.news.generate_summary', generator)
    return generator
