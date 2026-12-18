"""Normalisation, deduplication, ML analysis and persistence of parsed content."""
import hashlib
import logging
import re
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from backend.app.config import settings
from backend.db.database import SessionLocal
from backend.db.models import Category, Language, News, Region, Source, Tag
from backend.ml_models.service import analyze, find_duplicate_candidate
from backend.parsers import url_guard
from backend.parsers.telegram_parser import extract_channel_handle, parse_telegram_detailed
from backend.parsers.web_parser import enrich_draft_if_needed, parse_web_source_detailed

logger = logging.getLogger("pulsenews.runner")


def content_hash(title: str, content: str) -> str:
    normalized = re.sub(r"\s+", " ", f"{title} {content[:300]}".lower()).strip()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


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


def save_draft(db: Session, source: Source, draft: Dict) -> Optional[News]:
    """Persists a parsed draft to DB with ML classification and deduplication."""
    title = (draft.get("title") or "").strip()
    url = (draft.get("original_url") or "").strip()
    if not title or not url:
        return None

    # Auto-enrich: if content is empty or short stub (e.g. from an RSS feed like Lenta.ru),
    # fetch the real article page to extract the full body text and images.
    draft = enrich_draft_if_needed(draft)
    content = (draft.get("content") or "").strip()
    digest = content_hash(title, content)

    # Check for existing duplicate by content_hash or original_url
    existing = db.query(News).filter(
        (News.content_hash == digest) | (News.original_url == url)
    ).first()
    if existing:
        # If existing record has incomplete/stub content, but we now have full content, update it
        if content and (not existing.content or len(existing.content) < len(content) - 100):
            existing.content = content
            if not existing.snippet or existing.snippet == existing.title:
                existing.snippet = draft.get("snippet") or content[:500]
            if not existing.image_url and draft.get("image_url"):
                existing.image_url = draft.get("image_url")
            existing.content_hash = digest
            db.flush()
        return None

    raw_date_val = str(draft.get("published_at")) if draft.get("published_at") else None
    analysis = analyze(title, content, raw_date=raw_date_val)
    language = db.query(Language).filter(Language.code == analysis["language"]).first()
    category = _get_or_create_category(db, analysis["category"])
    region = _get_or_create_region(db, analysis["region"])

    # ML Near-Duplicate Detection & Auto-Clustering
    canonical_id: Optional[int] = None
    cluster_id: Optional[int] = None

    if getattr(settings, "ML_DEDUP_ENABLED", True):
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
        content_hash=digest,
        published_at=analysis.get("published_at") or draft.get("published_at") or datetime.utcnow(),
        language_code=language.code if language else analysis["language"],
        is_explicit=analysis["is_explicit"],
        clickbait_score=analysis["clickbait_score"],
        external_message_id=draft.get("external_message_id"),
        quality_score=source.source_quality_score,
        canonical_news_id=canonical_id,
        cluster_id=cluster_id,
    )
    news.tags = [_get_or_create_tag(db, tag_name) for tag_name in analysis["tags"][:5]]

    db.add(news)
    db.flush()
    return news


def parse_source(db: Session, source: Source, allow_telegram: bool = False) -> Dict[str, Any]:
    """Parses a single registered source."""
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
        drafts, meta = parse_telegram_detailed(source.telegram_channel_id or source.url)
        if meta.get("error"):
            source.status = "error"
            db.commit()
            return {
                "source_id": source.id,
                "source": source.name,
                "type": "telegram",
                "error": meta["error"],
                "fetched": 0,
                "created": 0,
                "duplicates": 0,
                "items": [],
            }
    else:
        drafts, meta = parse_web_source_detailed(source.url, source.type)
        if meta.get("error"):
            source.status = "error"
            db.commit()
            return {
                "source_id": source.id,
                "source": source.name,
                "type": source.type,
                "error": meta["error"],
                "fetched": 0,
                "created": 0,
                "duplicates": 0,
                "items": [],
            }

    created = 0
    duplicates = 0
    saved_items = []

    for draft in drafts:
        digest = content_hash(draft.get("title", ""), draft.get("content", ""))
        url = draft.get("original_url", "")
        existing = db.query(News).filter(
            (News.content_hash == digest) | (News.original_url == url)
        ).first()

        if existing:
            duplicates += 1
            continue

        saved = save_draft(db, source, draft)
        if saved:
            created += 1
            saved_items.append({
                "id": saved.id,
                "title": saved.title,
                "category": saved.category.name if saved.category else "Другое",
                "url": saved.original_url,
                "published_at": str(saved.published_at),
            })

    source.last_parsed_at = datetime.utcnow()
    source.status = "active"
    db.commit()

    return {
        "source_id": source.id,
        "source": source.name,
        "type": source.type,
        "fetched": len(drafts),
        "created": created,
        "duplicates": duplicates,
        "items": saved_items,
    }


