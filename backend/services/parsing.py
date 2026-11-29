"""Orchestrator and CLI runner for news parsing (RSS, HTML, API, Telegram).

DoD Requirements:
- backend/services/parsing.py::run_parsing — orchestrator function.
- CLI execution via: python -m backend.services.parsing [options]
- Config parsing from info/Источники_для_парсинга.md
- Rate limiting, User-Agent, retries with backoff
- Deduplication by URL / content_hash
- ML classification, tagging, region/language persistence
- Error isolation: broken sources do not crash the run.
"""
import argparse
import logging
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.config import settings
from backend.db.database import SessionLocal, init_db
from backend.db.session import DatabaseUnavailable
from backend.db.models import Category, Language, News, Region, Source, Tag
from backend.ml_models.service import analyze
from backend.parsers.base import get_parser_for_source
from backend.parsers.runner import content_hash, save_draft

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("pulsenews.services.parsing")

DEFAULT_SOURCES_MD_PATH = (
    Path(__file__).resolve().parent.parent / "parsers" / "Источники_для_парсинга.md"
)


def load_sources_from_markdown(file_path: Optional[Path | str] = None) -> List[Dict[str, Any]]:
    """Parses markdown tables in info/Источники_для_парсинга.md into source dictionaries."""
    target_path = Path(file_path) if file_path else DEFAULT_SOURCES_MD_PATH
    if not target_path.exists():
        logger.warning("Sources markdown file not found at: %s", target_path)
        return []

    sources: List[Dict[str, Any]] = []
    content = target_path.read_text(encoding="utf-8")

    # Regular expression to match markdown table rows
    # Expected columns: | Name | URL | Type | Format | Category | Region | Language | Interval | Quality |
    for line in content.splitlines():
        line = line.strip()
        if not line.startswith("|") or "---" in line or "Quality Score" in line or "Интервал" in line:
            continue

        parts = [p.strip() for p in line.strip("|").split("|")]
        if len(parts) >= 6:
            name_raw = parts[0].replace("**", "").strip()
            url_raw = re.sub(r"[`'\"()]", "", parts[1]).strip()
            type_raw = parts[2].lower().strip()
            category_raw = parts[4].strip() if len(parts) > 4 else "Общество"
            region_raw = parts[5].strip() if len(parts) > 5 else "Мир"
            lang_raw = parts[6].strip() if len(parts) > 6 else "ru"
            freq_raw = 30
            if len(parts) > 7:
                try:
                    freq_raw = int(re.sub(r"\D", "", parts[7])) or 30
                except ValueError:
                    freq_raw = 30
            quality_raw = 0.85
            if len(parts) > 8:
                try:
                    quality_raw = float(parts[8].strip())
                except ValueError:
                    quality_raw = 0.85

            if url_raw.startswith("http") or url_raw.startswith("@"):
                sources.append({
                    "name": name_raw,
                    "url": url_raw,
                    "type": type_raw,
                    "category": category_raw,
                    "region": region_raw,
                    "language": lang_raw,
                    "parse_frequency": freq_raw,
                    "source_quality_score": quality_raw,
                })

    logger.info("Loaded %d sources from markdown config (%s)", len(sources), target_path)
    return sources


def sync_markdown_sources_to_db(db: Session, file_path: Optional[Path | str] = None) -> int:
    """Syncs sources defined in markdown config into the database if not present."""
    md_sources = load_sources_from_markdown(file_path)
    added_count = 0

    for s_data in md_sources:
        url = s_data["url"]
        existing = db.query(Source).filter((Source.url == url) | (Source.name == s_data["name"])).first()
        if not existing:
            new_source = Source(
                name=s_data["name"][:255],
                url=url,
                type=s_data["type"],
                parse_frequency=s_data["parse_frequency"],
                source_quality_score=s_data["source_quality_score"],
                geo_scope=s_data["region"],
                status="active",
                legal_consent_flag=True,
                telegram_channel_id=url.rsplit("/", 1)[-1] if s_data["type"] == "telegram" else None,
            )
            db.add(new_source)
            added_count += 1

    if added_count > 0:
        db.commit()
        logger.info("Synced %d new sources from markdown into database", added_count)
    return added_count


