import secrets
from pathlib import Path

import pytest
from dotenv import dotenv_values

from backend.app.config import Settings


def test_env_template_matches_settings():
    template = Path(__file__).resolve().parents[2] / "backend" / ".env.example"
    values = dotenv_values(template)
    text = template.read_text(encoding="utf-8")
    assert set(values) <= Settings.model_fields.keys()
    for key in set(Settings.model_fields) - values.keys():
        assert f"# {key}=" in text
    for key in ("SECRET_KEY", "DATABASE_URL", "PAYMENT_WEBHOOK_SECRET"):
        assert values[key] == ""
    for key in ("TELEGRAM_API_HASH", "TELEGRAM_SESSION"):
        assert f"# {key}=" in text.splitlines()


def test_settings_hide_sensitive_values_in_repr():
    password = secrets.token_urlsafe(32)
    config = Settings(
        _env_file=None,
        SECRET_KEY=password,
        PAYMENT_WEBHOOK_SECRET=password,
        TELEGRAM_API_HASH=password,
        TELEGRAM_SESSION=password,
        DATABASE_URL=f"postgresql://pulse:{password}@db/pulse",
    )
    assert password not in repr(config)


def test_development_without_secret_uses_ephemeral_key():
    a = Settings(ENV="development", SECRET_KEY="", _env_file=None)
    b = Settings(ENV="development", SECRET_KEY="", _env_file=None)
    assert a.SECRET_KEY != b.SECRET_KEY
    assert len(a.SECRET_KEY.encode()) >= 32
    assert a.SECRET_KEY not in repr(a)
    assert "SECRET_KEY" not in repr(a)


@pytest.mark.parametrize("config", [
    {"ENV": "production", "SECRET_KEY": ""},
    {"ENV": "production", "SECRET_KEY": "short"},
    {"REQUIRE_POSTGRES": True, "SECRET_KEY": "", "DATABASE_URL": "postgresql://pulse:secret@db/pulse"},
])
def test_production_requires_private_secret(config):
    with pytest.raises(RuntimeError, match="private SECRET_KEY"):
        Settings(**config, _env_file=None)


@pytest.mark.parametrize("url", ["", "sqlite:///local.db"])
def test_postgres_requires_postgres_dsn(url):
    with pytest.raises(RuntimeError, match="PostgreSQL DATABASE_URL"):
        Settings(REQUIRE_POSTGRES=True, DATABASE_URL=url, SECRET_KEY=secrets.token_urlsafe(32), _env_file=None)
