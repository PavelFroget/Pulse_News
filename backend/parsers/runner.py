"""Normalisation, deduplication, ML analysis and persistence of parsed content."""
import logging
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.alerts import emit_alert
from backend.app.config import settings
from backend.app.net_guard import UnsafeUrl, ensure_public_url
from backend.db.database import SessionLocal
from backend.db.models import (
    Category, Language, News, NewsFingerprint, Region, Source, Tag, TelegramPostEvent,
)
from backend.db.session import DatabaseUnavailable
from backend.ml_models import dedup
from backend.ml_models.service import analyze, find_duplicate_candidate
from backend.parsers.base import BaseParser
from backend.parsers.telegram_parser import extract_channel_handle, parse_telegram_detailed, telegram_message_id
from backend.parsers.web_parser import enrich_draft_if_needed, parse_web_source_detailed

logger = logging.getLogger("pulsenews.runner")

TELEGRAM_AUTH_ERROR_LIMIT = 5
TELEGRAM_GAP_TTL = timedelta(hours=24)


def telegram_access_method() -> str:
    """Record which access path was used to register/parse a Telegram channel."""
    if settings.TELEGRAM_SESSION and settings.TELEGRAM_API_ID and settings.TELEGRAM_API_HASH:
        return "mtproto"
    return "preview"


_telegram_access_method = telegram_access_method


def _missing_post_ids(post_ids: set[int], limit: int = 100, cutoff: int = 0) -> list[int]:
    """Find absent Telegram message IDs between known posts, bounded for one poll."""
    missing: list[int] = []
    ordered = sorted(post_ids)
    for left, right in zip(ordered, ordered[1:]):
        if right > left + 1:
            start = max(left + 1, cutoff + 1)
            if start < right:
                missing.extend(range(start, min(right, start + limit - len(missing))))
        if len(missing) >= limit:
            break
    return missing


def _get_or_create_category(db: Session, name: str) -> Category:
    category = db.query(Category).filter(Category.name == name).first()
    if not category:
        slug = re.sub(r"[^a-zа-я0-9]+", "-", name.lower()).strip("-")
        category = Category(name=name, slug=slug or "other")
        db.add(category)
        db.flush()
    return category


def _get_or_create_region(db: Session, name: str) -> Optional[Region]:
    region = db.query(Region).filter(Region.name == name).first()
    return region


def _get_or_create_tag(db: Session, name: str) -> Tag:
    tag = db.query(Tag).filter(Tag.name == name).first()
    if not tag:
        slug = re.sub(r"[^a-zа-я0-9]+", "-", name.lower()).strip("-")
        tag = Tag(name=name, slug=slug or name.lower(), is_system=True)
        db.add(tag)
        db.flush()
    return tag


@dataclass
class DraftResult:
    analysis: dict
    status: str
    duplicate: bool = False
    news: News | None = None


def _exact_duplicate(db: Session, url: str, key: str, telegram_id: str | None) -> News | None:
    existing = dedup.exact_duplicate(db, url, key)
    if existing is not None or not telegram_id or "/" not in telegram_id:
        return existing

    # Older parsers could store a different URL or use an underscore in the post ID.
    canonical = telegram_id.lower()
    return db.query(News).filter(
        News.source.has(type="telegram"),
        func.lower(News.external_message_id).in_([canonical, canonical.replace("/", "_", 1)]),
    ).order_by(News.id).first()


def _fingerprint(
    db: Session, title: str, content: str, published_at: datetime | None = None,
) -> tuple[dedup.Fingerprint | None, tuple[News, float] | None]:
    if settings.DEDUP_MODE == "off":
        return None, None
    try:
        vector = dedup.vectorize(title, content)
        return vector, dedup.near_duplicate(db, vector, published_at) if published_at else None
    except (DatabaseUnavailable, SQLAlchemyError):
        raise
    except Exception as error:
        logger.warning("Text deduplication failed (%s); using URL identity only", type(error).__name__)
        emit_alert("ml.degraded", reason="dedup_fallback")
        return None, None


