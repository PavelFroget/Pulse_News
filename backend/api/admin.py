from datetime import datetime, timedelta
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.app.schemas import DatabaseId, AdminStats, AdminUserUpdate, UserOut
from backend.app.security import require_admin
from backend.db.database import get_db
from backend.db.models import (
    Bookmark,
    Category,
    News,
    Role,
    Source,
    Tag,
    User,
)

router = APIRouter(prefix="/admin", tags=["Администрирование"])


@router.get("/stats", response_model=AdminStats)
def get_stats(db: Session = Depends(get_db), _=Depends(require_admin)):
    today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    last_parse = db.query(func.max(Source.last_parsed_at)).scalar()
    return AdminStats(
        news_total=db.query(News).filter(News.content_status != "deleted").count(),
        news_published_today=db.query(News).filter(News.published_at >= today_start).count(),
        sources_total=db.query(Source).count(),
        sources_active=db.query(Source).filter(Source.status == "active").count(),
        users_total=db.query(User).count(),
        categories_total=db.query(Category).count(),
        tags_total=db.query(Tag).count(),
        bookmarks_total=db.query(Bookmark).count(),
        views_total=db.query(func.coalesce(func.sum(News.views_count), 0)).scalar(),
        last_parse_at=last_parse,
    )


@router.get("/users", response_model=List[UserOut])
def list_users(db: Session = Depends(get_db), _=Depends(require_admin)):
    return db.query(User).order_by(User.id).all()


@router.put("/users/{user_id}", response_model=UserOut)
def update_user(
    user_id: DatabaseId,
    payload: AdminUserUpdate,
    db: Session = Depends(get_db),
    _=Depends(require_admin),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Пользователь не найден")

    role = None
    if payload.role is not None:
        role = db.query(Role).filter(Role.name == payload.role).first()
        if not role:
            raise HTTPException(status_code=400, detail="Неизвестная роль")
    if payload.status is not None and payload.status not in {"active", "inactive", "banned"}:
        raise HTTPException(status_code=400, detail="Недопустимый статус")

    target_role = role or user.role
    target_status = payload.status if payload.status is not None else user.status
    currently_active_admin = bool(
        user.role and user.role.name == "admin" and user.status == "active"
    )
    remains_active_admin = bool(
        target_role and target_role.name == "admin" and target_status == "active"
    )
    if currently_active_admin and not remains_active_admin:
        other_admins = (
            db.query(User)
            .join(Role)
            .filter(Role.name == "admin", User.status == "active", User.id != user.id)
            .count()
        )
        if other_admins == 0:
            raise HTTPException(
                status_code=400,
                detail="Нельзя понизить или заблокировать последнего активного администратора",
            )

    if role is not None:
        user.role_id = role.id
    if payload.status is not None:
        user.status = payload.status

    db.commit()
    db.refresh(user)
    return user


@router.post("/parse")
def run_parsers(db: Session = Depends(get_db), _=Depends(require_admin)):
    from backend.services.parse_runs import start_parse_run

    return start_parse_run()


@router.post("/parse/step")
def step_parser_run(_=Depends(require_admin)):
    from backend.services.parse_runs import step_parse_run

    return step_parse_run()


@router.get("/parse/status")
def get_parse_run_status(db: Session = Depends(get_db), _=Depends(require_admin)):
    from backend.services.parse_runs import latest_parse_run

    return latest_parse_run(db)


@router.get("/sources/health")
def sources_health(db: Session = Depends(get_db), _=Depends(require_admin)):
    now = datetime.utcnow()
    result = []
    for source in db.query(Source).order_by(Source.name).all():
        stale = (
            source.last_parsed_at is None
            or source.last_parsed_at < now - timedelta(minutes=max(source.parse_frequency, 5) * 2)
        )
        result.append(
            {
                "id": source.id,
                "name": source.name,
                "type": source.type,
                "status": source.status,
                "last_parsed_at": source.last_parsed_at,
                "is_stale": stale,
            }
        )
    return result