def run_parsing(
    db: Optional[Session] = None,
    source_id: Optional[int] = None,
    sources_file: Optional[Path | str] = None,
    include_telegram: Optional[bool] = None,
    dry_run: bool = False,
    limit_per_source: Optional[int] = None,
) -> Dict[str, Any]:
    """Orchestrator for news ingestion.

    1. Gathers active sources (filtered by ID / telegram toggle).
    2. Runs dedicated BaseParser instance for each source with rate limiting, User-Agent & retry.
    3. Handles deduplication (by URL and SHA-256 content_hash).
    4. Applies ML classification (category, region, language, tags, clickbait).
    5. Persists news records to DB with error isolation (failure of 1 source does not abort the run).
    """
    owns_session = db is None
    session = db or SessionLocal()

    allow_telegram = (
        include_telegram
        if include_telegram is not None
        else settings.ENABLE_TELEGRAM_PARSING
    )

    try:
        # 1. Optionally sync sources from markdown config if DB has fewer sources
        if sources_file or session.query(Source).count() < 10:
            sync_markdown_sources_to_db(session, sources_file)

        # 2. Select sources to process
        query = session.query(Source).filter(Source.status == "active")
        if source_id:
            query = query.filter(Source.id == source_id)
        elif not allow_telegram:
            query = query.filter(Source.type != "telegram")

        sources = query.order_by(Source.id).all()
        logger.info(
            "Starting run_parsing: %d sources to process (telegram=%s, dry_run=%s)",
            len(sources),
            allow_telegram,
            dry_run,
        )

        results: List[Dict[str, Any]] = []
        total_created = 0
        total_duplicates = 0
        total_errors = 0

        for source in sources:
            source_res = {
                "source_id": source.id,
                "source": source.name,
                "type": source.type,
                "url": source.url,
                "fetched": 0,
                "created": 0,
                "duplicates": 0,
                "error": None,
            }

            try:
                # 3. Choose dedicated BaseParser implementation
                parser = get_parser_for_source(source.type, source.url)
                logger.info(
                    "Parsing source #%d «%s» using %s (%s)...",
                    source.id,
                    source.name,
                    parser.__class__.__name__,
                    source.url,
                )

                target_url = source.url
                if source.type == "telegram" and source.telegram_channel_id:
                    target_url = f"https://t.me/s/{source.telegram_channel_id.lstrip('@')}"

                parsed_items = parser.parse(
                    target_url, source_id=source.id, limit=limit_per_source
                )
                source_res["fetched"] = len(parsed_items)

                if limit_per_source and limit_per_source > 0:
                    parsed_items = parsed_items[:limit_per_source]

                # 4. Deduplicate and persist
                created_for_source = 0
                dup_for_source = 0

                for draft in parsed_items:
                    url = draft.get("original_url") or draft.get("source_url") or ""
                    title = draft.get("title") or ""
                    content = draft.get("content") or ""
                    if not title or not url:
                        continue

                    digest = content_hash(title, content)
                    existing = session.query(News).filter(
                        (News.original_url == url) | (News.content_hash == digest)
                    ).first()

                    if existing:
                        dup_for_source += 1
                        # If existing record has short stub, update it with full text
                        if content and (not existing.content or len(existing.content) < len(content) - 100):
                            if not dry_run:
                                existing.content = content
                                if not existing.image_url and draft.get("image_url"):
                                    existing.image_url = draft.get("image_url")
                                existing.content_hash = digest
                                session.flush()
                        continue

                    if dry_run:
                        created_for_source += 1
                        continue

                    # Persist using ML analysis
                    saved = save_draft(session, source, draft)
                    if saved:
                        created_for_source += 1
                    else:
                        dup_for_source += 1

                source.last_parsed_at = datetime.utcnow()
                source.status = "active"
                if not dry_run:
                    session.commit()

                source_res["created"] = created_for_source
                source_res["duplicates"] = dup_for_source
                total_created += created_for_source
                total_duplicates += dup_for_source

                logger.info(
                    "Source #%d «%s» completed: fetched=%d, created=+%d, duplicates=%d",
                    source.id,
                    source.name,
                    source_res["fetched"],
                    created_for_source,
                    dup_for_source,
                )

            except (DatabaseUnavailable, SQLAlchemyError):
                session.rollback()
                raise
            except Exception as exc:
                # 5. Error isolation: log error and continue with next source
                session.rollback()
                source.status = "error"
                session.commit()
                total_errors += 1
                source_res["error"] = str(exc)
                logger.error(
                    "Source #%d «%s» failed (isolated error): %s",
                    source.id,
                    source.name,
                    exc,
                    exc_info=True,
                )

            results.append(source_res)

        return {
            "success": True,
            "sources_processed": len(sources),
            "created": total_created,
            "duplicates": total_duplicates,
            "errors": total_errors,
            "results": results,
            "dry_run": dry_run,
        }

    finally:
        if owns_session:
            session.close()


