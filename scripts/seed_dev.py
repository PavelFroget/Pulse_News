#!/usr/bin/env python3
"""Explicitly seed development/test accounts (user, premium, admin).

Usage:
    python scripts/seed_dev.py

The script refuses to run when ENV=production (or prod). Passwords default to
strong development-only values documented in TEST_ACCOUNTS.md and can be
overridden with SEED_USER_PASSWORD, SEED_PREMIUM_PASSWORD, SEED_ADMIN_PASSWORD.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.config import settings  # noqa: E402
from backend.db.database import SessionLocal, init_db  # noqa: E402
from backend.db.seed import DEV_ACCOUNTS, seed_dev_accounts  # noqa: E402


def main() -> int:
    if settings.is_production:
        print(
            "Refusing to seed development accounts in production (ENV=production).",
            file=sys.stderr,
        )
        return 2

    init_db()
    db = SessionLocal()
    try:
        stats = seed_dev_accounts(db)
    finally:
        db.close()

    emails = ", ".join(account["email"] for account in DEV_ACCOUNTS)
    print(
        f"Development/test accounts ready ({emails}). "
        f"Created: {len(stats['created'])}, already existed: {len(stats['existing'])}. "
        "See TEST_ACCOUNTS.md; do not use these credentials in production."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
