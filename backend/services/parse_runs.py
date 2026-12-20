"""Request-driven catalogue parsing with persisted progress for the admin UI.

Yandex Serverless Containers freezes instances between HTTP requests, so a
background thread cannot be relied on to finish a long parse run.  Instead a
run is persisted and advanced one source at a time by ``step_parse_run``; the
admin page drives the run with sequential ``POST /api/admin/parse/step`` calls.
"""
import logging
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta
from typing import Any, Dict, Iterator, List, Optional

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.config import settings
from backend.db.database import SessionLocal
from backend.db.models import ParseRun, Source
from backend.db.session import DatabaseUnavailable, engine, is_unavailable
from backend.parsers.runner import parse_source

logger = logging.getLogger("pulsenews.parse_runs")

_launch_lock = threading.Lock()
_step_lock = threading.Lock()
_PARSE_STEP_LOCK_KEY = 8347592201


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


@contextmanager
def _parse_step_guard() -> Iterator[bool]:
    """Serialises step execution across threads and serverless instances."""
    if engine.dialect.name == "postgresql":
        connection = None
        acquired = False
        try:
            connection = engine.connect().execution_options(isolation_level="AUTOCOMMIT")
            acquired = bool(
                connection.execute(
                    text("SELECT pg_try_advisory_lock(:key)"),
                    {"key": _PARSE_STEP_LOCK_KEY},
                ).scalar()
            )
            yield acquired
        finally:
            if connection is not None:
                if acquired:
                    try:
                        connection.execute(
                            text("SELECT pg_advisory_unlock(:key)"),
                            {"key": _PARSE_STEP_LOCK_KEY},
                        )
                    except Exception:
                        logger.warning("Could not release parse step advisory lock", exc_info=True)
                connection.close()
    else:
        acquired = _step_lock.acquire(blocking=False)
        try:
            yield acquired
        finally:
            if acquired:
                _step_lock.release()


def _source_query(db: Session, include_telegram: bool):
    query = db.query(Source.id).filter(Source.status.in_(("active", "error")))
    if not include_telegram:
        query = query.filter(Source.type != "telegram")
    return query.order_by(Source.id)


def _pending_source_ids(db: Session, run: ParseRun) -> List[int]:
    if run.pending_source_ids is not None:
        return [int(source_id) for source_id in run.pending_source_ids]
    # Compatibility with runs created before request-driven steps existed.
    processed = {
        int(item["source_id"])
        for item in (run.results or [])
        if item.get("source_id") is not None
    }
    return [
        row[0]
        for row in _source_query(db, bool(run.include_telegram)).all()
        if row[0] not in processed
    ]


def start_parse_run(include_telegram: Optional[bool] = None) -> Dict[str, Any]:
    """Creates a persisted parse run advanced later by step requests."""
    should_include_telegram = (
        include_telegram if include_telegram is not None else settings.ENABLE_TELEGRAM_PARSING
    )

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

            source_ids = [
                row[0]
                for row in _source_query(db, bool(should_include_telegram)).all()
            ]
            total_sources = len(source_ids)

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
                pending_source_ids=source_ids,
                started_at=now,
                updated_at=now,
                finished_at=now if total_sources == 0 else None,
            )
            db.add(run)
            db.commit()
            db.refresh(run)
            payload = _serialize(run)
            payload["already_running"] = False
            if total_sources == 0:
                payload["message"] = "Нет активных источников для парсинга"
            return payload
        finally:
            db.close()


def _record_source_result(
    db: Session, run_id: int, source_id: int, result: Dict[str, Any]
) -> Optional[ParseRun]:
    run = db.get(ParseRun, run_id)
    if run is None:
        return None
    compact = {key: value for key, value in result.items() if key != "items"}
    run.processed_sources = (run.processed_sources or 0) + 1
    run.created = (run.created or 0) + int(result.get("created") or 0)
    run.duplicates = (run.duplicates or 0) + int(result.get("duplicates") or 0)
    run.deleted = (run.deleted or 0) + int(result.get("deleted") or 0)
    if result.get("error"):
        run.errors = (run.errors or 0) + 1
    run.results = list(run.results or []) + [compact]
    remaining = [
        int(pending_id)
        for pending_id in (run.pending_source_ids or [])
        if int(pending_id) != source_id
    ]
    run.pending_source_ids = remaining
    now = datetime.utcnow()
    if remaining:
        run.updated_at = now
    else:
        run.status = "completed"
        run.error = None
        run.current_source = None
        run.finished_at = now
        run.updated_at = now
    db.commit()
    return run


def _mark_run_failed(run_id: int, error: str) -> Optional[ParseRun]:
    db = SessionLocal()
    try:
        run = db.get(ParseRun, run_id)
        if run is None:
            return None
        now = datetime.utcnow()
        run.status = "failed"
        run.error = error
        run.current_source = None
        run.finished_at = now
        run.updated_at = now
        db.commit()
        return run
    finally:
        db.close()