def _process_draft(
    db: Session, source: Source | None, draft: dict, *, persist: bool, preview: bool = False,
    enrich: bool = True,
) -> DraftResult | None:
    title = (draft.get("title") or "").strip()
    url = (draft.get("original_url") or draft.get("source_url") or "").strip()
    key = dedup.url_key(url) if len(url) <= 1000 else None
    if not title or key is None or draft.get("deleted"):
        return None

    draft["original_url"] = url
    telegram = draft.get("telegram_metadata") is not None or (source is not None and source.type == "telegram")
    external_id = draft.get("external_message_id")
    telegram_id = external_id if telegram else None
    existing = _exact_duplicate(db, url, key, telegram_id)
    existing_content = (existing.content or "") if existing is not None else ""
    can_extend = (
        not telegram and existing is not None and existing.content_status != "deleted"
        and source is not None and existing.source_id == source.id
    )
    if not telegram and enrich and (
        existing is None or (can_extend and not existing_content) or (preview and len(existing_content) < 300)
    ):
        enrich_draft_if_needed(draft)

    # Keep the original Telegram text so UTF-16 entity offsets still match it.
    content = draft.get("content") or ""
    if not telegram:
        content = content.strip()
        draft["content"] = content
    raw_date = str(draft["published_at"]) if draft.get("published_at") else None
    analysis = analyze(title, content, raw_date=raw_date) if existing is None or preview else {}

    if existing is not None:
        status = "duplicate"
        if persist and can_extend and len(content) > len(existing_content) + 100:
            existing.content = content
            if not existing.snippet or existing.snippet == existing.title:
                existing.snippet = (draft.get("snippet") or content)[:500]
            if not existing.image_url and draft.get("image_url"):
                existing.image_url = draft.get("image_url")
            existing.content_hash = dedup.content_hash(key, existing.title, content)
            vector, _ = _fingerprint(db, existing.title, content)
            stored = db.get(NewsFingerprint, existing.id)
            if vector is not None:
                db.merge(NewsFingerprint(news_id=existing.id, vector=vector))
            elif stored is not None:
                db.delete(stored)
            db.flush()
            status = "updated"
        return DraftResult(analysis, status, True, existing)

    published_at = analysis["published_at"]
    vector, candidate = _fingerprint(db, title, content, published_at)
    canonical = candidate[0] if candidate and settings.DEDUP_MODE == "apply" else None
    if candidate:
        logger.info("near_duplicate mode=%s source_id=%s canonical_id=%s similarity=%.3f",
                    settings.DEDUP_MODE, source.id if source is not None else None, candidate[0].id, candidate[1])
    if not persist:
        return DraftResult(analysis, "duplicate" if canonical is not None else "preview", canonical is not None)

    assert source is not None
    language = db.query(Language).filter(Language.code == analysis["language"]).first()
    category = _get_or_create_category(db, analysis["category"])
    region = _get_or_create_region(db, analysis["region"])
    raw_message_ref = (
        f"telegram:{external_id}" if telegram and external_id else draft.get("raw_message_ref")
    )

    # ML Near-Duplicate Detection & Auto-Clustering
    canonical_id: Optional[int] = None
    cluster_id: Optional[int] = None

    if canonical is None and getattr(settings, "ML_DEDUP_ENABLED", True):
        pub_date = analysis.get("published_at") or draft.get("published_at") or datetime.utcnow()
        window_hours = getattr(settings, "ML_DEDUP_WINDOW_HOURS", 48)
        threshold = getattr(settings, "ML_DEDUP_SIMILARITY_THRESHOLD", 0.60)
        since_date = pub_date - timedelta(hours=window_hours)

        cand_query = db.query(News).filter(
            News.content_status == "active",
            News.published_at >= since_date,
        )
        if category and category.id:
            cand_query = cand_query.filter(
                (News.category_id == category.id) | (News.category_id.is_(None))
            )
        candidate_rows = cand_query.order_by(News.published_at.desc()).limit(100).all()

        if candidate_rows:
            candidate_dicts = [
                {
                    "id": c.id,
                    "title": c.title,
                    "content": c.content or "",
                    "cluster_id": c.cluster_id,
                    "canonical_news_id": c.canonical_news_id,
                }
                for c in candidate_rows
            ]
            dup_match = find_duplicate_candidate(
                title, content, candidate_dicts, threshold=threshold
            )
            if dup_match:
                matched_cand, sim_score, _ = dup_match
                target_canonical_id = (
                    matched_cand["canonical_news_id"]
                    if matched_cand.get("canonical_news_id")
                    else matched_cand["id"]
                )
                canonical_row = db.query(News).filter(News.id == target_canonical_id).first()
                if canonical_row:
                    if not canonical_row.cluster_id:
                        canonical_row.cluster_id = canonical_row.id
                        db.flush()
                    canonical_id = canonical_row.id
                    cluster_id = canonical_row.cluster_id
                    logger.info(
                        "ML deduplication: matched '%s' with canonical #%d '%s' (similarity: %.3f)",
                        title,
                        canonical_id,
                        canonical_row.title,
                        sim_score,
                    )

    news = News(
        source_id=source.id,
        category_id=category.id,
        region_id=region.id if region else None,
        title=title[:500],
        content=content or None,
        snippet=(draft.get("snippet") or content or title)[:500],
        image_url=draft.get("image_url"),
        original_url=url,
        original_url_key=key,
        content_hash=dedup.content_hash(key, title, content),
        published_at=published_at,
        language_code=language.code if language else analysis["language"],
        is_explicit=analysis["is_explicit"],
        clickbait_score=analysis["clickbait_score"],
        external_message_id=external_id,
        raw_message_ref=raw_message_ref,
        telegram_metadata=draft.get("telegram_metadata") if source.type == "telegram" else None,
        quality_score=source.source_quality_score,
        canonical_news_id=canonical_id,
        cluster_id=cluster_id,
    )
    tags = [_get_or_create_tag(db, tag_name) for tag_name in analysis["tags"][:5]]
    try:
        with _savepoint(db):
            db.add(news)
            news.tags = tags
            if canonical is not None:
                dedup.cluster_news(canonical, news)
            db.flush()
            if vector is not None:
                db.add(NewsFingerprint(news_id=news.id, vector=vector))
            if telegram and raw_message_ref:
                db.add(TelegramPostEvent(
                    event_type="telegram.post.created",
                    source_id=source.id,
                    news_id=news.id,
                    raw_message_ref=raw_message_ref,
                    payload={
                        "news_id": news.id,
                        "source_id": source.id,
                        "external_message_id": external_id,
                        "raw_message_ref": raw_message_ref,
                        "original_url": url,
                        "published_at": str(published_at),
                    },
                ))
                logger.info(
                    "Published event telegram.post.created news_id=%s source_id=%s raw_message_ref=%s",
                    news.id, source.id, raw_message_ref,
                )
    except IntegrityError:
        existing = _exact_duplicate(db, url, key, telegram_id)
        if existing is None:
            raise
        return DraftResult(analysis, "duplicate", True, existing)
    return DraftResult(analysis, "duplicate" if canonical is not None else "inserted", canonical is not None, news)


