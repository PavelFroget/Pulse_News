"""Periodic ingestion scheduler (APScheduler)."""
import logging

from apscheduler.schedulers.background import BackgroundScheduler

logger = logging.getLogger("pulsenews.scheduler")
_scheduler: BackgroundScheduler | None = None


def _job() -> None:
    from backend.parsers.runner import parse_all_active

    try:
        result = parse_all_active()
        logger.info("Scheduled parsing finished: %s sources, %s created", result["sources_processed"], result["created"])
    except Exception:
        logger.exception("Scheduled parsing failed")


def start_scheduler(interval_minutes: int = 15) -> BackgroundScheduler:
    global _scheduler
    if _scheduler and _scheduler.running:
        return _scheduler
    _scheduler = BackgroundScheduler(timezone="UTC")
    _scheduler.add_job(_job, "interval", minutes=interval_minutes, id="parse-all", replace_existing=True)
    _scheduler.start()
    logger.info("Scheduler started, interval=%s min", interval_minutes)
    return _scheduler


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
    _scheduler = None