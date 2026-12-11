import json
import urllib.parse
from datetime import date, datetime, timedelta
from time import monotonic
from typing import Annotated, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.routing import APIRoute
from sqlalchemy import desc, or_
from sqlalchemy.orm import Session

from backend.app.config import settings
from backend.app.idempotency import RequestKey, idempotent
from backend.app.schemas import AiSummaryResponse, DatabaseId, NewsCreate, NewsFeedQuery, NewsFeedResponse, NewsOut, ShareInfo
from backend.app.security import (
    get_current_user,
    get_current_user_optional,
    has_auth_header,
    premium_access,
    require_admin,
)
from backend.db.database import get_db
from backend.db.models import Bookmark, Category, News, Region, Source, Tag, User, ViewHistory
from backend.ml_models import dedup
from backend.ml_models.service import generate_summary

router = APIRouter(prefix="/news", tags=["Новости и лента"])

FRONTEND_URL = "http://localhost:5173"
DEFAULT_FEED = NewsFeedQuery()


def _read_default_feed(request: Request, ttl: int) -> bytes | None:
    cached = getattr(request.app.state, "default_feed", None)
    if cached and monotonic() - cached[0] < ttl:
        return cached[1]
    return None


def _cache_hit(body: bytes) -> Response:
    return Response(body, media_type="application/json", headers={"X-Feed-Cache": "HIT"})


class DefaultFeedCacheRoute(APIRoute):
    def get_route_handler(self):
        handle = super().get_route_handler()

        async def cached_feed(request: Request) -> Response:
            ttl = settings.FEED_CACHE_TTL_SECONDS
            # Only this public, parameter-free request can skip the sync dependencies.
            if (ttl > 0 and not request.scope["query_string"] and not has_auth_header(request)
                    and not getattr(request.app.state, "initializing", False)):
                if (body := _read_default_feed(request, ttl)) is not None:
                    return _cache_hit(body)

            response = await handle(request)
            # Save the actual serialized response after validation, not a mutable model.
            if response.status_code == 200 and response.headers.get("X-Feed-Cache") == "MISS":
                request.app.state.default_feed = (monotonic(), response.body)
            return response

        return cached_feed


def _serialize(item: News, bookmarked_ids: set[int] | None = None) -> NewsOut:
    out = NewsOut.model_validate(item)
    out.is_bookmarked = bool(bookmarked_ids and item.id in bookmarked_ids)
    return out


def _bookmarked_ids(db: Session, user: Optional[User]) -> set[int]:
    if not user:
        return set()
    return {row[0] for row in db.query(Bookmark.news_id).filter(Bookmark.user_id == user.id).all()}


def _diversify(items: List[News], max_in_row: int = 2) -> List[News]:
    """Не более N материалов одного источника подряд (правило ленты)."""
    result: List[News] = []
    pending = list(items)
    while pending:
        placed = False
        for index, candidate in enumerate(pending):
            tail = result[-max_in_row:]
            if len(tail) == max_in_row and all(x.source_id == candidate.source_id for x in tail):
                continue
            result.append(candidate)
            pending.pop(index)
            placed = True
            break
        if not placed:
            result.append(pending.pop(0))
    return result


@router.post("", response_model=NewsOut, status_code=201)
@idempotent(NewsOut)
def create_news(payload: NewsCreate, request_key: RequestKey, db: Session = Depends(get_db), actor=Depends(require_admin)):
    for model, ref in ((Source, payload.source_id), (Category, payload.category_id), (Region, payload.region_id)):
        if ref is not None and db.get(model, ref) is None:
            raise HTTPException(422, "Неизвестный источник, категория или регион")
    tags = db.query(Tag).filter(Tag.id.in_(payload.tag_ids)).all() if payload.tag_ids else []
    if len(tags) != len(set(payload.tag_ids)):
        raise HTTPException(422, "Неизвестный тег")

    key = dedup.url_key(payload.original_url)
    if not key:
        raise HTTPException(422, "Некорректный URL новости")
    digest = dedup.content_hash(key, payload.title, payload.content or "")
    if dedup.exact_duplicate(db, payload.original_url, key):
        raise HTTPException(409, "Новость уже существует")
    news = News(**payload.model_dump(exclude={"tag_ids", "published_at"}), tags=tags, content_hash=digest, original_url_key=key,
                published_at=payload.published_at or datetime.utcnow())
    db.add(news)
    db.flush()
    return news