def save_draft(db: Session, source: Source, draft: Dict) -> Optional[News]:
    """Persist a parsed draft; only return a new representative visible in the feed."""
    result = _process_draft(db, source, draft, persist=True)
    return result.news if result is not None and not result.duplicate else None


def _telegram_source(
    db: Session, source: Source, limit: int | None, *, persist: bool = True,
) -> tuple[list[dict], dict, list[int]]:
    target = source.telegram_channel_id or source.url
    handle = extract_channel_handle(target)
    known: dict[int, list[int]] = {}
    since_id = 0
    if handle and settings.TELEGRAM_SESSION:
        posts = db.query(News.id, News.external_message_id, News.content_status).filter(
            News.source_id == source.id, News.external_message_id.is_not(None),
        )
        for news_id, external_id, status in posts:
            post_id = telegram_message_id(external_id, handle)
            if post_id is not None:
                since_id = max(since_id, post_id)
                if status != "deleted":
                    known.setdefault(post_id, []).append(news_id)

    now = datetime.utcnow()
    cutoff = source.gap_cutoff_id or 0
    pending = set(source.pending_gap_ids or [])
    if source.gap_started_at is not None and now - source.gap_started_at >= TELEGRAM_GAP_TTL:
        if pending:
            logger.warning(
                "ALERT Telegram sequence gap closed after 24h: source_id=%s missing=%d",
                source.id, len(pending),
            )
        pending.clear()
        cutoff = max([cutoff, *known.keys()]) if known else cutoff
        if persist:
            source.gap_started_at = None
            source.pending_gap_ids = None
            source.gap_cutoff_id = cutoff
    pending.update(_missing_post_ids(set(known), cutoff=cutoff))
    if pending and source.gap_started_at is None:
        if persist:
            source.gap_started_at = now
    if pending and persist:
        source.pending_gap_ids = sorted(pending)
        db.flush()

    options: dict[str, Any] = {
        "use_api": True, "since_id": since_id, "known_post_ids": set(known), "limit": limit,
    }
    if pending:
        options["gap_ids"] = sorted(pending)
    drafts, meta = parse_telegram_detailed(target, **options)

    filled = set(meta.get("filled_gap_ids") or [])
    if filled:
        pending.difference_update(filled)
    all_ids = set(known)
    for draft in drafts:
        post_id = telegram_message_id(draft.get("external_message_id"), handle)
        if post_id is not None:
            all_ids.add(post_id)
    recomputed = set(_missing_post_ids(all_ids, cutoff=cutoff))
    new_gaps = recomputed - pending
    pending.update(recomputed)
    if new_gaps and source.gap_started_at is None:
        logger.warning(
            "Telegram sequence gap detected: source_id=%s missing=%d; closing within 24h",
            source.id, len(pending),
        )
        if persist:
            source.gap_started_at = now
    if pending:
        if persist:
            source.pending_gap_ids = sorted(pending)
            db.flush()
    elif source.gap_started_at is not None:
        if persist:
            source.gap_started_at = None
            source.pending_gap_ids = None
            db.flush()
    if "provider" in meta and not meta.get("error"):
        meta["access_method"] = telegram_access_method()
        meta["pending_gap_count"] = len(pending)

    deleted_posts = meta.get("deleted_post_ids", []) if meta.get("provider") == "mtproto" else []
    deleted_ids = [news_id for post_id in deleted_posts for news_id in known.get(post_id, [])]
    return drafts, meta, deleted_ids


