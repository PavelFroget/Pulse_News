"""Periodic ingestion scheduler using APScheduler (configurable interval 30-60 min)."""
import logging
from typing import Optional

from apscheduler.schedulers.background import BackgroundScheduler

from sqlalchemy.exc import SQLAlchemyError

from backend.db.session import DatabaseUnavailable
from backend.app.config import settings

logger = logging.getLogger("pulsenews.scheduler")
_scheduler: Optional[BackgroundScheduler] = None


def _job() -> None:
    from backend.services.parsing import run_parsing

    try:
        result = run_parsing(include_telegram=settings.ENABLE_TELEGRAM_PARSING)
        logger.info(
            "Scheduled parsing job finished: %d sources, +%d created, %d duplicates (telegram=%s)",
            result.get("sources_processed", 0),
            result.get("created", 0),
            result.get("duplicates", 0),
            settings.ENABLE_TELEGRAM_PARSING,
        )
    except (DatabaseUnavailable, SQLAlchemyError) as error:
        logger.warning("Database operation failed (%s)", type(error).__name__)
    except Exception:
        logger.exception("Scheduled parsing job failed")


def start_scheduler(interval_minutes: Optional[int] = None) -> BackgroundScheduler:
    """Starts the background scheduler with the configured interval (default 30 min)."""
    global _scheduler
    if _scheduler and _scheduler.running:
        return _scheduler
    interval = interval_minutes or settings.SCHEDULER_INTERVAL_MINUTES
    _scheduler = BackgroundScheduler(timezone="UTC")
    _scheduler.add_job(
        _job,
        "interval",
        minutes=interval,
        id="parse-all",
        replace_existing=True,
    )
    _scheduler.start()
    logger.info("Scheduler started successfully, interval=%d min (APScheduler)", interval)
    return _scheduler


def stop_scheduler() -> None:
    """Safely shuts down the background scheduler."""
    global _scheduler
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
        logger.info("Scheduler stopped")
    _scheduler = None
