from fastapi import Request
from sqlalchemy.orm import declarative_base

from backend.db.session import DatabaseUnavailable, SessionLocal, engine

Base = declarative_base()


def get_db(request: Request):
    if getattr(request.app.state, "initializing", False):
        raise DatabaseUnavailable()
    db = SessionLocal()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def init_db(bind=None) -> None:
    # Import models so that metadata is populated before create_all.
    from backend.db import models  # noqa: F401

    bind = engine if bind is None else bind
    Base.metadata.create_all(bind=bind)

    # Safe migration for existing SQLite database
    if bind.dialect.name == "sqlite":
        with bind.begin() as conn:
            columns = [row[1] for row in conn.exec_driver_sql("PRAGMA table_info(news)").fetchall()]
            if "image_url" not in columns:
                conn.exec_driver_sql("ALTER TABLE news ADD COLUMN image_url VARCHAR(1000)")
