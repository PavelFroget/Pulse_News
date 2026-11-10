import secrets
from datetime import datetime, timedelta
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from backend.app.config import settings
from backend.app.schemas import (
    PasswordChangeRequest,
    PasswordResetConfirm,
    PasswordResetRequest,
    RefreshRequest,
    SessionOut,
    TokenResponse,
    UserLogin,
    UserOut,
    UserRegister,
)
from backend.app.security import (
    create_access_token,
    create_user_session,
    decode_token,
    get_current_user,
    hash_password,
    hash_token,
    oauth2_scheme,
    validate_password_strength,
    verify_password,
)
from backend.db.database import get_db
from backend.db.models import PasswordResetToken, Role, User, UserConsent, UserPreference, UserSession

router = APIRouter(prefix="/auth", tags=["Авторизация"])


def _device(request: Request) -> str:
    return (request.headers.get("user-agent") or "unknown")[:255]


def _token_response(user: User, access: str, refresh: str) -> TokenResponse:
    return TokenResponse(
        access_token=access,
        token_type="bearer",
        refresh_token=refresh,
        user=UserOut.model_validate(user),
    )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: UserRegister, request: Request, db: Session = Depends(get_db)):
    if not payload.consent:
        raise HTTPException(status_code=400, detail="Необходимо согласие на обработку персональных данных")
    validate_password_strength(payload.password)

    email = payload.email.lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=400, detail="Пользователь с таким email уже зарегистрирован")

    role = db.query(Role).filter(Role.name == "user").first()
    if not role:
        raise HTTPException(status_code=500, detail="Роли не инициализированы. Запустите seed базы данных.")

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
        )
    )
    db.commit()
    db.refresh(user)

    access, refresh = create_user_session(db, user, _device(request))
    return _token_response(user, access, refresh)


@router.post("/login", response_model=TokenResponse)
def login(payload: UserLogin, request: Request, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Неверный email или пароль",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if user.status != "active":
        raise HTTPException(status_code=403, detail="Аккаунт заблокирован или неактивен")

    access, refresh = create_user_session(db, user, _device(request))
    return _token_response(user, access, refresh)


@router.post("/refresh")
def refresh_token(payload: RefreshRequest, db: Session = Depends(get_db)):
    data = decode_token(payload.refresh_token, expected_type="refresh")
    user_id = data.get("sub")
    token_hash = hash_token(payload.refresh_token)
    session = (
        db.query(UserSession)
        .filter(
            UserSession.user_id == int(user_id),
            UserSession.refresh_token_hash == token_hash,
            UserSession.is_active.is_(True),
        )
        .first()
    )
    if not session or session.expires_at < datetime.utcnow():
        raise HTTPException(status_code=401, detail="Сессия недействительна. Войдите снова.")

    user = db.query(User).filter(User.id == int(user_id), User.status == "active").first()
    if not user:
        raise HTTPException(status_code=401, detail="Пользователь не найден")

    access = create_access_token(
        {
            "sub": str(user.id),
            "email": user.email,
            "role": user.role.name if user.role else "user",
            "sid": session.id,
        }
    )
    return {"access_token": access, "token_type": "bearer"}


@router.post("/logout")
def logout(
    all_devices: bool = False,
    token: str = Depends(oauth2_scheme),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    payload = decode_token(token)
    sid = payload.get("sid")
    query = db.query(UserSession).filter(UserSession.user_id == current_user.id, UserSession.is_active.is_(True))
    if not all_devices and sid:
        query = query.filter(UserSession.id == int(sid))
    revoked = query.update({UserSession.is_active: False}, synchronize_session=False)
    db.commit()
    return {"message": "Сессия завершена", "revoked_sessions": revoked}


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    return current_user


@router.post("/change-password")
def change_password(
    payload: PasswordChangeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(status_code=400, detail="Текущий пароль указан неверно")
    if payload.new_password == payload.current_password:
        raise HTTPException(status_code=400, detail="Новый пароль не должен совпадать с текущим")
    validate_password_strength(payload.new_password)

    current_user.password_hash = hash_password(payload.new_password)
    current_user.updated_at = datetime.utcnow()
    db.query(UserSession).filter(
        UserSession.user_id == current_user.id,
        UserSession.is_active.is_(True),
    ).update({UserSession.is_active: False}, synchronize_session=False)
    db.commit()
    return {"message": "Пароль изменён. Все сессии завершены, войдите заново."}


@router.get("/sessions", response_model=List[SessionOut])
def list_sessions(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return (
        db.query(UserSession)
        .filter(UserSession.user_id == current_user.id, UserSession.is_active.is_(True))
        .order_by(UserSession.created_at.desc())
        .all()
    )


@router.delete("/sessions/{session_id}")
def revoke_session(
    session_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    session = (
        db.query(UserSession)
        .filter(UserSession.id == session_id, UserSession.user_id == current_user.id)
        .first()
    )
    if not session:
        raise HTTPException(status_code=404, detail="Сессия не найдена")
    session.is_active = False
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

    if settings.DEMO_MODE:
        response["reset_token"] = raw_token
        response["expires_in_minutes"] = 15
    return response


@router.post("/password-reset/confirm")
def confirm_password_reset(payload: PasswordResetConfirm, db: Session = Depends(get_db)):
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
        raise HTTPException(status_code=400, detail="Ссылка недействительна или истекла")

    user = db.query(User).filter(User.id == record.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Пользователь не найден")

    user.password_hash = hash_password(payload.new_password)
    record.used = True
    db.query(UserSession).filter(UserSession.user_id == user.id).update(
        {UserSession.is_active: False}, synchronize_session=False
    )
    db.commit()
    return {"message": "Пароль сброшен. Войдите с новым паролем."}