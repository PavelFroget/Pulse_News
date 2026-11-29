from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.app.config import settings
from backend.db.database import get_db
from backend.db.models import Category, News, Source, Tag, User
from backend.ml_models.service import ml_circuit_breaker

router = APIRouter(tags=["Служебные"])


@router.get("/health")
def check_health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1")).scalar_one()
    return {
        "db": "up",
        "status": "ok",
        "version": settings.VERSION,
        "ml_status": ml_circuit_breaker.get_status()["state"],
        "news": db.query(News).count(),
        "sources": db.query(Source).count(),
        "users": db.query(User).count(),
        "categories": db.query(Category).count(),
        "tags": db.query(Tag).count(),
    }
