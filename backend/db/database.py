from fastapi import Request
from sqlalchemy import inspect
from sqlalchemy.engine import Connection, Engine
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


def init_db(bind: Engine | Connection | None = None) -> None:
    # Startup can supply the transaction that owns the PostgreSQL advisory lock.
    if isinstance(bind, Connection):
        _init_schema(bind)
    else:
        with (engine if bind is None else bind).begin() as conn:
            _init_schema(conn)


def _init_schema(conn: Connection) -> None:
    # Import models so that metadata is populated before create_all.
    from backend.db import models  # noqa: F401
    from backend.db.migrations import migrate_news_dedup

    Base.metadata.create_all(bind=conn)

    # Safe migration for existing SQLite and PostgreSQL databases.
    if conn.dialect.name in {"sqlite", "postgresql"}:
        columns = {column["name"] for column in inspect(conn).get_columns("news")}
        if "image_url" not in columns:
            conn.exec_driver_sql("ALTER TABLE news ADD COLUMN image_url VARCHAR(1000)")
        if "telegram_metadata" not in columns:
            conn.exec_driver_sql("ALTER TABLE news ADD COLUMN telegram_metadata JSON")
        migrate_news_dedup(conn)
