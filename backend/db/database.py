import logging

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from backend.app.config import settings

logger = logging.getLogger("pulsenews.database")

connect_args = {"check_same_thread": False} if settings.DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(settings.DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    # Import models so that metadata is populated before create_all.
    from backend.db import models  # noqa: F401

    Base.metadata.create_all(bind=engine)

    # Safe migration for existing SQLite database only
    if engine.dialect.name != "sqlite":
        return
    try:
        with engine.begin() as conn:
            columns = [row[1] for row in conn.exec_driver_sql("PRAGMA table_info(news)").fetchall()]
            if "image_url" not in columns:
                conn.exec_driver_sql("ALTER TABLE news ADD COLUMN image_url VARCHAR(1000)")
    except Exception as exc:
        logger.warning("SQLite migration for news.image_url skipped/failed: %s", exc)
