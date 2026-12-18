"""Reserve the key, apply the mutation and save its response in one transaction."""
import base64
import hashlib
import hmac
import json
from datetime import datetime, timedelta
from functools import wraps
from typing import Annotated
from uuid import UUID

from cryptography.fernet import Fernet
from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from backend.app.config import settings
from backend.db.models import IdempotencyKey


async def read_key(request: Request, idempotency_key: UUID | None = Header(default=None, description="UUID операции. Повторите тот же ключ и JSON для получения исходного ответа в течение 24 часов.")):
    if idempotency_key is None:
        return None
    body = json.dumps(await request.json(), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    digest = hmac.new(settings.SECRET_KEY.encode(), b"request:" + body.encode(), hashlib.sha256).hexdigest()
    return str(idempotency_key), request.scope["route"].path, digest


RequestKey = Annotated[tuple | None, Depends(read_key)]


def idempotent(schema):
    def decorate(handler):
        @wraps(handler)
        def wrapped(*args, **kwargs):
            db = kwargs["db"]
            info = kwargs["request_key"]
            if info:
                key, endpoint, digest = info
                actor = kwargs.get("actor")
                scope = dict(user_id=actor.id if actor else 0, endpoint=endpoint, key=key)
                now = datetime.utcnow()
                db.execute(delete(IdempotencyKey).where(IdempotencyKey.created_at <= now - timedelta(hours=24)))
                insert = sqlite_insert if db.get_bind().dialect.name == "sqlite" else pg_insert
                reservation = insert(IdempotencyKey).values(**scope, request_hash=digest, created_at=now)
                inserted = db.execute(reservation.on_conflict_do_nothing()).rowcount
                record = db.get(IdempotencyKey, scope)
                secret = hmac.digest(settings.SECRET_KEY.encode(), b"idempotency-response-v1", "sha256")
                cipher = Fernet(base64.urlsafe_b64encode(secret))
                if not inserted:
                    if not hmac.compare_digest(record.request_hash, digest):
                        raise HTTPException(409, "Ключ уже использован для другого запроса")
                    result = schema.model_validate_json(cipher.decrypt(record.response.encode()))
                    db.commit()  # Persist expiry cleanup even when the response was replayed.
                    return result
            result = schema.model_validate(handler(*args, **kwargs))
            if info:
                record.response = cipher.encrypt(result.model_dump_json().encode()).decode()
            db.commit()
            return result

        return wrapped
    return decorate
