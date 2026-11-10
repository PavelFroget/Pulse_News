"""Normalisation, deduplication and persistence of parsed content."""
import hashlib
import re
from datetime import datetime
from typing import Dict, Optional

from sqlalchemy.orm import Session

from backend.db.database import SessionLocal
from backend.db.models import Category, Language, News, Region, Source, Tag
from backend.ml_models.service import analyze
from backend.parsers.telegram_parser import parse_telegram_channel
from backend.parsers.web_parser import parse_web_source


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
    title = (draft.get("title") or "").strip()
    url = (draft.get("original_url") or "").strip()
    if not title or not url:
        return None

    content = (draft.get("content") or "").strip()
    digest = content_hash(title, content)
    if db.query(News).filter(News.content_hash == digest).first():
        return None

    raw_date_val = str(draft.get("published_at")) if draft.get("published_at") else None
    analysis = analyze(title, content, raw_date=raw_date_val)
    language = db.query(Language).filter(Language.code == analysis["language"]).first()
    category = _get_or_create_category(db, analysis["category"])
    region = _get_or_create_region(db, analysis["region"])

    news = News(
        source_id=source.id,
        category_id=category.id,
        region_id=region.id if region else None,
        title=title[:500],
        content=content or None,
        snippet=(draft.get("snippet") or content or title)[:500],
        original_url=url,
        content_hash=digest,
        published_at=analysis.get("published_at") or draft.get("published_at") or datetime.utcnow(),
        language_code=language.code if language else analysis["language"],
        is_explicit=analysis["is_explicit"],
        clickbait_score=analysis["clickbait_score"],
        external_message_id=draft.get("external_message_id"),
        quality_score=source.source_quality_score,
    )
    news.tags = [_get_or_create_tag(db, tag_name) for tag_name in analysis["tags"][:5]]

    db.add(news)
    db.flush()
    return news


def parse_source(db: Session, source: Source) -> Dict:
    if source.type == "telegram":
        drafts = parse_telegram_channel(source.telegram_channel_id or source.url)
    else:
        drafts = parse_web_source(source.url, source.type)

    created = 0
    duplicates = 0
    for draft in drafts:
        existing = db.query(News).filter(
            News.content_hash == content_hash(draft.get("title", ""), draft.get("content", ""))
        ).first()
        if existing:
            duplicates += 1
            continue
        if save_draft(db, source, draft):
            created += 1

    source.last_parsed_at = datetime.utcnow()
    source.status = "active"
    db.commit()
    return {
        "source_id": source.id,
        "source": source.name,
        "fetched": len(drafts),
        "created": created,
        "duplicates": duplicates,
    }


def parse_source_by_id(source_id: int, db: Optional[Session] = None) -> Dict:
    owns_session = db is None
    session = db or SessionLocal()
    try:
        source = session.query(Source).filter(Source.id == source_id).first()
        if not source:
            return {"error": "Источник не найден", "source_id": source_id}
        try:
            return parse_source(session, source)
        except Exception as exc:  # pragma: no cover - network dependent
            session.rollback()
            source.status = "error"
            session.commit()
            return {"source_id": source_id, "source": source.name, "error": str(exc)}
    finally:
        if owns_session:
            session.close()


def parse_all_active(db: Optional[Session] = None) -> Dict:
    owns_session = db is None
    session = db or SessionLocal()
    try:
        sources = session.query(Source).filter(Source.status == "active").all()
        results = []
        for source in sources:
            try:
                results.append(parse_source(session, source))
            except Exception as exc:  # pragma: no cover
                session.rollback()
                source.status = "error"
                session.commit()
                results.append({"source_id": source.id, "source": source.name, "error": str(exc)})
        return {
            "sources_processed": len(results),
            "created": sum(item.get("created", 0) for item in results),
            "results": results,
        }
    finally:
        if owns_session:
            session.close()