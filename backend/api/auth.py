import secrets
from datetime import datetime, timedelta
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from backend.app.config import settings
from backend.app.idempotency import RequestKey, idempotent
from backend.app.rate_limiter import login_rate_limiter
from backend.app.schemas import (
    DatabaseId,
    EmailChangeRequest,
    PasswordChangeRequest,
    PasswordResetConfirm,
    PasswordResetRequest,
    SessionOut,
    TokenPair,
    TokenResponse,
    UserLogin,
    UserOut,
    UserRegister,
)
from backend.app.security import (
    access_token_scheme,
    create_user_session,
    decode_token,
    ensure_owner,
    get_self_user,
    hash_password,
    hash_token,
    require_admin,
    revoke_refresh_session,
    revoke_user_sessions,
    rotate_refresh_token,
    validate_password_strength,
    verify_password,
)
from backend.db.database import get_db
from backend.db.models import PasswordResetToken, Role, User, UserConsent, UserPreference, UserSession

router = APIRouter(prefix="/auth", tags=["Авторизация"])

REFRESH_COOKIE_NAME = "refresh_token"
CSRF_COOKIE_NAME = "csrf_token"
CSRF_HEADER_NAME = "X-CSRF-Token"
COOKIE_PATH = f"{settings.API_PREFIX}/auth"
CSRF_COOKIE_PATH = "/"
COOKIE_SAMESITE = "lax"


def _device(request: Request) -> str:
    return (request.headers.get("user-agent") or "unknown")[:255]


def _cookie_max_age() -> int:
    return int(settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60)


def _set_auth_cookies(response: Response, refresh_token: str) -> None:
    """Stores refresh token in an HttpOnly cookie and issues a CSRF double-submit token."""
    max_age = _cookie_max_age()
    secure = settings.cookie_secure
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=refresh_token,
        max_age=max_age,
        path=COOKIE_PATH,
        httponly=True,
        secure=secure,
        samesite=COOKIE_SAMESITE,
    )
    # CSRF cookie is intentionally readable by frontend JS on any page (double-submit pattern).
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=secrets.token_urlsafe(32),
        max_age=max_age,
        path=CSRF_COOKIE_PATH,
        httponly=False,
        secure=secure,
        samesite=COOKIE_SAMESITE,
    )


def _clear_auth_cookies(response: Response) -> None:
    secure = settings.cookie_secure
    for key, httponly, path in (
        (REFRESH_COOKIE_NAME, True, COOKIE_PATH),
        (CSRF_COOKIE_NAME, False, CSRF_COOKIE_PATH),
    ):
        response.delete_cookie(
            key=key,
            path=path,
            httponly=httponly,
            secure=secure,
            samesite=COOKIE_SAMESITE,
        )


def _verify_csrf(request: Request) -> None:
    cookie_value = request.cookies.get(CSRF_COOKIE_NAME)
    header_value = request.headers.get(CSRF_HEADER_NAME)
    if not cookie_value or not header_value or not secrets.compare_digest(cookie_value, header_value):
        raise HTTPException(status_code=403, detail="Недействительный CSRF-токен")


def _token_response(user: User, access: str) -> TokenResponse:
    return TokenResponse(
        access_token=access,
        token_type="bearer",
        user=UserOut.model_validate(user),
    )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
@idempotent(TokenResponse)
def register(
    payload: UserRegister,
    request: Request,
    response: Response,
    request_key: RequestKey,
    db: Session = Depends(get_db),
):
    if not payload.consent:
        raise HTTPException(status_code=400, detail="Необходимо согласие на обработку персональных данных")
    validate_password_strength(payload.password)

    email = payload.email.lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=400, detail="Пользователь с таким email уже зарегистрирован")

    role = db.query(Role).filter(Role.name == "user").first()
    if not role:
        raise HTTPException(status_code=503, detail="Регистрация временно недоступна")

    user = User(
        email=email,
        password_hash=hash_password(payload.password),
        role_id=role.id,
        status="active",
    )
    db.add(user)
    db.flush()

    db.add(
        UserPreference(
            user_id=user.id,
            muted_sources="[]",
            favorite_tags="[]",
            favorite_categories="[]",
            sensitive_categories_opt_in=False,
            ai_usage_count=0,
        )
    )
    db.add(
        UserConsent(
            user_id=user.id,
            terms_version="2026-01",
            personal_data_consent=True,
            marketing_consent=False,
            ip_hash=hash_token(login_rate_limiter.get_client_ip(request)),
        )
    )

    access, refresh = create_user_session(db, user, _device(request), commit=False)
    _set_auth_cookies(response, refresh)
    return _token_response(user, access)


@router.post("/login", response_model=TokenResponse)
def login(payload: UserLogin, request: Request, response: Response, db: Session = Depends(get_db)):
    login_rate_limiter.check_rate_limit(request, payload.email)

    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if not user or not verify_password(payload.password, user.password_hash):
        login_rate_limiter.record_failure(request, payload.email)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Неверный email или пароль",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if user.status != "active":
        raise HTTPException(status_code=403, detail="Аккаунт заблокирован или неактивен")

    login_rate_limiter.record_success(request, payload.email)
    access, refresh = create_user_session(db, user, _device(request))
    _set_auth_cookies(response, refresh)
    return _token_response(user, access)


