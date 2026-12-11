import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import SQLAlchemyError

from backend.api import admin, auth, bookmarks, categories, health, languages, ml, news, parser, regions, sources, subscriptions, tags, users
from backend.app.config import settings
from backend.db.database import SessionLocal, init_db
from backend.db.session import DatabaseUnavailable, is_unavailable

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

logger = logging.getLogger("pulsenews.db")


def initialize():
    init_db()
    from backend.db.seed import seed_plans

    with SessionLocal.begin() as db:
        seed_plans(db)
    if not settings.DEMO_MODE:
        from backend.db.seed import disable_default_demo_accounts

        with SessionLocal.begin() as db:
            disable_default_demo_accounts(db)
    if settings.SEED_ON_START:
        from backend.db.seed import seed_database

        with SessionLocal() as db:
            seed_database(db)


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

for router in (
    subscriptions.router,
    health.router,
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


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, error: RequestValidationError):
    if request.url.path.startswith((settings.API_PREFIX + "/auth/", settings.API_PREFIX + "/subscriptions")):
        # Validation inputs may contain credentials, including an entire login body.
        detail = [{"loc": e["loc"], "type": e["type"], "msg": "Некорректное значение"}
                  for e in error.errors()]
        return JSONResponse({"detail": detail}, status_code=422)
    return await request_validation_exception_handler(request, error)


@app.exception_handler(DatabaseUnavailable)
@app.exception_handler(SQLAlchemyError)
async def database_error(request: Request, error: Exception):
    if is_unavailable(error):
        logger.warning("Database unavailable (%s)", type(error).__name__)
        if request.scope.get("endpoint") is health.check_health:
            return JSONResponse({"db": "down"}, status_code=503)
        return JSONResponse({"detail": "База данных временно недоступна"}, status_code=503)
    logger.error("Database operation failed (%s)", type(error).__name__)
    return JSONResponse({"detail": "Ошибка базы данных"}, status_code=500)


@app.get("/", include_in_schema=False)
def root():
    return {"service": "PulseNews API", "docs": "/api/docs", "health": "/api/health"}