def _mark_deleted(db: Session, source: Source, ids: list[int]) -> int:
    if not ids:
        return 0
    # Batch the lookup to stay within SQLite's SQL parameter limit.
    clusters = set()
    count = 0
    for offset in range(0, len(ids), 300):
        for news in db.query(News).filter(News.source_id == source.id, News.id.in_(ids[offset:offset + 300])):
            if news.deleted:
                continue
            news.content_status = "deleted"
            count += 1
            if news.cluster_id is not None and news.canonical_news_id is None:
                clusters.add(news.cluster_id)
    db.flush()
    for cluster_id in clusters:
        members = db.query(News).filter(
            News.cluster_id == cluster_id, News.content_status == "active",
        ).order_by(News.id).all()
        if members:
            members[0].canonical_news_id = None
            for member in members[1:]:
                member.canonical_news_id = members[0].id
    db.flush()
    return count


def parse_source(
    db: Session, source: Source, allow_telegram: bool = False, *, dry_run: bool = False,
    limit: int | None = None, web_parser: BaseParser | None = None,
) -> Dict[str, Any]:
    """Parses a single registered source."""
    deleted_ids: list[int] = []
    # Bulk runs must stay fast enough for serverless HTTP limits: cap web items
    # per source while Telegram keeps its own explicit limit/backfill logic.
    effective_limit = limit
    if effective_limit is None and source.type != "telegram":
        effective_limit = settings.PARSER_MAX_ITEMS_PER_SOURCE
    if source.type == "telegram" and source.retry_after_at and source.retry_after_at > datetime.utcnow():
        remaining = int((source.retry_after_at - datetime.utcnow()).total_seconds()) + 1
        logger.info("Skipping telegram source %s until FloodWait backoff ends (retry_after=%ds)", source.id, remaining)
        return {
            "source_id": source.id, "source": source.name, "type": source.type, "skipped": True,
            "reason": "Ожидание после FloodWait", "retry_after": remaining,
            "fetched": 0, "created": 0, "duplicates": 0, "items": [],
        }
    if source.type == "telegram":
        if not (allow_telegram or settings.ENABLE_TELEGRAM_PARSING):
            logger.info("Skipping telegram source %s: telegram parsing is disabled", source.name)
            return {
                "source_id": source.id,
                "source": source.name,
                "type": "telegram",
                "skipped": True,
                "reason": "Парсинг Telegram отключён (включите в настройках или запустите отдельно)",
                "fetched": 0,
                "created": 0,
                "duplicates": 0,
                "items": [],
            }
        drafts, meta, deleted_ids = _telegram_source(db, source, limit, persist=not dry_run)
    elif web_parser is not None:
        drafts, meta = web_parser.parse(source.url, source_id=source.id, limit=effective_limit), {}
    else:
        drafts, meta = parse_web_source_detailed(source.url, source.type)
    if meta.get("error"):
        if source.type == "telegram" and meta.get("retry_after"):
            retry_after = max(1, int(meta["retry_after"]))
            if not dry_run:
                source.retry_after_at = datetime.utcnow() + timedelta(seconds=retry_after)
                db.flush()
            logger.warning(
                "Telegram FloodWait backoff: source_id=%s retry_after=%ds", source.id, retry_after,
            )
            return {"source_id": source.id, "source": source.name, "type": source.type,
                    "error": meta["error"], "retry_after": retry_after,
                    "fetched": 0, "created": 0, "duplicates": 0, "items": []}
        if source.type == "telegram" and meta.get("auth_error"):
            count = (source.auth_error_count or 0) + 1
            if not dry_run:
                source.auth_error_count = count
                if count >= TELEGRAM_AUTH_ERROR_LIMIT:
                    source.status = "suspended"
                    logger.error(
                        "ALERT telegram source suspended after %d authorization errors: source_id=%s",
                        count, source.id,
                    )
                else:
                    logger.warning(
                        "Telegram authorization error %d/%d: source_id=%s",
                        count, TELEGRAM_AUTH_ERROR_LIMIT, source.id,
                    )
                db.flush()
            return {"source_id": source.id, "source": source.name, "type": source.type,
                    "error": meta["error"], "auth_error": True, "auth_error_count": count,
                    "suspended": count >= TELEGRAM_AUTH_ERROR_LIMIT,
                    "fetched": 0, "created": 0, "duplicates": 0, "items": []}
        # Keep web sources eligible for the next poll after a transient fetch error
        # (timeout, 5xx, temporary block) instead of silently excluding them forever.
        return {"source_id": source.id, "source": source.name, "type": source.type,
                "error": meta["error"], "fetched": 0, "created": 0, "duplicates": 0, "items": []}
    if effective_limit and effective_limit > 0:
        drafts = drafts[:effective_limit]

    deleted = len(deleted_ids) if dry_run else _mark_deleted(db, source, deleted_ids)
    created = 0
    duplicates = 0
    saved_items = []
    seen: set[str | None] = set()
    enrich_limit = settings.PARSER_ENRICH_LIMIT if source.type != "telegram" else 0

    for index, draft in enumerate(drafts):
        # Full-page enrichment does extra HTTP requests; only spend that budget on
        # the first few items so one slow site cannot block the whole run.
        allow_enrich = not dry_run and source.type != "telegram" and index < enrich_limit
        result = _process_draft(db, source, draft, persist=not dry_run, enrich=allow_enrich)
        if result is None:
            continue
        if result.duplicate:
            duplicates += 1
            continue
        if dry_run:
            key = dedup.url_key(draft["original_url"])
            if key in seen:
                duplicates += 1
                continue
            seen.add(key)
        created += 1
        if result.news is not None:
            saved = result.news
            saved_items.append({
                "id": saved.id,
                "title": saved.title,
                "category": saved.category.name if saved.category else "Другое",
                "url": saved.original_url,
                "published_at": str(saved.published_at),
            })

    if not dry_run:
        source.last_parsed_at = datetime.utcnow()
        if source.status != "suspended":
            source.status = "active"
        source.auth_error_count = 0
        source.retry_after_at = None
        db.flush()

    return {
        "source_id": source.id,
        "source": source.name,
        "type": source.type,
        "fetched": len(drafts),
        "created": created,
        "duplicates": duplicates,
        "deleted": deleted,
        "items": saved_items,
        "pending_gap_count": meta.get("pending_gap_count", 0) if source.type == "telegram" else 0,
    }