def _skipped_result(source_id: int, source_name: Optional[str]) -> Dict[str, Any]:
    return {
        "source_id": source_id,
        "source": source_name,
        "skipped": True,
        "reason": "Источник удалён или остановлен",
        "fetched": 0,
        "created": 0,
        "duplicates": 0,
        "deleted": 0,
        "error": None,
    }


def _parse_one_source(
    source_id: int, include_telegram: bool
) -> tuple[Optional[Dict[str, Any]], Optional[str]]:
    """Processes a single source, releasing the DB connection during network I/O."""
    result: Optional[Dict[str, Any]] = None
    fatal_error: Optional[str] = None
    parse_db = SessionLocal()
    try:
        parse_db.expire_all()
        source = parse_db.get(Source, source_id)
        if source is None or source.status not in ("active", "error"):
            return _skipped_result(source_id, source.name if source is not None else None), None

        source_name = source.name
        source_type = source.type
        # Release the pooled connection before network I/O.  The source object
        # keeps its loaded attributes because SessionLocal uses expire_on_commit=False.
        parse_db.commit()

        for attempt in range(2):
            try:
                result = parse_source(parse_db, source, allow_telegram=include_telegram)
                parse_db.commit()
                break
            except (DatabaseUnavailable, SQLAlchemyError) as exc:
                parse_db.rollback()
                if attempt == 0 and is_unavailable(exc):
                    logger.warning(
                        "Parse source #%s lost its database connection (%s); retrying",
                        source_id,
                        type(exc).__name__,
                    )
                    parse_db.close()
                    parse_db = SessionLocal()
                    parse_db.expire_all()
                    source = parse_db.get(Source, source_id)
                    if source is None or source.status not in ("active", "error"):
                        result = _skipped_result(
                            source_id, source.name if source is not None else None
                        )
                        break
                    parse_db.commit()
                    continue
                fatal_error = f"Ошибка базы данных: {exc}"
                logger.exception("Parse stopped by database error on source #%s", source_id)
                break
            except Exception as exc:  # error isolation per source
                parse_db.rollback()
                logger.exception("Source #%s failed during parsing", source_id)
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
    finally:
        parse_db.close()
    return result, fatal_error


def step_parse_run() -> Dict[str, Any]:
    """Advances the active parse run by at most one source."""
    with _parse_step_guard() as acquired:
        if not acquired:
            return latest_parse_run()
        return _advance_parse_run()


def _advance_parse_run() -> Dict[str, Any]:
    db = SessionLocal()
    try:
        run = (
            db.query(ParseRun)
            .filter(ParseRun.status == "running")
            .order_by(ParseRun.started_at.desc(), ParseRun.id.desc())
            .first()
        )
        if run is None:
            return latest_parse_run()
        _expire_if_stale(db, run)
        if run.status != "running":
            return _serialize(run)

        pending = _pending_source_ids(db, run)
        if run.pending_source_ids is None:
            run.pending_source_ids = pending
        if not pending:
            now = datetime.utcnow()
            run.status = "completed"
            run.current_source = None
            run.finished_at = now
            run.updated_at = now
            db.commit()
            return _serialize(run)

        run_id = run.id
        source_id = pending[0]
        include_telegram = bool(run.include_telegram)
        source = db.get(Source, source_id)
        if source is None or source.status not in ("active", "error"):
            updated = _record_source_result(
                db, run_id, source_id, _skipped_result(source_id, source.name if source else None)
            )
            return _serialize(updated) if updated is not None else _idle_payload()

        run.current_source = source.name
        run.updated_at = datetime.utcnow()
        db.commit()
    except Exception:
        logger.exception("Could not load the active parse run step")
        db.rollback()
        return latest_parse_run()
    finally:
        db.close()

    result, fatal_error = _parse_one_source(source_id, include_telegram)

    if fatal_error:
        run = _mark_run_failed(run_id, fatal_error)
        return _serialize(run) if run is not None else latest_parse_run()

    if result is None:
        result = {
            "source_id": source_id,
            "source": None,
            "error": "Источник не был обработан",
            "fetched": 0,
            "created": 0,
            "duplicates": 0,
            "deleted": 0,
        }

    track_db = SessionLocal()
    try:
        run = _record_source_result(track_db, run_id, source_id, result)
        if run is None:
            return latest_parse_run()
        return _serialize(run)
    except SQLAlchemyError as exc:
        track_db.rollback()
        logger.exception("Could not persist result of parse run %s", run_id)
        run = _mark_run_failed(run_id, f"Ошибка базы данных: {exc}")
        return _serialize(run) if run is not None else latest_parse_run()
    finally:
        track_db.close()