def main():
    """CLI Entry point: python -m backend.services.parsing [options]."""
    parser = argparse.ArgumentParser(
        description="PulseNews Parser Runner & Orchestrator CLI",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "--sources-file",
        type=str,
        default=str(DEFAULT_SOURCES_MD_PATH),
        help="Path to markdown sources configuration file",
    )
    parser.add_argument(
        "--source-id",
        type=int,
        default=None,
        help="Parse only a specific source ID",
    )
    parser.add_argument(
        "--url",
        type=str,
        default=None,
        help="Test parsing a single URL directly (ad-hoc test)",
    )
    parser.add_argument(
        "--sync-sources",
        action="store_true",
        help="Sync sources from markdown file into the database and exit",
    )
    parser.add_argument(
        "--include-telegram",
        action="store_true",
        help="Include Telegram sources during parsing run",
    )
    parser.add_argument(
        "--telegram-only",
        action="store_true",
        help="Parse ONLY Telegram channel sources",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Run without saving changes to the database",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Max items to process per source",
    )

    args = parser.parse_args()

    init_db()
    db = SessionLocal()

    try:
        # Ad-hoc single URL test
        if args.url:
            from backend.parsers.runner import test_parse_url

            print(f"\n[CLI] Тестирование парсинга URL: {args.url}")
            res = test_parse_url(args.url, save_to_db=not args.dry_run, db=db)
            print(f"[CLI] Результат: success={res['success']}, format={res.get('detected_type')}, fetched={res.get('fetched_count')}")
            for log in res.get("logs", []):
                print(f"  > {log}")
            if res.get("items"):
                print(f"\n[CLI] Первый спарсенный материал:")
                first = res["items"][0]
                print(f"  Заголовок: {first.get('title')}")
                print(f"  Лид:       {first.get('snippet')}")
                print(f"  Картинка:  {first.get('image_url')}")
                print(f"  Длина:     {len(first.get('content') or '')} симв.")
            return

        # Sync sources from markdown config
        if args.sync_sources:
            added = sync_markdown_sources_to_db(db, args.sources_file)
            print(f"[CLI] Синхронизация источников завершена: добавлено {added} новых источников из {args.sources_file}.")
            return

        # Telegram only flag
        if args.telegram_only:
            from backend.parsers.runner import parse_all_telegram

            print("[CLI] Запуск сбора ТОЛЬКО Telegram-каналов...")
            summary = parse_all_telegram(db=db)
            print(f"[CLI] Завершено: обработано={summary['sources_processed']}, создано=+{summary['created']}, дубликаты={summary['duplicates']}")
            return

        # Full run parsing
        print(f"\n=== [PulseNews Parser CLI] Запуск сбора новостей ===")
        print(f"  Конфиг:           {args.sources_file}")
        print(f"  Telegram включён: {args.include_telegram or settings.ENABLE_TELEGRAM_PARSING}")
        print(f"  Режим Dry-Run:    {args.dry_run}")
        print(f"  Лимит на источик: {args.limit or 'Без лимита'}")
        print("===================================================\n")

        summary = run_parsing(
            db=db,
            source_id=args.source_id,
            sources_file=args.sources_file,
            include_telegram=args.include_telegram,
            dry_run=args.dry_run,
            limit_per_source=args.limit,
        )

        print("\n=== [PulseNews Parser CLI] Итоги прогона ===")
        print(f"  Обработано источников: {summary['sources_processed']}")
        print(f"  Новых новостей в БД:   +{summary['created']}")
        print(f"  Пропущено дубликатов:  {summary['duplicates']}")
        print(f"  Ошибок по источникам:  {summary['errors']}")
        print("---------------------------------------------")
        for r in summary["results"]:
            status_flag = "[ERR]" if r.get("error") else "[OK]"
            print(
                f"  {status_flag} {r['source']} (#{r['source_id']}): "
                f"получено={r['fetched']}, добавлено=+{r['created']}, дубли={r['duplicates']}"
                + (f" (Ошибка: {r['error']})" if r.get("error") else "")
            )
        print("=============================================\n")

    finally:
        db.close()


if __name__ == "__main__":
    try:
        main()
    except (DatabaseUnavailable, SQLAlchemyError) as error:
        logger.error("Database operation failed (%s)", type(error).__name__)
        sys.exit(1)
