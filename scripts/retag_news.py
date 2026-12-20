#!/usr/bin/env python3
"""Recompute ML tags for existing news.

Usage:
    python scripts/retag_news.py --dry-run
    python scripts/retag_news.py

The script uses the same keyword rules as the ML analysis pipeline and updates
only the news <-> tags associations. It is safe to run repeatedly.
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.db.database import SessionLocal, init_db  # noqa: E402
from backend.db.models import News  # noqa: E402
from backend.ml_models.service import detect_tags  # noqa: E402
from backend.parsers.runner import _get_or_create_tag  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Recompute ML tags for existing news.")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would change without writing to the database.",
    )
    args = parser.parse_args()

    init_db()
    db = SessionLocal()
    try:
        news_items = db.query(News).order_by(News.id).all()
        changed = 0
        removed_ai = 0
        added_ai = 0
        examples = []

        for news in news_items:
            text = f"{news.title or ''}. {news.content or ''}"
            target_names = detect_tags(text, limit=5)
            current_names = [tag.name for tag in news.tags]
            if set(current_names) == set(target_names):
                continue

            changed += 1
            if "ИИ" in current_names and "ИИ" not in target_names:
                removed_ai += 1
            if "ИИ" not in current_names and "ИИ" in target_names:
                added_ai += 1
            if len(examples) < 10:
                examples.append((news.id, news.title, current_names, target_names))

            if not args.dry_run:
                news.tags = [_get_or_create_tag(db, name) for name in target_names]

        if args.dry_run:
            db.rollback()
        else:
            db.commit()

        mode = "DRY-RUN" if args.dry_run else "APPLIED"
        print(
            f"[{mode}] news={len(news_items)}, changed={changed}, "
            f"removed_ai={removed_ai}, added_ai={added_ai}"
        )
        for news_id, title, before, after in examples:
            print(f"#{news_id} {title}\n  before: {before}\n  after:  {after}")
        if args.dry_run:
            print("Ничего не записано. Для применения запустите без --dry-run.")
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
