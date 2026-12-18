from types import SimpleNamespace

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.exc import SQLAlchemyError

from backend.app.rate_limiter import ml_rate_limiter
from backend.app.schemas import (
    MLAnalyzeRequest,
    MLAnalyzeResponse,
    MLDeduplicateRequest,
    MLDeduplicateResponse,
    MLSimHashRequest,
    MLSimHashResponse,
)
from backend.app.security import _resolve_user, access_token_scheme, decode_token
from backend.app.user_rate_limit import enforce_user_rate_limit
from backend.db import database
from backend.db.models import User
from backend.db.session import DatabaseUnavailable
from backend.ml_models.service import (
    analyze,
    compute_simhash,
    generate_summary,
    is_near_duplicate,
    ml_circuit_breaker,
)


def _unauthorized(detail: str = "Недействительный токен или сессия завершена") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def _stateless_user(payload: dict):
    """Build the minimal user identity for ML calls while the database is unavailable."""
    try:
        user_id = int(payload["sub"])
        int(payload["sid"])
    except (KeyError, TypeError, ValueError):
        raise _unauthorized() from None
    return SimpleNamespace(id=user_id, role=SimpleNamespace(name=payload.get("role", "user")))


def _authenticate_ml_user(request: Request, token: str | None):
    if not token:
        raise _unauthorized("Требуется авторизация в системе")
    payload = decode_token(token)
    fallback_user = _stateless_user(payload)
    # ML stays available during a database outage using the short-lived signed access token.
    if getattr(request.app.state, "initializing", False):
        return fallback_user

    db = None
    try:
        db = database.SessionLocal()
        user = _resolve_user(token, db)
        if not user:
            raise _unauthorized()
        enforce_user_rate_limit(db, user.id)
        return user
    except (DatabaseUnavailable, SQLAlchemyError):
        return fallback_user
    finally:
        if db is not None:
            db.close()


def require_ml_access(
    response: Response,
    request: Request,
    token: str | None = Depends(access_token_scheme),
) -> User:
    """Authenticates the caller and applies a per-user sliding-window rate limit."""
    current_user = _authenticate_ml_user(request, token)
    limit, remaining = ml_rate_limiter.consume(f"user:{current_user.id}")
    if limit:
        response.headers["X-RateLimit-Limit"] = str(limit)
        response.headers["X-RateLimit-Remaining"] = str(remaining)
    return current_user


router = APIRouter(prefix="/ml", tags=["ML-сервис"], dependencies=[Depends(require_ml_access)])


@router.get("/status")
def get_ml_status():
    """Возвращает текущее состояние ML-сервиса и Circuit Breaker."""
    return ml_circuit_breaker.get_status()


@router.post("/analyze", response_model=MLAnalyzeResponse)
def analyze_content(payload: MLAnalyzeRequest):
    data = analyze(payload.title, payload.content or "", raw_date=payload.raw_date)
    return MLAnalyzeResponse(**data)


@router.post("/summary")
def summarize_content(payload: MLAnalyzeRequest):
    return generate_summary(payload.title, payload.content or "")


@router.post("/deduplicate", response_model=MLDeduplicateResponse)
def check_deduplication(payload: MLDeduplicateRequest):
    """Сравнивает две новости и определяет, являются ли они дубликатами (Near-Duplicate Detection)."""
    threshold = payload.threshold if payload.threshold is not None else 0.60
    is_dup, score, details = is_near_duplicate(
        title1=payload.title1,
        content1=payload.content1 or "",
        title2=payload.title2,
        content2=payload.content2 or "",
        threshold=threshold,
    )
    return MLDeduplicateResponse(
        is_duplicate=is_dup,
        similarity_score=score,
        threshold=threshold,
        title_similarity=details.get("title_similarity", 0.0),
        content_similarity=details.get("content_similarity", 0.0),
        simhash_similarity=details.get("simhash_similarity", 0.0),
        simhash1=details.get("simhash1", "0x0"),
        simhash2=details.get("simhash2", "0x0"),
        hamming_distance=details.get("hamming_distance", 64),
        status="ok",
    )


@router.post("/simhash", response_model=MLSimHashResponse)
def get_text_simhash(payload: MLSimHashRequest):
    """Вычисляет 64-битный хэш SimHash для текста."""
    h = compute_simhash(payload.text)
    return MLSimHashResponse(
        simhash=f"0x{h:016x}",
        simhash_int=h,
    )
