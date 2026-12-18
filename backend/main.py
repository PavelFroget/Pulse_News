import asyncio
import logging
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

from backend.api import admin, ads, auth, bookmarks, categories, health, languages, ml, news, parser, regions, sources, subscriptions, tags, users
from backend.app.alerts import emit_alert
from backend.app.config import settings
from backend.app.frontend import install_frontend
from backend.db import database
from backend.db.session import DatabaseUnavailable, is_unavailable

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

logger = logging.getLogger("pulsenews.db")


def _initialize_database(bind=None):
    database.init_db(bind)

    from backend.db.seed import disable_default_demo_accounts, seed_database, seed_plans

    session = database.SessionLocal() if bind is None else database.SessionLocal(bind=bind)
    with session as db:
        if not settings.DEMO_MODE:
            disable_default_demo_accounts(db)
        if settings.SEED_ON_START:
            seed_database(db)
        else:
            seed_plans(db)
            db.commit()


def initialize():
    if database.engine.dialect.name == "postgresql":
        # Serialize schema/catalog initialization across cold starts and revisions.
        with database.engine.begin() as conn:
            conn.execute(text("SELECT pg_advisory_xact_lock(344028631877)"))
            _initialize_database(conn)
    else:
        _initialize_database()


async def try_initialize(app):
    try:
        await asyncio.to_thread(initialize)
    except (SQLAlchemyError, DatabaseUnavailable) as error:
        if not is_unavailable(error):
            raise RuntimeError("Database initialization failed") from None
        logger.warning("Database unavailable during initialization")
        return False
    if settings.ENABLE_SCHEDULER:
        from backend.parsers.scheduler import start_scheduler

        start_scheduler()
    app.state.initializing = False
    return True


async def reconnect(app):
    delay = settings.RECONNECT_BACKOFF
    while True:
        await asyncio.sleep(delay)
        if await try_initialize(app):
            return
        delay = min(delay * 2, 30)


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.initializing = True
    retry = None if await try_initialize(app) else asyncio.create_task(reconnect(app))
    from backend.services.subscription import renew_due

    async def billing_loop():
        while True:
            await asyncio.sleep(60)
            try:
                await asyncio.to_thread(renew_due)
            except (SQLAlchemyError, DatabaseUnavailable):
                logger.warning("Subscription renewal database unavailable")

    billing = asyncio.create_task(billing_loop())
    try:
        yield
    finally:
        billing.cancel()
        with suppress(asyncio.CancelledError):
            await billing
        if retry:
            retry.cancel()
            with suppress(asyncio.CancelledError):
                await retry
        if settings.ENABLE_SCHEDULER:
            from backend.parsers.scheduler import stop_scheduler

            stop_scheduler()


app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description=(
        "MVP агрегатора новостей: сбор, классификация, персонализированная лента, "
        "закладки, ИИ-саммари и администрирование."
    ),
    lifespan=lifespan,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

CONTENT_SECURITY_POLICY = (
    "default-src 'self'; script-src 'self'; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
    "font-src 'self' https://fonts.gstatic.com data:; "
    "img-src 'self' data: https:; connect-src 'self' https:; "
    "frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
    content_type = response.headers.get("content-type", "")
    # Swagger UI on /api/docs needs its CDN assets, so the SPA policy covers only the site.
    if content_type.startswith("text/html") and not request.url.path.startswith(settings.API_PREFIX):
        response.headers.setdefault("Content-Security-Policy", CONTENT_SECURITY_POLICY)
    if request.url.path == settings.API_PREFIX + "/health" and response.status_code == 200:
        request.app.state.db_alert_latched = False
    return response

for router in (
    subscriptions.router,
    health.router,
    ads.router,
    auth.router,
    news.router,
    regions.router,
    languages.router,
    categories.router,
    tags.router,
    sources.router,
    bookmarks.router,
    users.router,
    admin.router,
    ml.router,
    parser.router,
):
    app.include_router(router, prefix=settings.API_PREFIX)


request_logger = logging.getLogger("pulsenews.requests")


def omit_rejected_access_line(record: logging.LogRecord) -> bool:
    # Uvicorn's access line includes the client address and raw request target.
    # The exception handlers below record the route template for rejected requests.
    return not (isinstance(record.args, tuple) and len(record.args) == 5
                and isinstance(record.args[4], int) and record.args[4] >= 400)


logging.getLogger("uvicorn.access").addFilter(omit_rejected_access_line)


def log_rejection(request: Request, status: int):
    route = getattr(request.scope.get("route"), "path", "<unmatched>")
    request_logger.warning("Request rejected: %s %s %d", request.method, route, status)


@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, error: StarletteHTTPException):
    log_rejection(request, error.status_code)
    return await http_exception_handler(request, error)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, error: RequestValidationError):
    log_rejection(request, 422)
    detail = []
    for item in error.errors():
        # Extra field names can themselves contain private data.
        location = item["loc"][:-1] if item["type"] == "extra_forbidden" else item["loc"]
        detail.append({"loc": location, "type": item["type"], "msg": "Invalid value"})
    return JSONResponse({"detail": detail}, status_code=422)


@app.exception_handler(DatabaseUnavailable)
@app.exception_handler(SQLAlchemyError)
async def database_error(request: Request, error: Exception):
    if isinstance(error, IntegrityError):
        cause = error.orig
        code = getattr(cause, "sqlstate", None) or getattr(cause, "pgcode", None)
        if code in {"23505", "23503"} or getattr(cause, "sqlite_errorname", None) in {
            "SQLITE_CONSTRAINT_UNIQUE", "SQLITE_CONSTRAINT_PRIMARYKEY", "SQLITE_CONSTRAINT_FOREIGNKEY"
        }:
            log_rejection(request, 409)
            return JSONResponse({"detail": "Resource conflict"}, status_code=409)
    if is_unavailable(error):
        logger.warning("Database unavailable (%s)", type(error).__name__)
        if not getattr(request.app.state, "db_alert_latched", False):
            request.app.state.db_alert_latched = True
            route = getattr(request.scope.get("route"), "path", "<unmatched>")
            emit_alert("database.unavailable", reason=type(error).__name__, route=route)
        if request.scope.get("endpoint") is health.check_health:
            return JSONResponse({"db": "down"}, status_code=503)
        return JSONResponse({"detail": "База данных временно недоступна"}, status_code=503)
    logger.error("Database operation failed (%s)", type(error).__name__)
    return JSONResponse({"detail": "Ошибка базы данных"}, status_code=500)


def root():
    return {"service": "PulseNews API", "docs": "/api/docs", "health": "/api/health"}


frontend_dist = Path(__file__).resolve().parent.parent / "frontend-dist"
if frontend_dist.is_dir():
    install_frontend(app, frontend_dist, api_prefix=settings.API_PREFIX)
else:
    app.get("/", include_in_schema=False)(root)
