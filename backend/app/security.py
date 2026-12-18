import hashlib
import logging
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Iterable, Optional

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import APIKeyHeader, OAuth2PasswordBearer
from fastapi.security.utils import get_authorization_scheme_param
from sqlalchemy import func, literal, or_, select, update
from sqlalchemy.orm import Session

from backend.app.config import settings
from backend.app.user_rate_limit import enforce_user_rate_limit
from backend.db.database import get_db
from backend.db.models import User, UserSession

logger = logging.getLogger("pulsenews.auth")

PULSE_AUTH_HEADER = "X-PulseNews-Authorization"


class PulseNewsBearer(APIKeyHeader):
    def __init__(self):
        super().__init__(name=PULSE_AUTH_HEADER, scheme_name="PulseNewsBearer", auto_error=False,
                         description=f"`Bearer <access_token>` из `POST {settings.API_PREFIX}/auth/login`.")

    async def __call__(self, request: Request) -> str | None:
        value = await super().__call__(request) or request.headers.get("Authorization")
        scheme, token = get_authorization_scheme_param(value)
        return token if scheme.lower() == "bearer" and token else None


access_token_scheme = (
    PulseNewsBearer() if settings.USE_PULSE_HEADER
    else OAuth2PasswordBearer(tokenUrl=f"{settings.API_PREFIX}/auth/login", auto_error=False)
)


def has_auth_header(request: Request) -> bool:
    return "Authorization" in request.headers or (
        settings.USE_PULSE_HEADER and PULSE_AUTH_HEADER in request.headers
    )

PASSWORD_POLICY_MESSAGE = (
    "Пароль должен содержать не менее 8 символов и включать минимум 3 из 4 групп: "
    "строчные буквы, заглавные буквы, цифры, специальные символы."
)


def hash_password(password: str) -> str:
    """PBKDF2-HMAC-SHA256 with a random salt (stdlib only, no external deps)."""
    salt = secrets.token_hex(16)
    iterations = 260_000
    key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), iterations)
    return f"pbkdf2:sha256:{iterations}${salt}${key.hex()}"


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        if not hashed_password or "$" not in hashed_password:
            return False
        header, salt, stored_key = hashed_password.split("$")
        iterations = int(header.split(":")[2])
        new_key = hashlib.pbkdf2_hmac(
            "sha256", plain_password.encode("utf-8"), salt.encode("utf-8"), iterations
        ).hex()
        return secrets.compare_digest(new_key, stored_key)
    except Exception:
        return False


def validate_password_strength(password: str) -> None:
    if len(password) < 8:
        raise HTTPException(status_code=422, detail=PASSWORD_POLICY_MESSAGE)
    classes = 0
    classes += bool(re.search(r"[a-z]", password))
    classes += bool(re.search(r"[A-Z]", password))
    classes += bool(re.search(r"\d", password))
    classes += bool(re.search(r"[^A-Za-z0-9]", password))
    if classes < 3:
        raise HTTPException(status_code=422, detail=PASSWORD_POLICY_MESSAGE)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _encode(data: dict, expires_delta: timedelta, token_type: str) -> str:
    payload = data.copy()
    payload.update(
        {
            "exp": datetime.now(timezone.utc) + expires_delta,
            "iat": datetime.now(timezone.utc),
            "type": token_type,
            "jti": uuid.uuid4().hex,
        }
    )
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    limit = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    return _encode(data, min(expires_delta, limit) if expires_delta is not None else limit, "access")


def create_refresh_token(data: dict) -> str:
    return _encode(data, timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS), "refresh")