def get_news_feed(
    filters: Annotated[NewsFeedQuery, Query()],
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional),
):
    ttl = settings.FEED_CACHE_TTL_SECONDS
    cacheable = ttl > 0 and current_user is None and not has_auth_header(request) and filters == DEFAULT_FEED
    if cacheable and (body := _read_default_feed(request, ttl)) is not None:
        return _cache_hit(body)

    page = filters.cursor or filters.page
    limit = filters.limit
    q = db.query(News).filter(
        News.content_status == "active",
        News.canonical_news_id.is_(None),
    )

    if current_user and current_user.preferences and current_user.preferences.muted_sources:
        try:
            muted = json.loads(current_user.preferences.muted_sources or "[]")
            if muted:
                q = q.filter(~News.source_id.in_(muted))
        except (ValueError, TypeError):
            pass

    if filters.category_id:
        q = q.filter(News.category_id == filters.category_id)
    if filters.tag_id:
        q = q.filter(News.tags.any(Tag.id == filters.tag_id))
    if filters.region_id:
        q = q.filter(News.region_id == filters.region_id)
    if filters.language_code:
        q = q.filter(News.language_code == filters.language_code.lower())
    if filters.source_id:
        q = q.filter(News.source_id == filters.source_id)
    if filters.date_from:
        q = q.filter(News.published_at >= filters.date_from)
    if filters.date_to:
        q = q.filter(News.published_at <= filters.date_to)
    if filters.query and filters.query.strip():
        pattern = f"%{filters.query.strip()}%"
        q = q.filter(or_(News.title.ilike(pattern), News.content.ilike(pattern), News.snippet.ilike(pattern)))

    if filters.sort_by == "popular":
        q = q.order_by(desc(News.views_count), desc(News.published_at))
    elif filters.sort_by == "recommendations" and current_user and current_user.preferences:
        try:
            fav_tags = json.loads(current_user.preferences.favorite_tags or "[]")
        except (ValueError, TypeError):
            fav_tags = []
        if fav_tags:
            q = q.filter(News.tags.any(Tag.id.in_(fav_tags))).order_by(desc(News.published_at))
        else:
            q = q.order_by(desc(News.published_at))
    else:
        q = q.order_by(desc(News.published_at))

    total = q.count()
    items = q.offset((page - 1) * limit).limit(limit).all()
    items = _diversify(items)
    bookmarked = _bookmarked_ids(db, current_user)
    total_pages = (total + limit - 1) // limit if total else 1

    feed = NewsFeedResponse(
        items=[_serialize(item, bookmarked) for item in items],
        total=total,
        page=page,
        limit=limit,
        total_pages=total_pages,
        next_cursor=page + 1 if page < total_pages else None,
    )
    if cacheable:
        response.headers["X-Feed-Cache"] = "MISS"
    return feed


router.add_api_route("", get_news_feed, methods=["GET"], response_model=NewsFeedResponse,
                     route_class_override=DefaultFeedCacheRoute)


@router.get("/{news_id}", response_model=NewsOut)
def get_news_detail(
    news_id: DatabaseId,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional),
):
    news = db.query(News).filter(News.id == news_id).first()
    if not news or news.deleted:
        raise HTTPException(status_code=404, detail="Новость не найдена")

    news.views_count = (news.views_count or 0) + 1

    if current_user:
        recent = (
            db.query(ViewHistory)
            .filter(
                ViewHistory.user_id == current_user.id,
                ViewHistory.news_id == news.id,
                ViewHistory.viewed_at >= datetime.utcnow() - timedelta(seconds=30),
            )
            .first()
        )
        if not recent:
            db.add(ViewHistory(user_id=current_user.id, news_id=news.id))
    db.commit()
    db.refresh(news)

    return _serialize(news, _bookmarked_ids(db, current_user))


