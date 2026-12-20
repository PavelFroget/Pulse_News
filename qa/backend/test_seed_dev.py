"""Development seed accounts are explicit, idempotent and refused in production."""

import os
import subprocess
import sys
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.config import settings
from backend.app.security import verify_password
from backend.db.database import Base
from backend.db.models import Role, User
from backend.db.seed import DEV_ACCOUNTS, dev_account_password, seed_database, seed_dev_accounts

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "seed_dev.py"


def test_seed_database_does_not_create_user_accounts():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    with Session() as db:
        seed_database(db)
        assert db.query(User).count() == 0


def test_seed_dev_accounts_is_idempotent_and_uses_documented_roles():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    with Session() as db:
        first = seed_dev_accounts(db)
        assert len(first["created"]) == 3
        assert first["existing"] == []
        second = seed_dev_accounts(db)
        assert second["created"] == []
        assert len(second["existing"]) == 3
        assert db.query(User).count() == 3

        users = {user.email: user for user in db.query(User).all()}
        for account in DEV_ACCOUNTS:
            user = users[account["email"]]
            assert user.role.name == account["role"]
            assert user.status == "active"
            assert verify_password(dev_account_password(account), user.password_hash)
            assert dev_account_password(account) != "Demo123!"
            assert dev_account_password(account) != "Admin123!"


def test_seed_dev_script_refuses_production(tmp_path):
    env = os.environ.copy()
    env.update(
        ENV="production",
        DATABASE_URL=f"sqlite:///{(tmp_path / 'prod.db').as_posix()}",
        SEED_ON_START="false",
        ENABLE_SCHEDULER="false",
        SECRET_KEY="seed-script-test-secret-at-least-32-bytes",
    )
    result = subprocess.run(
        [sys.executable, str(SCRIPT)],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 2
    assert "Refusing" in (result.stderr + result.stdout)


def test_seed_dev_script_is_explicit_and_idempotent(tmp_path):
    database = tmp_path / "dev.db"
    env = os.environ.copy()
    env.update(
        ENV="development",
        DATABASE_URL=f"sqlite:///{database.as_posix()}",
        SEED_ON_START="false",
        ENABLE_SCHEDULER="false",
        SECRET_KEY="seed-script-test-secret-at-least-32-bytes",
    )
    first = subprocess.run(
        [sys.executable, str(SCRIPT)],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert first.returncode == 0, first.stdout + first.stderr
    assert "Created: 3" in first.stdout

    second = subprocess.run(
        [sys.executable, str(SCRIPT)],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert second.returncode == 0, second.stdout + second.stderr
    assert "Created: 0" in second.stdout
    assert "already existed: 3" in second.stdout

    engine = create_engine(f"sqlite:///{database.as_posix()}")
    Session = sessionmaker(bind=engine)
    with Session() as db:
        assert db.query(User).count() == 3
        assert {user.email for user in db.query(User).all()} == {a["email"] for a in DEV_ACCOUNTS}
    engine.dispose()


def test_seed_database_after_seed_dev_accounts_creates_catalog_and_news():
    from backend.db.models import News, Source

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    with Session() as db:
        seed_dev_accounts(db)
        assert db.query(Source).count() == 0
        seed_database(db)
        assert db.query(Source).count() > 0
        assert db.query(News).count() > 0
    engine.dispose()


def test_seed_db_then_dev_accounts_creates_starter_activity():
    from backend.db.models import Bookmark, SavedFilter, ViewHistory

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    with Session() as db:
        seed_database(db)
        assert db.query(User).count() == 0
        stats = seed_dev_accounts(db)
        assert len(stats["created"]) == 3
        user = db.query(User).filter(User.email == "user@pulsenews.local").one()
        premium = db.query(User).filter(User.email == "premium@pulsenews.local").one()
        assert db.query(Bookmark).filter_by(user_id=user.id).count() == 8
        assert db.query(Bookmark).filter_by(user_id=premium.id).count() == 4
        assert db.query(ViewHistory).filter_by(user_id=user.id).count() == 15
        assert db.query(SavedFilter).filter_by(user_id=user.id).count() == 1
        # Re-running stays idempotent for activity as well.
        assert seed_dev_accounts(db)["created"] == []
        assert db.query(Bookmark).filter_by(user_id=user.id).count() == 8
        assert db.query(ViewHistory).filter_by(user_id=user.id).count() == 15
        assert db.query(SavedFilter).filter_by(user_id=user.id).count() == 1


def test_seed_dev_accounts_restores_stale_dev_credentials_and_role():
    from backend.app.security import hash_password

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    with Session() as db:
        seed_dev_accounts(db)
        user = db.query(User).filter(User.email == "user@pulsenews.local").one()
        admin_role = next(role for role in db.query(Role).all() if role.name == "admin")
        user.password_hash = hash_password("OldDemo!Password1")
        user.role_id = admin_role.id
        user.status = "blocked"
        db.commit()

        stats = seed_dev_accounts(db)
        assert stats["created"] == []
        assert "user@pulsenews.local" in stats["existing"]
        db.refresh(user)
        assert user.role.name == "user"
        assert user.status == "active"
        assert verify_password(dev_account_password(DEV_ACCOUNTS[0]), user.password_hash)
        assert not verify_password("OldDemo!Password1", user.password_hash)


def test_seed_passwords_can_be_overridden_by_environment(monkeypatch):
    account = DEV_ACCOUNTS[0]
    monkeypatch.setenv(account["password_env"], "Override!Pass123")
    assert dev_account_password(account) == "Override!Pass123"
    monkeypatch.delenv(account["password_env"], raising=False)
    assert dev_account_password(account) == account["default_password"]
    assert settings.is_production is False