def decode_token(token: str, expected_type: str = "access") -> dict:
    try:
        payload = jwt.decode(
            token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM], options={"require": ["exp", "iat", "sub"]}
        )
        lifetime = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES) if expected_type == "access" else timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
        if datetime.now(timezone.utc).timestamp() >= payload["iat"] + lifetime.total_seconds():
            raise jwt.ExpiredSignatureError()
    except (jwt.PyJWTError, TypeError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Недействительный или просроченный токен авторизации",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if payload.get("type") != expected_type:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Неверный тип токена",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return payload


def create_user_session(db: Session, user: User, device_info: str | None = None, *, commit: bool = True) -> tuple[str, str]:
    """Creates a session row and returns (access_token, refresh_token)."""
    session = UserSession(
        user_id=user.id,
        refresh_token_hash="",
        device_info=(device_info or "")[:255] or None,
        expires_at=datetime.utcnow() + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        is_active=True,
    )
    db.add(session)
    db.flush()
    refresh_token = create_refresh_token({"sub": str(user.id), "sid": session.id})
    session.refresh_token_hash = hash_token(refresh_token)
    access_token = _session_access_token(user, session.id)
    if commit:
        db.commit()
    return access_token, refresh_token


def _session_access_token(user: User, session_id: int) -> str:
    return create_access_token(
        {
            "sub": str(user.id),
            "email": user.email,
            "role": user.role.name if user.role else "user",
            "sid": session_id,
        }
    )


def revoke_user_sessions(db: Session, user_id: int, session_id: int | None = None) -> int:
    statement = update(UserSession).where(UserSession.user_id == user_id, UserSession.is_active.is_(True))
    if session_id is not None:
        statement = statement.where(UserSession.id == session_id)
    result = db.execute(
        statement.values(is_active=False, refresh_token_hash=""),
        execution_options={"synchronize_session": False},
    )
    return result.rowcount


def rotate_refresh_token(db: Session, token: str) -> tuple[str, str]:
    payload = decode_token(token, expected_type="refresh")
    rejected = HTTPException(status_code=401, detail="Сессия недействительна. Войдите снова.")
    legacy = "sid" not in payload
    try:
        user_id = int(payload["sub"])
        session_id = None if legacy else int(payload["sid"])
    except (TypeError, ValueError):
        raise rejected from None

    now = datetime.utcnow()
    token_hash = hash_token(token)
    stored_hash = UserSession.refresh_token_hash
    if legacy:
        # Tokens issued before sid was added can be identified only by their stored hash.
        session_id = db.scalar(select(UserSession.id).where(
            UserSession.user_id == user_id,
            or_(stored_hash == token_hash, stored_hash.endswith(f":{token_hash}")),
        ))
        if session_id is None:
            logger.warning("auth.token.reuse_attempt", extra={"token_type": "refresh"})
            raise rejected

    next_token = create_refresh_token({"sub": str(user_id), "sid": session_id})
    next_hash = hash_token(next_token)
    # Retain one legacy hash so a sid-less token can still be recognized after rotation.
    legacy_suffix = f":{token_hash}" if legacy else func.substr(stored_hash, len(token_hash) + 1)
    current_hash = func.substr(stored_hash, 1, len(token_hash))
    expires_at = now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    active_user = select(User.id).where(User.id == user_id, User.status == "active").exists()
    # Claim the current token by updating its session first. Concurrent rotations and revocations
    # serialize on this row, and the previous token can be consumed only once.
    result = db.execute(
        update(UserSession)
        .where(
            UserSession.id == session_id,
            UserSession.user_id == user_id,
            current_hash == token_hash,
            UserSession.is_active.is_(True),
            UserSession.expires_at > now,
            active_user,
        )
        .values(refresh_token_hash=literal(next_hash) + legacy_suffix, expires_at=expires_at),
        execution_options={"synchronize_session": False},
    )
    if result.rowcount != 1:
        session = db.get(UserSession, session_id)
        if session and session.user_id == user_id:
            replaced = session.refresh_token_hash.split(":", 1)[0] != token_hash
            if not session.is_active or replaced:
                logger.warning("auth.token.reuse_attempt", extra={"token_type": "refresh", "session_id": session.id})
            if session.is_active and replaced and session.expires_at > now:
                revoke_user_sessions(db, user_id, session_id)
                db.commit()
        raise rejected

    access = _session_access_token(db.get(User, user_id), session_id)
    db.commit()
    return access, next_token


def revoke_refresh_session(db: Session, token: str, all_devices: bool = False) -> int:
    """Revokes the session bound to a refresh token, or all sessions of its user."""
    try:
        payload = decode_token(token, expected_type="refresh")
        user_id = int(payload["sub"])
    except (HTTPException, KeyError, TypeError, ValueError):
        return 0
    if all_devices:
        return revoke_user_sessions(db, user_id)
    session_id = payload.get("sid")
    if session_id is None:
        return 0
    try:
        session_id = int(session_id)
    except (TypeError, ValueError):
        return 0
    session = (
        db.query(UserSession)
        .filter(UserSession.id == session_id, UserSession.user_id == user_id, UserSession.is_active.is_(True))
        .first()
    )
    if not session:
        return 0
    stored_hash = session.refresh_token_hash or ""
    if stored_hash.split(":", 1)[0] != hash_token(token):
        # A rotated or forged token must not terminate the currently active session.
        return 0
    return revoke_user_sessions(db, user_id, session_id)


def _resolve_user(token: Optional[str], db: Session) -> Optional[User]:
    if not token:
        return None
    try:
        payload = decode_token(token)
        user_id = int(payload["sub"])
        session_id = int(payload["sid"])
    except (HTTPException, KeyError, TypeError, ValueError):
        return None
    row = (
        db.query(User, UserSession)
        .join(UserSession, UserSession.user_id == User.id)
        .filter(
            User.id == user_id,
            User.status == "active",
            UserSession.id == session_id,
        )
        .first()
    )
    if row is None:
        return None
    user, session = row
    if not session.is_active:
        logger.warning("auth.token.reuse_attempt", extra={"token_type": "access", "session_id": session.id})
        return None
    return user if session.expires_at > datetime.utcnow() else None


def get_current_user_optional(
    token: Optional[str] = Depends(access_token_scheme),
    db: Session = Depends(get_db),
) -> Optional[User]:
    user = _resolve_user(token, db)
    if user is not None:
        enforce_user_rate_limit(db, user.id)
    return user


def get_current_user(
    token: Optional[str] = Depends(access_token_scheme),
    db: Session = Depends(get_db),
) -> User:
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Требуется авторизация в системе",
            headers={"WWW-Authenticate": "Bearer"},
        )
    user = _resolve_user(token, db)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Недействительный токен или сессия завершена",
            headers={"WWW-Authenticate": "Bearer"},
        )
    enforce_user_rate_limit(db, user.id)
    return user


def ensure_owner(user_id: Optional[int], current_user: User) -> None:
    if user_id is not None and user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Недостаточно прав")


def get_self_user(user_id: Optional[int] = None, current_user: User = Depends(get_current_user)) -> User:
    ensure_owner(user_id, current_user)
    return current_user


def require_role(allowed_roles: Iterable[str]):
    allowed = set(allowed_roles)

    def role_checker(current_user: User = Depends(get_current_user)) -> User:
        role_name = current_user.role.name if current_user.role else "guest"
        if role_name not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Недостаточно прав. Требуется одна из ролей: {', '.join(sorted(allowed))}",
            )
        return current_user

    return role_checker


require_admin = require_role(["admin"])
def premium_access(db, user):
    from backend.services.subscription import current, has_access

    return user.role.name == "admin" or has_access(current(db, user.id))


def require_premium(current_user: User = Depends(get_self_user), db: Session = Depends(get_db)):
    if not premium_access(db, current_user):
        raise HTTPException(403, "Требуется активная подписка Premium")
    return current_user