def parse_source_by_id(source_id: int, db: Optional[Session] = None, allow_telegram: bool = False) -> Dict:
    owns_session = db is None
    session = db or SessionLocal()
    try:
        source = session.query(Source).filter(Source.id == source_id).first()
        if not source:
            return {"error": "Источник не найден", "source_id": source_id}
        try:
            return parse_source(session, source, allow_telegram=allow_telegram)
        except Exception as exc:
            session.rollback()
            source.status = "error"
            session.commit()
            return {"source_id": source_id, "source": source.name, "error": str(exc)}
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
        query = session.query(Source).filter(Source.status == "active")
        if not should_include_telegram:
            query = query.filter(Source.type != "telegram")

        sources = query.all()
        results = []
        skipped_count = 0

        if not should_include_telegram:
            skipped_tg = session.query(Source).filter(
                Source.status == "active", Source.type == "telegram"
            ).count()
            skipped_count = skipped_tg

        for source in sources:
            try:
                results.append(parse_source(session, source, allow_telegram=should_include_telegram))
            except Exception as exc:
                session.rollback()
                source.status = "error"
                session.commit()
                results.append({"source_id": source.id, "source": source.name, "error": str(exc)})

        return {
            "sources_processed": len(results),
            "sources_skipped_telegram": skipped_count,
            "created": sum(item.get("created", 0) for item in results),
            "duplicates": sum(item.get("duplicates", 0) for item in results),
            "results": results,
        }
    finally:
        if owns_session:
            session.close()