def _savepoint(session):
    # SQLite legacy transaction mode otherwise releases the first SAVEPOINT as a commit.
    connection = session.connection()
    if connection.dialect.name == "sqlite" and not connection.connection.driver_connection.in_transaction:
        connection.exec_driver_sql("BEGIN")
    return session.begin_nested()


def _parse_isolated(session, source, allow_telegram, **options):
    try:
        with _savepoint(session):
            return parse_source(session, source, allow_telegram=allow_telegram, **options)
    except (DatabaseUnavailable, SQLAlchemyError):
        raise
    except Exception as exc:
        # Transient exceptions should not mark a source as permanently broken.
        return {"source_id": source.id, "source": source.name, "error": str(exc)}


def parse_source_by_id(source_id: int, db: Optional[Session] = None, allow_telegram: bool = False) -> Dict:
    owns_session = db is None
    session = db or SessionLocal()
    try:
        source = session.query(Source).filter(Source.id == source_id).first()
        if not source:
            return {"error": "Источник не найден", "source_id": source_id}
        result = _parse_isolated(session, source, allow_telegram)
        session.commit()
        return result
    finally:
        if owns_session:
            session.close()


def parse_all_active(db: Optional[Session] = None, include_telegram: Optional[bool] = None) -> Dict:
    """Parses all active sources, honoring the include_telegram toggle."""
    should_include_telegram = (
        include_telegram if include_telegram is not None else settings.ENABLE_TELEGRAM_PARSING
    )

    owns_session = db is None
    session = db or SessionLocal()
    try:
        query = session.query(Source).filter(Source.status.in_(("active", "error")))
        if not should_include_telegram:
            query = query.filter(Source.type != "telegram")

        sources = query.all()
        results = []
        skipped_count = 0

        if not should_include_telegram:
            skipped_tg = session.query(Source).filter(
                Source.status.in_(("active", "error")), Source.type == "telegram"
            ).count()
            skipped_count = skipped_tg

        for source in sources:
            results.append(_parse_isolated(session, source, should_include_telegram))
        session.commit()

        return {
            "sources_processed": len(results),
            "sources_skipped_telegram": skipped_count,
            "created": sum(item.get("created", 0) for item in results),
            "duplicates": sum(item.get("duplicates", 0) for item in results),
            "deleted": sum(item.get("deleted", 0) for item in results),
            "results": results,
        }
    finally:
        if owns_session:
            session.close()