@router.post("/refresh", response_model=TokenPair)
def refresh_token(request: Request, response: Response, db: Session = Depends(get_db)):
    _verify_csrf(request)
    token = request.cookies.get(REFRESH_COOKIE_NAME)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Требуется refresh-токен",
            headers={"WWW-Authenticate": "Bearer"},
        )
    access, refresh = rotate_refresh_token(db, token)
    _set_auth_cookies(response, refresh)
    return TokenPair(access_token=access, token_type="bearer")


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    all_devices: bool = False,
    token: str | None = Depends(access_token_scheme),
    db: Session = Depends(get_db),
):
    # A bearer access token is sent explicitly by the caller (never ambient),
    # so a header-authenticated logout does not need CSRF protection. Browser
    # logout uses the HttpOnly refresh cookie and always requires CSRF.
    csrf_header = request.headers.get(CSRF_HEADER_NAME)
    if token and csrf_header is None:
        payload = decode_token(token)
        session_id = None if all_devices else int(payload["sid"])
        revoked = revoke_user_sessions(db, int(payload["sub"]), session_id)
        db.commit()
        _clear_auth_cookies(response)
        return {"message": "Сессия завершена", "revoked_sessions": revoked}

    _verify_csrf(request)
    refresh_token = request.cookies.get(REFRESH_COOKIE_NAME)
    revoked = 0
    if refresh_token:
        revoked = revoke_refresh_session(db, refresh_token, all_devices=all_devices)
        if revoked:
            db.commit()
    _clear_auth_cookies(response)
    return {"message": "Сессия завершена", "revoked_sessions": revoked}


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_self_user)):
    return current_user


@router.post("/change-password")
def change_password(
    payload: PasswordChangeRequest,
    request: Request,
    current_user: User = Depends(get_self_user),
    db: Session = Depends(get_db),
):
    ensure_owner(payload.user_id, current_user)
    login_rate_limiter.check_rate_limit(request, current_user.email)
    if not verify_password(payload.current_password, current_user.password_hash):
        login_rate_limiter.record_failure(request, current_user.email)
        raise HTTPException(status_code=400, detail="Текущий пароль указан неверно")
    login_rate_limiter.record_success(request, current_user.email)
    if payload.new_password == payload.current_password:
        raise HTTPException(status_code=400, detail="Новый пароль не должен совпадать с текущим")
    validate_password_strength(payload.new_password)

    current_user.password_hash = hash_password(payload.new_password)
    current_user.updated_at = datetime.utcnow()
    revoke_user_sessions(db, current_user.id)
    db.commit()
    return {"message": "Пароль изменён. Все сессии завершены, войдите заново."}


@router.post("/change-email")
def change_email(
    payload: EmailChangeRequest,
    request: Request,
    current_user: User = Depends(get_self_user),
    db: Session = Depends(get_db),
):
    ensure_owner(payload.user_id, current_user)
    login_rate_limiter.check_rate_limit(request, current_user.email)
    if not verify_password(payload.password, current_user.password_hash):
        login_rate_limiter.record_failure(request, current_user.email)
        raise HTTPException(status_code=400, detail="Текущий пароль указан неверно")
    login_rate_limiter.record_success(request, current_user.email)
    new_email = payload.new_email.lower()
    if new_email == current_user.email.lower():
        raise HTTPException(status_code=400, detail="Новый email совпадает с текущим")
    existing = db.query(User).filter(User.email == new_email).first()
    if existing and existing.id != current_user.id:
        raise HTTPException(status_code=400, detail="Пользователь с таким email уже зарегистрирован")

    current_user.email = new_email
    current_user.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(current_user)
    return {"message": "Email успешно изменён", "email": current_user.email}


@router.get("/sessions", response_model=List[SessionOut])
def list_sessions(current_user: User = Depends(get_self_user), db: Session = Depends(get_db)):
    return (
        db.query(UserSession)
        .filter(UserSession.user_id == current_user.id, UserSession.is_active.is_(True))
        .order_by(UserSession.created_at.desc())
        .all()
    )


@router.delete("/sessions/{session_id}")
def revoke_session(
    session_id: DatabaseId,
    current_user: User = Depends(get_self_user),
    db: Session = Depends(get_db),
):
    session = db.get(UserSession, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Сессия не найдена")
    if session.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Недостаточно прав")
    revoke_user_sessions(db, current_user.id, session_id)
    db.commit()
    return {"message": "Сессия отозвана"}


@router.post("/password-reset/request")
def request_password_reset(payload: PasswordResetRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    response = {"message": "Если аккаунт существует, ссылка для восстановления будет отправлена."}
    if not user:
        return response

    raw_token = secrets.token_urlsafe(32)
    db.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=hash_token(raw_token),
            expires_at=datetime.utcnow() + timedelta(minutes=15),
        )
    )
    db.commit()
    return response


@router.post("/password-reset/confirm")
def confirm_password_reset(payload: PasswordResetConfirm, request: Request, db: Session = Depends(get_db)):
    login_rate_limiter.check_rate_limit(request)
    validate_password_strength(payload.new_password)
    token_hash = hash_token(payload.token)
    record = (
        db.query(PasswordResetToken)
        .filter(
            PasswordResetToken.token_hash == token_hash,
            PasswordResetToken.used.is_(False),
            PasswordResetToken.expires_at >= datetime.utcnow(),
        )
        .first()
    )
    if not record:
        login_rate_limiter.record_failure(request)
        raise HTTPException(status_code=400, detail="Ссылка недействительна или истекла")
    login_rate_limiter.record_success(request)

    user = db.query(User).filter(User.id == record.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Пользователь не найден")

    user.password_hash = hash_password(payload.new_password)
    record.used = True
    revoke_user_sessions(db, user.id)
    db.commit()
    return {"message": "Пароль сброшен. Войдите с новым паролем."}


@router.get("/rate-limit-status")
def get_rate_limit_status(_=Depends(require_admin)):
    """Возвращает статистику защиты от перебора паролей."""
    return login_rate_limiter.get_stats()
