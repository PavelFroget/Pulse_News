import json
import urllib.parse
from collections import Counter
from datetime import date, datetime, timedelta
from time import monotonic
from typing import Annotated, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.routing import APIRoute
from sqlalchemy import desc, func, or_, update
from sqlalchemy.orm import Session

from backend.app.config import settings
from backend.app.idempotency import RequestKey, idempotent
from backend.app.schemas import (
    AiSummaryResponse,
    DatabaseId,
    NewsCreate,
    NewsFeedQuery,
    NewsFeedResponse,
    NewsOut,
    ShareInfo,
)
from backend.app.security import (
    get_current_user,
    get_current_user_optional,
    has_auth_header,
    premium_access,
    require_admin,
)
from backend.db.database import get_db
from backend.db.models import Bookmark, Category, News, Region, Source, Tag, User, UserPreference, ViewHistory
from backend.ml_models import dedup
from backend.ml_models.service import generate_summary

router = APIRouter(prefix="/news", tags=["Новости и лента"])

DEFAULT_FEED = NewsFeedQuery()


def _allowed_share_origins() -> set[str]:
    origins: set[str] = set()
    for raw in [settings.FRONTEND_URL, *settings.cors_origins]:
        if not raw or raw == "*":
            continue
        try:
            parsed = urllib.parse.urlsplit(raw.strip())
        except ValueError:
            continue
        if (
            parsed.scheme.lower() in {"http", "https"}
            and parsed.netloc
            and parsed.path in {"", "/"}
            and parsed.username is None
            and parsed.password is None
            and "@" not in parsed.netloc
            and not parsed.query
            and not parsed.fragment
        ):
            origins.add(f"{parsed.scheme.lower()}://{parsed.netloc.lower()}")
    return origins


def _resolve_share_root(base_url: Optional[str]) -> str:
    raw = (base_url if base_url is not None else settings.FRONTEND_URL) or ""
    raw = raw.strip()
    if not raw:
        raise HTTPException(status_code=400, detail="Недопустимый base_url")
    try:
        parsed = urllib.parse.urlsplit(raw)
    except ValueError:
        raise HTTPException(status_code=400, detail="Недопустимый base_url")
    if (
        parsed.scheme.lower() not in {"http", "https"}
        or not parsed.netloc
        or parsed.username is not None
        or parsed.password is not None
        or "@" in parsed.netloc
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
    ):
        raise HTTPException(status_code=400, detail="Недопустимый base_url")
    origin = f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"
    if origin not in _allowed_share_origins():
        raise HTTPException(status_code=400, detail="Недопустимый base_url")
    return origin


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


def _can_arrange(counts: Counter, tail_source, tail_run: int, max_in_row: int) -> bool:
    total = sum(counts.values())
    if total == 0:
        return True
    for source, count in counts.items():
        if count <= 0:
            continue
        others = total - count
        if source == tail_source:
            capacity = (max_in_row - tail_run) + max_in_row * others
        else:
            capacity = max_in_row * (others + 1)
        if count > capacity:
            return False
    return True


def _diversify(items: List[News], max_in_row: int = 2) -> List[News]:
    """Не более N материалов одного источника подряд (правило ленты)."""
    result: List[News] = []
    pending = list(items)
    while pending:
        counts = Counter(item.source_id for item in pending)
        tail_source = result[-1].source_id if result else None
        tail_run = 0
        for item in reversed(result[-max_in_row:]):
            if item.source_id != tail_source:
                break
            tail_run += 1
        chosen_index = None
        for index, candidate in enumerate(pending):
            if candidate.source_id == tail_source and tail_run >= max_in_row:
                continue
            remaining = counts.copy()
            remaining[candidate.source_id] -= 1
            new_run = tail_run + 1 if candidate.source_id == tail_source else 1
            if _can_arrange(remaining, candidate.source_id, new_run, max_in_row):
                chosen_index = index
                break
        if chosen_index is None:
            chosen_index = 0
        result.append(pending.pop(chosen_index))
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
    explicit_sort = "sort_by" in request.query_params
    cacheable = (ttl > 0 and current_user is None and not has_auth_header(request)
                 and not explicit_sort and filters == DEFAULT_FEED)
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
        escaped = filters.query.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pattern = f"%{escaped}%"
        q = q.filter(
            or_(
                News.title.ilike(pattern, escape="\\"),
                News.content.ilike(pattern, escape="\\"),
                News.snippet.ilike(pattern, escape="\\"),
            )
        )

    if filters.sort_by == "popular":
        q = q.order_by(desc(News.views_count), desc(News.published_at))
    else:
        if filters.sort_by == "recommendations" and current_user and current_user.preferences:
            try:
                fav_tags = json.loads(current_user.preferences.favorite_tags or "[]")
            except (ValueError, TypeError):
                fav_tags = []
            if fav_tags:
                q = q.filter(News.tags.any(Tag.id.in_(fav_tags)))
        q = q.order_by(desc(News.published_at), desc(News.id))

    total = q.count()
    items = q.offset((page - 1) * limit).limit(limit).all()
    # Keep source rotation outside explicitly chronological feeds.
    if not explicit_sort or filters.sort_by == "popular":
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
    news = db.query(News).filter(News.id == news_id, News.content_status == "active").first()
    if not news:
        raise HTTPException(status_code=404, detail="Новость не найдена")

    db.execute(
        update(News)
        .where(News.id == news.id)
        .values(views_count=func.coalesce(News.views_count, 0) + 1)
        .execution_options(synchronize_session=False)
    )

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
    news = db.query(News).filter(News.id == news_id, News.content_status == "active").first()
    if not news:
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
    news = db.query(News).filter(News.id == news_id, News.content_status == "active").first()
    if not news:
        raise HTTPException(status_code=404, detail="Новость не найдена")

    daily_limit = 50 if premium_access(db, current_user) else 5

    pref = current_user.preferences
    if not pref:
        raise HTTPException(status_code=500, detail="Профиль предпочтений не найден")
    today = date.today().isoformat()
    reset_result = db.execute(
        update(UserPreference)
        .where(
            UserPreference.user_id == current_user.id,
            or_(UserPreference.ai_usage_date.is_(None), UserPreference.ai_usage_date != today),
        )
        .values(ai_usage_date=today, ai_usage_count=1)
        .execution_options(synchronize_session=False)
    )
    if reset_result.rowcount == 0:
        increment_result = db.execute(
            update(UserPreference)
            .where(
                UserPreference.user_id == current_user.id,
                UserPreference.ai_usage_date == today,
                func.coalesce(UserPreference.ai_usage_count, 0) < daily_limit,
            )
            .values(ai_usage_count=func.coalesce(UserPreference.ai_usage_count, 0) + 1)
            .execution_options(synchronize_session=False)
        )
        if increment_result.rowcount != 1:
            db.rollback()
            raise HTTPException(
                status_code=429,
                detail=f"Дневная квота ИИ-саммари исчерпана ({daily_limit}/день). Оформите Premium для увеличения лимита.",
            )
    db.commit()
    db.refresh(pref)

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
    news = db.query(News).filter(News.id == news_id, News.content_status == "active").first()
    if not news:
        raise HTTPException(status_code=404, detail="Новость не найдена")

    root = _resolve_share_root(base_url)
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
