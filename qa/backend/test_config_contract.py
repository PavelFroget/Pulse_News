import secrets
from pathlib import Path

import pytest
from dotenv import dotenv_values

from backend.app.config import Settings


def test_env_template_matches_settings():
    template = Path(__file__).resolve().parents[2] / "backend" / ".env.example"
    values = dotenv_values(template)
    assert set(values) <= Settings.model_fields.keys()
    for key in set(Settings.model_fields) - values.keys():
        assert f"# {key}=" in template.read_text(encoding="utf-8")
    assert values["SECRET_KEY"] == values["DATABASE_URL"] == ""


def test_demo_without_secret_uses_nonpersistent_key():
    a = Settings(DEMO_MODE=True, SECRET_KEY="", _env_file=None)
    b = Settings(DEMO_MODE=True, SECRET_KEY="", _env_file=None)
    assert a.SECRET_KEY != b.SECRET_KEY
    assert len(a.SECRET_KEY.encode()) >= 32
    assert a.SECRET_KEY not in repr(a)


def test_nondemo_requires_private_secret():
    with pytest.raises(RuntimeError, match="private SECRET_KEY"):
        Settings(DEMO_MODE=False, SECRET_KEY="", _env_file=None)


@pytest.mark.parametrize("url", ["", "sqlite:///local.db"])
def test_staging_does_not_fall_back_to_sqlite(url):
    with pytest.raises(RuntimeError, match="PostgreSQL DATABASE_URL"):
        Settings(REQUIRE_POSTGRES=True, DATABASE_URL=url, SECRET_KEY=secrets.token_urlsafe(32), _env_file=None)
