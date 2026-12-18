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
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_dev_accounts(db)
        seed_database(db)
    yield


@pytest.fixture(scope="session")
def client():
    return TestClient(app)
