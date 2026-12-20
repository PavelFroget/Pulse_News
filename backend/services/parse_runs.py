"""Background catalogue parsing with persisted progress for the admin UI."""
import logging
import threading
from datetime import datetime, timedelta
from typing import Any, Dict, Optional

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.config import settings
from backend.db.database import SessionLocal
from backend.db.models import ParseRun, Source
from backend.db.session import DatabaseUnavailable, is_unavailable
from backend.parsers.runner import parse_source

logger = logging.getLogger("pulsenews.parse_runs")

_launch_lock = threading.Lock()


def _iso(value: Optional[datetime]) -> Optional[str]:
    return value.isoformat() if value is not None else None


def _serialize(run: ParseRun) -> Dict[str, Any]:
    return {
        "id": run.id,
        "run_id": run.id,
        "status": run.status,
        "running": run.status == "running",
        "include_telegram": bool(run.include_telegram),
        "total_sources": run.total_sources or 0,
        "processed_sources": run.processed_sources or 0,
        "current_source": run.current_source,
        "created": run.created or 0,
        "duplicates": run.duplicates or 0,
        "deleted": run.deleted or 0,
        "errors": run.errors or 0,
        "results": run.results or [],
        "error": run.error,
        "started_at": _iso(run.started_at),
        "updated_at": _iso(run.updated_at),
        "finished_at": _iso(run.finished_at),
    }


def _idle_payload() -> Dict[str, Any]:
    return {
        "id": None,
        "run_id": None,
        "status": "idle",
        "running": False,
        "include_telegram": False,
        "total_sources": 0,
        "processed_sources": 0,
        "current_source": None,
        "created": 0,
        "duplicates": 0,
        "deleted": 0,
        "errors": 0,
        "results": [],
        "error": None,
        "started_at": None,
        "updated_at": None,
        "finished_at": None,
    }


def _expire_if_stale(db: Session, run: ParseRun) -> None:
    if run.status != "running":
        return
    reference = run.updated_at or run.started_at or datetime.utcnow()
    stale_after = timedelta(seconds=settings.PARSE_RUN_STALE_SECONDS)
    if datetime.utcnow() - reference <= stale_after:
        return
    run.status = "failed"
    run.error = "Запуск парсинга был прерван: нет прогресса дольше допустимого времени"
    run.current_source = None
    run.finished_at = datetime.utcnow()
    run.updated_at = datetime.utcnow()
    db.commit()


def latest_parse_run(db: Optional[Session] = None) -> Dict[str, Any]:
    """Returns the latest parse run (expiring a stuck run if needed)."""
    owns_session = db is None
    session = db or SessionLocal()
    try:
        run = (
            session.query(ParseRun)
            .order_by(ParseRun.started_at.desc(), ParseRun.id.desc())
            .first()
        )
        if run is None:
            return _idle_payload()
        _expire_if_stale(session, run)
        return _serialize(run)
    finally:
        if owns_session:
            session.close()


def start_parse_run(include_telegram: Optional[bool] = None) -> Dict[str, Any]:
    """Starts a background parse run or returns the already running one."""
    should_include_telegram = (
        include_telegram if include_telegram is not None else settings.ENABLE_TELEGRAM_PARSING
    )
    run_id: Optional[int] = None
    total_sources = 0

    with _launch_lock:
        db = SessionLocal()
        try:
            existing = (
                db.query(ParseRun)
                .filter(ParseRun.status == "running")
                .order_by(ParseRun.started_at.desc(), ParseRun.id.desc())
                .first()
            )
            if existing is not None:
                _expire_if_stale(db, existing)
                if existing.status == "running":
                    payload = _serialize(existing)
                    payload["already_running"] = True
                    return payload

            query = db.query(Source).filter(Source.status.in_(("active", "error")))
            if not should_include_telegram:
                query = query.filter(Source.type != "telegram")
            total_sources = query.count()

            now = datetime.utcnow()
            run = ParseRun(
                status="completed" if total_sources == 0 else "running",
                include_telegram=bool(should_include_telegram),
                total_sources=total_sources,
                processed_sources=0,
                created=0,
                duplicates=0,
                deleted=0,
                errors=0,
                results=[],
                started_at=now,
                updated_at=now,
                finished_at=now if total_sources == 0 else None,
            )
            db.add(run)
            db.commit()
            db.refresh(run)
            run_id = run.id
            payload = _serialize(run)
            payload["already_running"] = False
            if total_sources == 0:
                payload["message"] = "Нет активных источников для парсинга"
        finally:
            db.close()

    if run_id is not None and total_sources > 0:
        thread = threading.Thread(
            target=_execute_run,
            args=(run_id, bool(should_include_telegram)),
            daemon=True,
            name=f"pulse-parse-{run_id}",
        )
        thread.start()
    return payload


