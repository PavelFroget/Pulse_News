import csv
import io
import json
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from backend.app.schemas import DatabaseId, BookmarkCreate, BookmarkOut, NewsOut
from backend.app.security import ensure_owner, get_self_user
from backend.db.database import get_db
from backend.db.models import Bookmark, News, User

router = APIRouter(prefix="/bookmarks", tags=["Закладки"])


@router.get("", response_model=List[BookmarkOut])
def list_bookmarks(current_user: User = Depends(get_self_user), db: Session = Depends(get_db)):
    rows = (
        db.query(Bookmark)
        .join(Bookmark.news)
        .filter(Bookmark.user_id == current_user.id, News.content_status != "deleted")
        .order_by(desc(Bookmark.created_at))
        .all()
    )
    result = []
    for row in rows:
        news = NewsOut.model_validate(row.news)
        news.is_bookmarked = True
        result.append(
            BookmarkOut(id=row.id, news_id=row.news_id, news=news, created_at=row.created_at)
        )
    return result


@router.post("", status_code=status.HTTP_201_CREATED)
def add_bookmark(
    payload: BookmarkCreate,
    current_user: User = Depends(get_self_user),
    db: Session = Depends(get_db),
):
    ensure_owner(payload.user_id, current_user)
    news = db.query(News).filter(News.id == payload.news_id).first()
    if not news or news.deleted:
        raise HTTPException(status_code=404, detail="Новость не найдена")
    existing = (
        db.query(Bookmark)
        .filter(Bookmark.user_id == current_user.id, Bookmark.news_id == payload.news_id)
        .first()
    )
    if existing:
        return {"message": "Новость уже в закладках", "id": existing.id, "created": False}

    total = db.query(Bookmark).filter(Bookmark.user_id == current_user.id).count()
    if total >= 1000:
        raise HTTPException(status_code=409, detail="Достигнут лимит 1000 закладок")

    bookmark = Bookmark(user_id=current_user.id, news_id=payload.news_id)
    db.add(bookmark)
    db.commit()
    db.refresh(bookmark)
    return {"message": "Добавлено в закладки", "id": bookmark.id, "created": True}


@router.delete("/{news_id}", status_code=status.HTTP_200_OK)
def remove_bookmark(
    news_id: DatabaseId,
    current_user: User = Depends(get_self_user),
    db: Session = Depends(get_db),
):
    bookmark = (
        db.query(Bookmark)
        .filter(Bookmark.user_id == current_user.id, Bookmark.news_id == news_id)
        .first()
    )
    if not bookmark:
        raise HTTPException(status_code=404, detail="Закладка не найдена")
    db.delete(bookmark)
    db.commit()
    return {"message": "Удалено из закладок"}


@router.get("/export")
def export_bookmarks(
    format: str = "json",
    current_user: User = Depends(get_self_user),
    db: Session = Depends(get_db),
):
    role = current_user.role.name if current_user.role else "user"
    if role not in {"premium", "admin"}:
        raise HTTPException(status_code=403, detail="Экспорт доступен на тарифах Premium и Admin")

    rows = (
        db.query(Bookmark)
        .join(Bookmark.news)
        .filter(Bookmark.user_id == current_user.id, News.content_status != "deleted")
        .order_by(desc(Bookmark.created_at))
        .limit(1000)
        .all()
    )
    data = [
        {
            "id": row.news.id,
            "title": row.news.title,
            "snippet": row.news.snippet,
            "source": row.news.source.name if row.news.source else "",
            "category": row.news.category.name if row.news.category else "",
            "url": row.news.original_url,
            "published_at": row.news.published_at.isoformat() if row.news.published_at else "",
            "saved_at": row.created_at.isoformat(),
        }
        for row in rows
    ]

    if format.lower() == "csv":
        buffer = io.StringIO()
        writer = csv.DictWriter(
            buffer,
            fieldnames=["id", "title", "snippet", "source", "category", "url", "published_at", "saved_at"],
        )
        writer.writeheader()
        writer.writerows(data)
        return Response(
            content="\ufeff" + buffer.getvalue(),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": "attachment; filename=bookmarks.csv"},
        )

    return Response(
        content=json.dumps(data, ensure_ascii=False, indent=2),
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=bookmarks.json"},
    )
