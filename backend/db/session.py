import sqlite3
from threading import Lock
from time import monotonic

from sqlalchemy import create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError, OperationalError, TimeoutError as PoolTimeout
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.alerts import emit_alert
from backend.app.config import settings


class DatabaseUnavailable(Exception):
    pass


def is_unavailable(error):
    if isinstance(error, (DatabaseUnavailable, PoolTimeout)):
        return True
    if not isinstance(error, DBAPIError):
        return False
    if error.connection_invalidated:
        return True
    if isinstance(error.orig, sqlite3.Error):
        code = (getattr(error.orig, "sqlite_errorcode", 0) or 0) & 0xff
        return code in {
            sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED, sqlite3.SQLITE_INTERRUPT,
            sqlite3.SQLITE_IOERR, sqlite3.SQLITE_CANTOPEN, sqlite3.SQLITE_FULL,
            sqlite3.SQLITE_READONLY, sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB,
        }
    return isinstance(error, OperationalError)


def build_engine():
    url = make_url(settings.DATABASE_URL)
    dialect = url.get_backend_name()
    timeout = settings.DB_TIMEOUT
    options = dict(pool_pre_ping=True, pool_recycle=settings.POOL_RECYCLE, hide_parameters=True)
    if dialect == "sqlite":
        options["connect_args"] = {"check_same_thread": False, "timeout": timeout}
    elif dialect == "postgresql":
        options["connect_args"] = {"connect_timeout": timeout}

    if dialect == "sqlite" and url.database in (None, "", ":memory:"):
        options["poolclass"] = StaticPool
    else:
        options.update(pool_size=settings.POOL_SIZE, max_overflow=0, pool_timeout=timeout)

    engine = create_engine(url, **options)
    retry_after = 0.0
    delay = settings.RECONNECT_BACKOFF
    degraded = False
    lock = Lock()

    @event.listens_for(engine, "do_connect")
    def connect(dialect, record, args, kwargs):
        nonlocal retry_after, delay, degraded
        with lock:
            if monotonic() < retry_after:
                raise DatabaseUnavailable()
            try:
                connection = dialect.connect(*args, **kwargs)
            except dialect.loaded_dbapi.Error:
                retry_after = monotonic() + delay
                delay = min(delay * 2, 30)
                if not degraded:
                    degraded = True
                    emit_alert("database.unavailable", reason="connect_failed")
                raise DatabaseUnavailable() from None
            if degraded:
                degraded = False
                emit_alert("database.recovered", reason="connection_restored")
            retry_after = 0.0
            delay = settings.RECONNECT_BACKOFF
            return connection

    if dialect == "sqlite":
        @event.listens_for(engine, "before_cursor_execute")
        def set_statement_deadline(conn, cursor, statement, parameters, context, executemany):
            deadline = monotonic() + timeout
            cursor.connection.set_progress_handler(lambda: monotonic() >= deadline, 1000)
    elif dialect == "postgresql":
        @event.listens_for(engine, "connect")
        def configure_postgres_timeout(connection, _record):
            # Set it on the session, not as a startup option forwarded through Odyssey.
            autocommit = connection.autocommit
            connection.autocommit = True
            try:
                with connection.cursor() as cursor:
                    cursor.execute("SET statement_timeout TO %s", (timeout * 1000,))
            finally:
                connection.autocommit = autocommit

    return engine


engine = build_engine()
SessionLocal = sessionmaker(autoflush=False, expire_on_commit=False, bind=engine)