@router.get("/{news_id}/similar", response_model=List[NewsOut])
def get_similar_news(news_id: DatabaseId, limit: int = Query(4, ge=1, le=12), db: Session = Depends(get_db)):
    news = db.query(News).filter(News.id == news_id).first()
    if not news or news.deleted:
        raise HTTPException(status_code=404, detail="Новость не найдена")

    similar: List[News] = []
    if news.cluster_id:
        similar = (
            db.query(News)
            .filter(
                News.cluster_id == news.cluster_id,
                News.id != news.id,
                News.content_status == "active",
            )
            .limit(limit)
            .all()
        )

    if len(similar) < limit:
        exclude_ids = [news.id] + [item.id for item in similar]
        tag_ids = [tag.id for tag in news.tags]
        extra_query = db.query(News).filter(
            News.id.notin_(exclude_ids),
            News.content_status == "active",
            News.canonical_news_id.is_(None),
        )
        if tag_ids:
            extra_query = extra_query.filter(News.tags.any(Tag.id.in_(tag_ids)))
        similar.extend(extra_query.order_by(desc(News.published_at)).limit(limit - len(similar)).all())

    return [_serialize(item) for item in similar]


@router.post("/{news_id}/summary", response_model=AiSummaryResponse)
def get_ai_summary(
    news_id: DatabaseId,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    news = db.query(News).filter(News.id == news_id).first()
    if not news or news.deleted:
        raise HTTPException(status_code=404, detail="Новость не найдена")

    daily_limit = 50 if premium_access(db, current_user) else 5

    pref = current_user.preferences
    if not pref:
        raise HTTPException(status_code=500, detail="Профиль предпочтений не найден")
    today = date.today().isoformat()
    if pref.ai_usage_date != today:
        pref.ai_usage_date = today
        pref.ai_usage_count = 0
    if pref.ai_usage_count >= daily_limit:
        raise HTTPException(
            status_code=429,
            detail=f"Дневная квота ИИ-саммари исчерпана ({daily_limit}/день). Оформите Premium для увеличения лимита.",
        )
    pref.ai_usage_count += 1
    db.commit()

    summary = generate_summary(news.title, news.content or news.snippet or "")
    return AiSummaryResponse(
        news_id=news.id,
        title=news.title,
        summary=summary["summary"],
        key_points=summary["key_points"],
        model_version=summary["model_version"],
        quota_left=max(0, daily_limit - pref.ai_usage_count),
    )


@router.get("/{news_id}/share", response_model=ShareInfo)
def get_share_links(news_id: DatabaseId, base_url: Optional[str] = None, db: Session = Depends(get_db)):
    news = db.query(News).filter(News.id == news_id).first()
    if not news or news.deleted:
        raise HTTPException(status_code=404, detail="Новость не найдена")

    root = (base_url or FRONTEND_URL).rstrip("/")
    article_url = f"{root}/news/{news.id}"
    encoded_url = urllib.parse.quote(article_url)
    encoded_title = urllib.parse.quote(news.title)

    return ShareInfo(
        news_id=news.id,
        title=news.title,
        url=article_url,
        telegram_url=f"https://t.me/share/url?url={encoded_url}&text={encoded_title}",
        vk_url=f"https://vk.com/share.php?url={encoded_url}&title={encoded_title}",
        whatsapp_url=f"https://api.whatsapp.com/send?text={encoded_title}%20{encoded_url}",
        twitter_url=f"https://twitter.com/intent/tweet?url={encoded_url}&text={encoded_title}",
    )
