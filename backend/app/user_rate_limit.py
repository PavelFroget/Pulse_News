import math
from time import time

from fastapi import HTTPException
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from backend.app.config import settings
from backend.db.models import UserRequestWindow

LIMIT = 60
WINDOW_SECONDS = 60


def enforce_user_rate_limit(db: Session, user_id: int) -> None:
    if not settings.API_RATE_LIMIT_ENABLED:
        return

    table = UserRequestWindow.__table__
    insert = pg_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
    # The upsert locks this account's row across workers/instances, also on the first request.
    accepted = db.scalar(
        insert(table).values(user_id=user_id, accepted=[]).on_conflict_do_update(
            index_elements=[table.c.user_id], set_={"user_id": user_id},
        ).returning(table.c.accepted)
    )
    now = time()
    accepted = [at for at in accepted if at > now - WINDOW_SECONDS]
    if len(accepted) >= LIMIT:
        retry_after = max(1, math.ceil(min(accepted) + WINDOW_SECONDS - now))
        db.rollback()
        raise HTTPException(
            status_code=429,
            detail="Превышен лимит запросов на пользователя",
            headers={"Retry-After": str(retry_after)},
        )

    db.execute(table.update().where(table.c.user_id == user_id).values(accepted=[*accepted, now]))
    # Release the row before proceeding to the endpoint; quota also counts unsuccessful actions.
    db.commit()
