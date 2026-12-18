from sqlalchemy import bindparam, inspect, select, update
from sqlalchemy.engine import Connection

from backend.db.models import News
from backend.ml_models.dedup import url_key


def migrate_news_dedup(conn: Connection) -> None:
    """Add and backfill normalized URL keys without removing existing news."""
    columns = {column["name"] for column in inspect(conn).get_columns("news")}
    if "original_url_key" not in columns:
        conn.exec_driver_sql("ALTER TABLE news ADD COLUMN original_url_key VARCHAR(64)")
    conn.exec_driver_sql("CREATE UNIQUE INDEX IF NOT EXISTS ix_news_original_url_key ON news (original_url_key)")

    table = News.__table__
    last_id = 0
    while True:
        rows = conn.execute(
            select(table.c.id, table.c.original_url)
            .where(table.c.id > last_id, table.c.original_url_key.is_(None))
            .order_by(table.c.id)
            .limit(300)
        ).all()
        if not rows:
            return
        last_id = rows[-1].id
        keys = [(row.id, url_key(row.original_url)) for row in rows]
        occupied = set(conn.scalars(select(table.c.original_url_key).where(
            table.c.original_url_key.in_({key for _, key in keys if key})
        )))
        updates = []
        for news_id, key in keys:
            if key and key not in occupied:
                updates.append({"news_id": news_id, "key": key})
                occupied.add(key)
        if updates:
            # Leave pre-existing rows with a colliding URL intact; the key points to one of them.
            conn.execute(
                update(table).where(table.c.id == bindparam("news_id")).values(original_url_key=bindparam("key")),
                updates,
            )
