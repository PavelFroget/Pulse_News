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
        if "raw_message_ref" not in columns:
            conn.exec_driver_sql("ALTER TABLE news ADD COLUMN raw_message_ref VARCHAR(255)")
        source_columns = {column["name"] for column in inspect(conn).get_columns("sources")}
        for name, ddl in (
            ("auth_error_count", "INTEGER NOT NULL DEFAULT 0"),
            ("retry_after_at", "TIMESTAMP"),
            ("gap_started_at", "TIMESTAMP"),
            ("pending_gap_ids", "JSON"),
            ("gap_cutoff_id", "INTEGER NOT NULL DEFAULT 0"),
        ):
            if name not in source_columns:
                conn.exec_driver_sql(f"ALTER TABLE sources ADD COLUMN {name} {ddl}")
        migrate_news_dedup(conn)
        parse_run_columns = {
            column["name"] for column in inspect(conn).get_columns("parse_runs")
        }
        if "pending_source_ids" not in parse_run_columns:
            conn.exec_driver_sql("ALTER TABLE parse_runs ADD COLUMN pending_source_ids JSON")
