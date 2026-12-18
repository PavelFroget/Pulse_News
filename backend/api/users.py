import json
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from backend.app.schemas import (
    DatabaseId,
    NewsOut,
    SavedFilterCreate,
    SavedFilterOut,
    UserPreferencesOut,
    UserPreferencesUpdate,
)
from backend.app.security import ensure_owner, get_self_user
from backend.db.database import get_db
from backend.db.models import News, SavedFilter, User, UserPreference, ViewHistory

router = APIRouter(prefix="/users", tags=["Профиль пользователя"])


def _prefs(db: Session, user: User) -> UserPreference:
    pref = db.query(UserPreference).filter(UserPreference.user_id == user.id).first()
    if not pref:
        pref = UserPreference(user_id=user.id)
        db.add(pref)
    return pref


@router.get("/preferences", response_model=UserPreferencesOut)
def get_preferences(current_user: User = Depends(get_self_user), db: Session = Depends(get_db)):
    pref = _prefs(db, current_user)
    if pref in db.new:
        db.commit()
    return _preferences_out(current_user, pref)


def _preferences_out(current_user: User, pref: UserPreference):
    return UserPreferencesOut(
        user_id=current_user.id,
        muted_sources=json.loads(pref.muted_sources or "[]"),
        favorite_tags=json.loads(pref.favorite_tags or "[]"),
        favorite_categories=json.loads(pref.favorite_categories or "[]"),
        sensitive_categories_opt_in=pref.sensitive_categories_opt_in,
    )


@router.put("/preferences", response_model=UserPreferencesOut)
def update_preferences(
    payload: UserPreferencesUpdate,
    current_user: User = Depends(get_self_user),
    db: Session = Depends(get_db),
):
    ensure_owner(payload.user_id, current_user)
    pref = _prefs(db, current_user)
    if payload.favorite_tags is not None:
        if len(payload.favorite_tags) > 50:
            raise HTTPException(status_code=400, detail="Не более 50 активных тегов")
        pref.favorite_tags = json.dumps(payload.favorite_tags)
    if payload.favorite_categories is not None:
        pref.favorite_categories = json.dumps(payload.favorite_categories)
    if payload.muted_sources is not None:
        if len(payload.muted_sources) > 200:
            raise HTTPException(status_code=400, detail="Не более 200 скрытых источников")
        pref.muted_sources = json.dumps(payload.muted_sources)
    if payload.sensitive_categories_opt_in is not None:
        pref.sensitive_categories_opt_in = payload.sensitive_categories_opt_in
    db.commit()
    db.refresh(pref)
    return _preferences_out(current_user, pref)


@router.get("/history", response_model=List[NewsOut])
def get_history(
    limit: int = Query(50, ge=0),
    current_user: User = Depends(get_self_user),
    db: Session = Depends(get_db),
):
    safe_limit = max(0, min(limit, 200))
    rows = (
        db.query(ViewHistory)
        .join(ViewHistory.news)
        .filter(ViewHistory.user_id == current_user.id, News.content_status != "deleted")
        .order_by(desc(ViewHistory.viewed_at))
        .limit(safe_limit)
        .all()
    )
    seen = set()
    result = []
    for row in rows:
        if row.news_id in seen or not row.news:
            continue
        seen.add(row.news_id)
        result.append(NewsOut.model_validate(row.news))
    return result


@router.get("/saved-filters", response_model=List[SavedFilterOut])
def list_saved_filters(current_user: User = Depends(get_self_user), db: Session = Depends(get_db)):
    return (
        db.query(SavedFilter)
        .filter(SavedFilter.user_id == current_user.id)
        .order_by(desc(SavedFilter.created_at))
        .all()
    )


@router.post("/saved-filters", response_model=SavedFilterOut, status_code=status.HTTP_201_CREATED)
def create_saved_filter(
    payload: SavedFilterCreate,
    current_user: User = Depends(get_self_user),
    db: Session = Depends(get_db),
):
    ensure_owner(payload.user_id, current_user)
    if db.query(SavedFilter).filter(SavedFilter.user_id == current_user.id).count() >= 20:
        raise HTTPException(status_code=400, detail="Не более 20 сохранённых фильтров")
    item = SavedFilter(
        user_id=current_user.id,
        name=payload.name,
        filter_payload=json.dumps(payload.filter_payload, ensure_ascii=False),
        notifications_enabled=payload.notifications_enabled,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.delete("/saved-filters/{filter_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_saved_filter(
    filter_id: DatabaseId,
    current_user: User = Depends(get_self_user),
    db: Session = Depends(get_db),
):
    item = db.get(SavedFilter, filter_id)
    if not item:
        raise HTTPException(status_code=404, detail="Фильтр не найден")
    if item.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Недостаточно прав")
    db.delete(item)
    db.commit()
