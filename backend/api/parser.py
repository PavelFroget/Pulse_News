"""API router for news parser diagnostics, testing and controls."""
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.app.config import settings
from backend.app.schemas import TelegramMetadata
from backend.app.security import get_current_user_optional
from backend.db.database import get_db
from backend.db.models import News, Source, User
from backend.parsers import runner

router = APIRouter(prefix="/parser", tags=["Парсер новостей"])


def _verify_parser_access(current_user: Optional[User] = Depends(get_current_user_optional)) -> Optional[User]:
    if settings.DEMO_MODE and not settings.TELEGRAM_SESSION:
        return current_user
    if not current_user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Требуется авторизация",
        )
    role_name = current_user.role.name if current_user.role else "guest"
    if role_name != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Требуются права администратора",
        )
    return current_user


# --- Schemas ---
class SourceBrief(BaseModel):
    id: int
    name: str
    type: str
    url: str
    status: str
    last_parsed_at: Optional[str] = None


class ParserStatusOut(BaseModel):
    telegram_enabled: bool
    scheduler_enabled: bool
    total_news: int
    total_sources: int
    web_sources: int
    telegram_sources: int
    active_sources: int
    sources: List[SourceBrief]


class TelegramToggleIn(BaseModel):
    enabled: Optional[bool] = None


class TelegramToggleOut(BaseModel):
    telegram_enabled: bool
    message: str


class ParserTestIn(BaseModel):
    url: str = Field(min_length=1, max_length=1000)
    source_type: Optional[str] = "auto"
    save_to_db: bool = False
    source_id: Optional[int] = None


class ParsedNewsPreview(BaseModel):
    title: str
    content: Optional[str] = None
    snippet: Optional[str] = None
    image_url: Optional[str] = None
    original_url: str
    published_at: Optional[str] = None
    category: str
    region: str
    language: str
    tags: List[str]
    clickbait_score: float
    is_explicit: bool
    status: str  # preview | inserted | duplicate | updated
    saved_news_id: Optional[int] = None
    is_duplicate: bool = False
    telegram_metadata: Optional[TelegramMetadata] = None


class ParserTestOut(BaseModel):
    success: bool
    url: str
    detected_type: str
    fetched_count: int
    created_count: int
    duplicate_count: int
    logs: List[str]
    items: List[ParsedNewsPreview]
    error: Optional[str] = None


class RunResultItem(BaseModel):
    source_id: Optional[int] = None
    source: Optional[str] = None
    type: Optional[str] = None
    fetched: Optional[int] = 0
    created: Optional[int] = 0
    duplicates: Optional[int] = 0
    deleted: int = 0
    skipped: Optional[bool] = False
    reason: Optional[str] = None
    error: Optional[str] = None


class RunSummaryOut(BaseModel):
    sources_processed: int
    sources_skipped_telegram: int = 0
    created: int
    duplicates: int = 0
    deleted: int = 0
    results: List[Dict[str, Any]]


# --- Routes ---
@router.get("/status", response_model=ParserStatusOut)
def get_parser_status(db: Session = Depends(get_db), _=Depends(_verify_parser_access)):
    """Returns current status of parsers, sources and Telegram toggle."""
    sources = db.query(Source).order_by(Source.name).all()
    total_news = db.query(News).filter(News.content_status != "deleted").count()
    web_count = sum(1 for s in sources if s.type != "telegram")
    tg_count = sum(1 for s in sources if s.type == "telegram")
    active_count = sum(1 for s in sources if s.status == "active")

    briefs = [
        SourceBrief(
            id=s.id,
            name=s.name,
            type=s.type,
            url=s.url,
            status=s.status,
            last_parsed_at=str(s.last_parsed_at) if s.last_parsed_at else None,
        )
        for s in sources
    ]

    return ParserStatusOut(
        telegram_enabled=settings.ENABLE_TELEGRAM_PARSING,
        scheduler_enabled=settings.ENABLE_SCHEDULER,
        total_news=total_news,
        total_sources=len(sources),
        web_sources=web_count,
        telegram_sources=tg_count,
        active_sources=active_count,
        sources=briefs,
    )


@router.post("/toggle-telegram", response_model=TelegramToggleOut)
def toggle_telegram(
    payload: Optional[TelegramToggleIn] = None,
    _=Depends(_verify_parser_access),
):
    """Toggles Telegram parsing on/off."""
    if payload and payload.enabled is not None:
        settings.ENABLE_TELEGRAM_PARSING = payload.enabled
    else:
        settings.ENABLE_TELEGRAM_PARSING = not settings.ENABLE_TELEGRAM_PARSING

    state_str = "включён" if settings.ENABLE_TELEGRAM_PARSING else "отключён"
    return TelegramToggleOut(
        telegram_enabled=settings.ENABLE_TELEGRAM_PARSING,
        message=f"Парсинг Telegram-каналов успешно {state_str}.",
    )


@router.post("/test", response_model=ParserTestOut)
def test_parser_endpoint(
    payload: ParserTestIn,
    db: Session = Depends(get_db),
    _=Depends(_verify_parser_access),
):
    """Tests parsing on any arbitrary URL or Telegram channel, optionally saving to DB."""
    result = runner.test_parse_url(
        url=payload.url,
        source_type=payload.source_type or "auto",
        save_to_db=payload.save_to_db,
        source_id=payload.source_id,
        db=db,
    )
    return ParserTestOut(**result)


@router.post("/run-web", response_model=RunSummaryOut)
def run_web_parsers(
    db: Session = Depends(get_db),
    _=Depends(_verify_parser_access),
):
    """Runs ingestion for ALL active Web/RSS sources (Telegram excluded)."""
    return runner.parse_all_active(db=db, include_telegram=False)


@router.post("/run-telegram", response_model=RunSummaryOut)
def run_telegram_parsers(
    db: Session = Depends(get_db),
    _=Depends(_verify_parser_access),
):
    """Runs ingestion specifically for ALL active Telegram sources."""
    return runner.parse_all_telegram(db=db)


@router.post("/run-all", response_model=RunSummaryOut)
def run_all_parsers(
    include_telegram: Optional[bool] = Query(None),
    db: Session = Depends(get_db),
    _=Depends(_verify_parser_access),
):
    """Runs ingestion for all active sources, honoring the include_telegram parameter."""
    return runner.parse_all_active(db=db, include_telegram=include_telegram)
