import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

TMP_DIR = tempfile.mkdtemp(prefix="pulsenews-tests-")
os.environ["DATABASE_URL"] = f"sqlite:///{Path(TMP_DIR, 'test.db').as_posix()}"
os.environ["SEED_ON_START"] = "false"
os.environ["ENABLE_SCHEDULER"] = "false"
os.environ["API_RATE_LIMIT_ENABLED"] = "false"
os.environ["CORS_ORIGINS"] = "http://localhost:5173,http://127.0.0.1:5173"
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
        seed_database(db)
        seed_dev_accounts(db)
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


@pytest.fixture
def anon_client():
    with TestClient(app) as api_client:
        yield api_client


@pytest.fixture
def admin_client(admin_headers):
    with TestClient(app, headers=admin_headers) as api_client:
        yield api_client


@pytest.fixture
def user_client(user_headers):
    with TestClient(app, headers=user_headers) as api_client:
        yield api_client


@pytest.fixture
def entity_factory(admin_client):
    """Create catalog records through API, clean up even after failed assertions."""
    from uuid import uuid4
    from backend.db.models import Language, Region, Source, Tag

    models = {"tags": Tag, "regions": Region, "languages": Language, "sources": Source}
    created = []

    def create(kind, **overrides):
        key = uuid4().hex
        payload = {"name": f"QA {key}"}
        if kind == "tags":
            payload["slug"] = key
        elif kind in {"regions", "languages"}:
            payload["code"] = key[:8]
        else:
            payload["url"] = f"https://example.invalid/{key}"
        payload.update(overrides)
        response = admin_client.post(f"/api/{kind}", json=payload)
        assert response.status_code == 201, response.text
        data = response.json()
        created.append((models[kind], data["id"]))
        return data

    yield create
    with SessionLocal() as db:
        for model, item_id in reversed(created):
            item = db.get(model, item_id)
            if item is not None:
                db.delete(item)
        db.commit()


@pytest.fixture
def news_factory(entity_factory):
    """News has no CRUD API: related-content setup is performed in the test DB."""
    from datetime import datetime
    from uuid import uuid4
    from backend.db.models import News, Tag

    created = []

    def create(source_id=None, tag_ids=(), **overrides):
        if source_id is None:
            source_id = entity_factory("sources")["id"]
        key = uuid4().hex
        payload = dict(title=f"QA news {key}", source_id=source_id,
                       original_url=f"https://example.invalid/news/{key}",
                       content_hash=key, published_at=datetime.utcnow())
        payload.update(overrides)
        with SessionLocal() as db:
            item = News(**payload)
            item.tags = [db.get(Tag, tag_id) for tag_id in tag_ids]
            db.add(item)
            db.commit()
            created.append(item.id)
            return item.id

    yield create
    with SessionLocal() as db:
        for item_id in created:
            item = db.get(News, item_id)
            if item is not None:
                db.delete(item)
        db.commit()