def _record_source_result(db: Session, run_id: int, result: Dict[str, Any]) -> None:
    run = db.get(ParseRun, run_id)
    if run is None:
        return
    compact = {key: value for key, value in result.items() if key != "items"}
    run.processed_sources = (run.processed_sources or 0) + 1
    run.created = (run.created or 0) + int(result.get("created") or 0)
    run.duplicates = (run.duplicates or 0) + int(result.get("duplicates") or 0)
    run.deleted = (run.deleted or 0) + int(result.get("deleted") or 0)
    if result.get("error"):
        run.errors = (run.errors or 0) + 1
    run.results = list(run.results or []) + [compact]
    run.updated_at = datetime.utcnow()
    db.commit()


def _finish_run(run_id: int, *, status: str, error: Optional[str] = None) -> None:
    db = SessionLocal()
    try:
        run = db.get(ParseRun, run_id)
        if run is None:
            return
        now = datetime.utcnow()
        run.status = status
        run.error = error
        run.current_source = None
        run.finished_at = now
        run.updated_at = now
        db.commit()
    finally:
        db.close()


def _execute_run(run_id: int, include_telegram: bool) -> None:
    parse_db = SessionLocal()
    track_db = SessionLocal()
    fatal_error: Optional[str] = None
    try:
        query = parse_db.query(Source.id).filter(Source.status.in_(("active", "error")))
        if not include_telegram:
            query = query.filter(Source.type != "telegram")
        source_ids = [row[0] for row in query.order_by(Source.id).all()]

        run = track_db.get(ParseRun, run_id)
        if run is None:
            return
        run.total_sources = len(source_ids)
        run.updated_at = datetime.utcnow()
        track_db.commit()

        for source_id in source_ids:
            run = track_db.get(ParseRun, run_id)
            if run is None:
                return
            if run.status != "running":
                break

            # Re-read the source every iteration: it may have been deleted or paused
            # while the background run was in progress.
            parse_db.expire_all()
            source = parse_db.get(Source, source_id)
            if source is None or source.status not in ("active", "error"):
                _record_source_result(track_db, run_id, {
                    "source_id": source_id,
                    "source": source.name if source is not None else None,
                    "skipped": True,
                    "reason": "Источник удалён или остановлен",
                    "fetched": 0,
                    "created": 0,
                    "duplicates": 0,
                    "deleted": 0,
                    "error": None,
                })
                continue

            source_name = source.name
            source_type = source.type
            run = track_db.get(ParseRun, run_id)
            if run is None:
                return
            run.current_source = source_name
            run.updated_at = datetime.utcnow()
            track_db.commit()

            # Release the pooled connection before network I/O. The source object keeps
            # its loaded attributes because SessionLocal uses expire_on_commit=False.
            parse_db.commit()

            result = None
            for attempt in range(2):
                try:
                    result = parse_source(parse_db, source, allow_telegram=include_telegram)
                    parse_db.commit()
                    break
                except (DatabaseUnavailable, SQLAlchemyError) as exc:
                    parse_db.rollback()
                    if attempt == 0 and is_unavailable(exc):
                        logger.warning(
                            "Parse run %s: source #%s lost its database connection (%s); retrying",
                            run_id, source_id, type(exc).__name__,
                        )
                        parse_db.close()
                        parse_db = SessionLocal()
                        parse_db.expire_all()
                        source = parse_db.get(Source, source_id)
                        if source is None or source.status not in ("active", "error"):
                            result = {
                                "source_id": source_id,
                                "source": source.name if source is not None else None,
                                "skipped": True,
                                "reason": "Источник удалён или остановлен",
                                "fetched": 0,
                                "created": 0,
                                "duplicates": 0,
                                "deleted": 0,
                                "error": None,
                            }
                            break
                        parse_db.commit()
                        continue
                    fatal_error = f"Ошибка базы данных: {exc}"
                    logger.exception("Parse run %s stopped by database error", run_id)
                    break
                except Exception as exc:  # error isolation per source
                    parse_db.rollback()
                    logger.exception("Parse run %s: source #%s failed", run_id, source_id)
                    result = {
                        "source_id": source_id,
                        "source": source_name,
                        "type": source_type,
                        "error": str(exc),
                        "fetched": 0,
                        "created": 0,
                        "duplicates": 0,
                        "deleted": 0,
                        "items": [],
                    }
                    break

            if fatal_error:
                break
            if result is not None:
                _record_source_result(track_db, run_id, result)

        _finish_run(run_id, status="failed" if fatal_error else "completed", error=fatal_error)
    except Exception as exc:  # pragma: no cover - last-resort status update
        logger.exception("Parse run %s crashed", run_id)
        try:
            _finish_run(run_id, status="failed", error=str(exc))
        except Exception:
            logger.exception("Could not persist failure of parse run %s", run_id)
    finally:
        parse_db.close()
        track_db.close()
