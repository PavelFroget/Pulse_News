import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

TMP_DIR = tempfile.mkdtemp(prefix="pulsenews-tests-")
os.environ["DATABASE_URL"] = f"sqlite:///{Path(TMP_DIR, 'test.db').as_posix()}"
os.environ["SEED_ON_START"] = "false"
os.environ["ENABLE_SCHEDULER"] = "false"
os.environ["SECRET_KEY"] = "test-secret-key-pulsenews-2026-at-least-32-bytes"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from backend.db.database import Base, SessionLocal, engine  # noqa: E402
from backend.db.seed import seed_database, seed_dev_accounts  # noqa: E402
from backend.main import app  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def prepare_database():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_dev_accounts(db)
        seed_database(db)
    finally:
        db.close()
    yield


@pytest.fixture(scope="session")
def client():
    return TestClient(app)


def _login(client, email, password):
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture()
def user_headers(client):
    return _login(client, "user@pulsenews.local", "PnUser!7Kx9mQ2v")


@pytest.fixture()
def premium_headers(client):
    return _login(client, "premium@pulsenews.local", "PnPremium!4Rt8wZ3n")


@pytest.fixture()
def admin_headers(client):
    return _login(client, "admin@pulsenews.local", "PnAdmin!6Hs2yL9c")