def parse_all_telegram(db: Optional[Session] = None) -> Dict:
    """Parses ONLY active Telegram sources independently."""
    owns_session = db is None
    session = db or SessionLocal()
    try:
        sources = session.query(Source).filter(
            Source.status == "active", Source.type == "telegram"
        ).all()
        results = []
        for source in sources:
            try:
                results.append(parse_source(session, source, allow_telegram=True))
            except Exception as exc:
                session.rollback()
                source.status = "error"
                session.commit()
                results.append({"source_id": source.id, "source": source.name, "error": str(exc)})

        return {
            "sources_processed": len(results),
            "created": sum(item.get("created", 0) for item in results),
            "duplicates": sum(item.get("duplicates", 0) for item in results),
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
        if "t.me" in clean_url or clean_url.startswith("@") or (not clean_url.startswith("http") and "/" not in clean_url):
            detected_type = "telegram"
        elif detected_type == "auto" or (detected_type == "rss" and "rss" not in clean_url.lower() and "xml" not in clean_url.lower() and "feed" not in clean_url.lower()):
            detected_type = "web"
        logs.append(f"DETECT: Выбранный тип источника: {detected_type}")

        if detected_type != "telegram":
            try:
                clean_url = url_guard.validate_outbound_url(clean_url)
            except url_guard.UnsafeURLError as exc:
                error_msg = f"URL запрещён: {exc}"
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

        drafts: List[Dict] = []
        meta_info: Dict[str, Any] = {}

        if detected_type == "telegram":
            logs.append(f"FETCH: Запрос публичного предпросмотра Telegram канала...")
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
        if save_to_db and not source:
            # Check if source already exists by URL
            source = session.query(Source).filter(
                (Source.url == clean_url) | (Source.telegram_channel_id == clean_url)
            ).first()
            if not source:
                s_name = (
                    meta_info.get("channel_title")
                    or meta_info.get("handle")
                    or clean_url.replace("https://", "").replace("http://", "").split("/")[0]
                )
                source = Source(
                    type=detected_type,
                    url=clean_url if clean_url.startswith("http") else f"https://t.me/{extract_channel_handle(clean_url)}",
                    name=s_name[:255] or "Тестовый источник",
                    telegram_channel_id=extract_channel_handle(clean_url) if detected_type == "telegram" else None,
                    parse_frequency=60,
                    status="active",
                    legal_consent_flag=True,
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
            orig_url = draft.get("original_url", "")

            # Check DB duplicate by URL first before any network enrichment
            existing_by_url = session.query(News).filter(News.original_url == orig_url).first() if orig_url else None
            is_duplicate = existing_by_url is not None
            saved_id: Optional[int] = existing_by_url.id if existing_by_url else None

            # Only enrich if:
            # - New item (not duplicate), OR
            # - Existing item has truncated content (< 300 chars) while draft can be enriched, OR
            # - Explicitly testing single URL (drafts has 1 item)
            should_enrich = (
                (not is_duplicate and (i < 5 or save_to_db))
                or (len(drafts) == 1)
                or (existing_by_url is not None and (not existing_by_url.content or len(existing_by_url.content) < 300))
            )
            if should_enrich:
                enrich_draft_if_needed(draft)

            t = draft.get("title", "")
            c = draft.get("content", "")
            digest = content_hash(t, c)

            # Re-check hash duplicate if content changed
            if not is_duplicate:
                db_item = session.query(News).filter(News.content_hash == digest).first()
                if db_item:
                    is_duplicate = True
                    saved_id = db_item.id

            # ML analysis
            raw_date_val = str(draft.get("published_at")) if draft.get("published_at") else None
            ml_res = analyze(t, c, raw_date=raw_date_val)

            if is_duplicate:
                duplicate_count += 1
                status_label = "duplicate"
                # If existing DB record has truncated content and we now have full content, update DB if save_to_db
                if existing_by_url and c and (not existing_by_url.content or len(existing_by_url.content) < len(c) - 100):
                    if save_to_db:
                        existing_by_url.content = c
                        if not existing_by_url.snippet or existing_by_url.snippet == existing_by_url.title:
                            existing_by_url.snippet = draft.get("snippet") or c[:500]
                        if not existing_by_url.image_url and draft.get("image_url"):
                            existing_by_url.image_url = draft.get("image_url")
                        existing_by_url.content_hash = digest
                        session.commit()
                        status_label = "updated"
                        logs.append(f"DB: Обновлён полный текст статьи #{existing_by_url.id} ({len(c)} симв.)")
            else:
                if save_to_db and source:
                    saved = save_draft(session, source, draft)
                    if saved:
                        created_count += 1
                        saved_id = saved.id
                        status_label = "inserted"
                        if saved.canonical_news_id:
                            logs.append(f"ML-DEDUP: Материал объединён в сюжет #{saved.cluster_id} (дубликат канонической статьи #{saved.canonical_news_id})")
                    else:
                        status_label = "duplicate"
                        duplicate_count += 1
                else:
                    status_label = "preview"

            processed_items.append({
                "title": t,
                "content": c,
                "snippet": draft.get("snippet", ""),
                "image_url": draft.get("image_url"),
                "original_url": orig_url,
                "published_at": str(draft.get("published_at", "")),
                "category": ml_res["category"],
                "region": ml_res["region"],
                "language": ml_res["language"],
                "tags": ml_res["tags"],
                "clickbait_score": ml_res["clickbait_score"],
                "is_explicit": ml_res["is_explicit"],
                "status": status_label,
                "saved_news_id": saved_id,
                "is_duplicate": is_duplicate,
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
