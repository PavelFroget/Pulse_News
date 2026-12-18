import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api import admin, auth, bookmarks, categories, languages, ml, news, parser, regions, sources, tags, users
from backend.app.config import settings
from backend.db.database import SessionLocal, init_db
from backend.db.models import Category, News, Source, Tag, User
from backend.ml_models.service import ml_circuit_breaker

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

scheduler = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global scheduler
    init_db()

    if settings.SEED_ON_START:
        from backend.db.seed import seed_database

        db = SessionLocal()
        try:
            stats = seed_database(db)
            logging.getLogger("pulsenews").info("Database seed: %s", stats)
        finally:
            db.close()

    if settings.ENABLE_SCHEDULER:
        from backend.parsers.scheduler import start_scheduler

        scheduler = start_scheduler()

    yield

    if scheduler:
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
    allow_credentials=settings.cors_allow_credentials,
    allow_methods=["*"],
    allow_headers=["*"],
)

for router in (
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


@app.get("/api/health", tags=["Служебные"])
def health():
    db = SessionLocal()
    try:
        return {
            "status": "ok",
            "version": settings.VERSION,
            "ml_status": ml_circuit_breaker.get_status()["state"],
            "news": db.query(News).count(),
            "sources": db.query(Source).count(),
            "users": db.query(User).count(),
            "categories": db.query(Category).count(),
            "tags": db.query(Tag).count(),
        }
    finally:
        db.close()


@app.get("/", include_in_schema=False)
def root():
    return {"service": "PulseNews API", "docs": "/api/docs", "health": "/api/health"}