def parse_all_telegram(db: Optional[Session] = None, *, dry_run: bool = False, limit: int | None = None) -> Dict:
    """Parses ONLY active Telegram sources independently."""
    owns_session = db is None
    session = db or SessionLocal()
    try:
        sources = session.query(Source).filter(
            Source.status.in_(("active", "error")), Source.type == "telegram"
        ).all()
        results = []
        for source in sources:
            results.append(_parse_isolated(session, source, True, dry_run=dry_run, limit=limit))
        if not dry_run:
            session.commit()

        return {
            "sources_processed": len(results),
            "created": sum(item.get("created", 0) for item in results),
            "duplicates": sum(item.get("duplicates", 0) for item in results),
            "deleted": sum(item.get("deleted", 0) for item in results),
            "results": results,
        }
    finally:
        if owns_session:
            session.close()


def test_parse_url(
    url: str,
    source_type: str = "auto",
    save_to_db: bool = False,
    source_id: Optional[int] = None,
    db: Optional[Session] = None,
) -> Dict[str, Any]:
    """Comprehensive test function for any URL or TG channel.

    Can run in dry-run mode (save_to_db=False) or insertion mode (save_to_db=True).
    Logs each diagnostic step.
    """
    logs: List[str] = []
    owns_session = db is None
    session = db or SessionLocal()

    clean_url = url.strip()
    logs.append(f"INIT: Начало тестирования парсинга для: {clean_url}")

    try:
        # Determine source
        source: Optional[Source] = None
        if source_id:
            source = session.query(Source).filter(Source.id == source_id).first()
            if source:
                logs.append(f"SOURCE: Использован зарегистрированный источник #{source.id} «{source.name}» ({source.type})")

        # Determine type
        detected_type = source_type
        handle = extract_channel_handle(clean_url)
        if handle or source_type == "telegram":
            detected_type = "telegram"
        elif detected_type == "auto" or (detected_type == "rss" and "rss" not in clean_url.lower() and "xml" not in clean_url.lower() and "feed" not in clean_url.lower()):
            detected_type = "web"
        logs.append(f"DETECT: Выбранный тип источника: {detected_type}")

        drafts: List[Dict] = []
        meta_info: Dict[str, Any] = {}

        if detected_type == "telegram":
            logs.append("FETCH: Запрос публичного предпросмотра Telegram канала...")
            drafts, meta_info = parse_telegram_detailed(clean_url)
            if meta_info.get("error"):
                logs.append(f"ERR: {meta_info['error']}")
                return {
                    "success": False,
                    "error": meta_info["error"],
                    "url": clean_url,
                    "detected_type": "telegram",
                    "fetched_count": 0,
                    "created_count": 0,
                    "duplicate_count": 0,
                    "logs": logs,
                    "items": [],
                }
            logs.append(f"SUCCESS: Успешно получено {len(drafts)} сообщений из канала @{meta_info.get('handle')}")
        else:
            logs.append(f"FETCH: Запрос к веб-ресурсу {clean_url}...")
            try:
                ensure_public_url(clean_url)
            except UnsafeUrl as error:
                error_msg = f"URL запрещён: {error}"
                logs.append(f"ERR: {error_msg}")
                return {
                    "success": False,
                    "error": error_msg,
                    "url": clean_url,
                    "detected_type": detected_type,
                    "fetched_count": 0,
                    "created_count": 0,
                    "duplicate_count": 0,
                    "logs": logs,
                    "items": [],
                }
            drafts, meta_info = parse_web_source_detailed(clean_url, detected_type)
            if meta_info.get("error"):
                logs.append(f"ERR: {meta_info['error']}")
                return {
                    "success": False,
                    "error": meta_info["error"],
                    "url": clean_url,
                    "detected_type": detected_type,
                    "fetched_count": 0,
                    "created_count": 0,
                    "duplicate_count": 0,
                    "logs": logs,
                    "items": [],
                }
            logs.append(
                f"SUCCESS: Формат: {meta_info.get('detected_format', 'web')}, получено {len(drafts)} материалов"
            )

        # Match or create target source for persistence
        if save_to_db and source and detected_type == "telegram" and (
            source.type != "telegram" or extract_channel_handle(source.telegram_channel_id or source.url) != handle
        ):
            raise ValueError("Выбранный источник не соответствует Telegram-каналу")
        if save_to_db and not source:
            source_url = f"https://t.me/{handle}" if detected_type == "telegram" else clean_url
            query = session.query(Source)
            if detected_type == "telegram":
                query = query.filter(Source.type == "telegram").filter(
                    (Source.url.in_([clean_url, source_url]))
                    | func.lower(Source.telegram_channel_id).in_([handle, f"@{handle}"])
                )
            else:
                query = query.filter(Source.url == source_url)
            source = query.first()
            if not source:
                s_name = (
                    meta_info.get("channel_title")
                    or meta_info.get("handle")
                    or clean_url.replace("https://", "").replace("http://", "").split("/")[0]
                )
                source = Source(
                    type=detected_type,
                    url=source_url,
                    name=s_name[:255] or "Тестовый источник",
                    telegram_channel_id=handle if detected_type == "telegram" else None,
                    parse_frequency=60,
                    status="active",
                    legal_consent_flag=True,
                    access_method=telegram_access_method() if detected_type == "telegram" else "scraper",
                )
                session.add(source)
                session.flush()
                logs.append(f"DB: Создана запись источника #{source.id} «{source.name}»")

        # Process drafts: run ML analysis, check duplicates, optionally persist
        logs.append("ML: Запуск эвристического анализа классификации (категории, теги, кликбейт, регион)...")
        processed_items: List[Dict[str, Any]] = []
        created_count = 0
        duplicate_count = 0

        for i, draft in enumerate(drafts):
            result = _process_draft(
                session, source, draft, persist=save_to_db and source is not None,
                preview=True, enrich=i < 5 or save_to_db,
            )
            if result is None:
                continue
            duplicate_count += int(result.duplicate)
            created_count += int(result.status == "inserted")
            ml_res = result.analysis

            processed_items.append({
                "title": draft["title"],
                "content": draft.get("content"),
                "snippet": draft.get("snippet", ""),
                "image_url": draft.get("image_url"),
                "original_url": draft["original_url"],
                "published_at": str(draft.get("published_at", "")),
                "category": ml_res["category"],
                "region": ml_res["region"],
                "language": ml_res["language"],
                "tags": ml_res["tags"],
                "clickbait_score": ml_res["clickbait_score"],
                "is_explicit": ml_res["is_explicit"],
                "status": result.status,
                "saved_news_id": result.news.id if result.news is not None else None,
                "is_duplicate": result.duplicate,
                "raw_message_ref": result.news.raw_message_ref if result.news is not None else None,
                "telegram_metadata": draft.get("telegram_metadata"),
            })

        if save_to_db and source:
            source.last_parsed_at = datetime.utcnow()
            session.commit()
            logs.append(f"DB: Сохранено новых новостей в базу: {created_count}, обнаружено дубликатов: {duplicate_count}")
        else:
            logs.append(f"DRY-RUN: Анализ завершён без записи в БД (найдено {len(drafts)}, из них уже в БД: {duplicate_count})")

        return {
            "success": True,
            "url": clean_url,
            "detected_type": detected_type,
            "meta": meta_info,
            "fetched_count": len(drafts),
            "created_count": created_count,
            "duplicate_count": duplicate_count,
            "logs": logs,
            "items": processed_items,
        }

    except (DatabaseUnavailable, SQLAlchemyError):
        session.rollback()
        raise
    except Exception as exc:
        logger.exception("Error during test_parse_url: %s", exc)
        session.rollback()
        logs.append(f"CRITICAL ERROR: {exc}")
        return {
            "success": False,
            "error": str(exc),
            "url": clean_url,
            "detected_type": source_type,
            "fetched_count": 0,
            "created_count": 0,
            "duplicate_count": 0,
            "logs": logs,
            "items": [],
        }
    finally:
        if owns_session:
            session.close()
