from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.app.schemas import DatabaseId, SourceCreate, SourceOut, SourceUpdate
from backend.app.security import require_admin
from backend.db.database import get_db
from backend.db.models import News, Source

router = APIRouter(prefix="/sources", tags=["Источники данных"])


@router.get("", response_model=List[SourceOut])
def list_sources(db: Session = Depends(get_db)):
    return db.query(Source).order_by(Source.name).all()


@router.get("/{source_id}", response_model=SourceOut)
def get_source(source_id: DatabaseId, db: Session = Depends(get_db)):
    source = db.query(Source).filter(Source.id == source_id).first()
    if not source:
        raise HTTPException(status_code=404, detail="Источник не найден")
    return source


@router.post("", response_model=SourceOut, status_code=status.HTTP_201_CREATED)
def create_source(payload: SourceCreate, db: Session = Depends(get_db), _=Depends(require_admin)):
    if db.query(Source).filter(Source.url == payload.url).first():
        raise HTTPException(status_code=400, detail="Источник с таким URL уже зарегистрирован")
    if not payload.legal_consent_flag:
        raise HTTPException(status_code=400, detail="Источник нельзя активировать без юридического согласия")
    source = Source(**payload.model_dump())
    db.add(source)
    db.commit()
    db.refresh(source)
    return source


@router.put("/{source_id}", response_model=SourceOut)
def update_source(source_id: DatabaseId, payload: SourceUpdate, db: Session = Depends(get_db), _=Depends(require_admin)):
    source = db.query(Source).filter(Source.id == source_id).first()
    if not source:
        raise HTTPException(status_code=404, detail="Источник не найден")
    data = payload.model_dump(exclude_unset=True)
    new_url = data["url"] if data.get("url") is not None else source.url
    if "url" in data and data["url"] is not None:
        duplicate = (
            db.query(Source)
            .filter(Source.id != source.id, Source.url == new_url)
            .first()
        )
        if duplicate:
            raise HTTPException(status_code=400, detail="Источник с таким URL уже зарегистрирован")
    new_consent = (
        data["legal_consent_flag"]
        if data.get("legal_consent_flag") is not None
        else source.legal_consent_flag
    )
    new_status = data["status"] if data.get("status") is not None else source.status
    if new_status == "active" and not new_consent:
        raise HTTPException(status_code=400, detail="Источник нельзя активировать без юридического согласия")
    for key, value in data.items():
        setattr(source, key, value)
    db.commit()
    db.refresh(source)
    return source


@router.delete("/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_source(
    source_id: DatabaseId,
    cascade: bool = True,
    db: Session = Depends(get_db),
    _=Depends(require_admin),
):
    source = db.query(Source).filter(Source.id == source_id).first()
    if not source:
        raise HTTPException(status_code=404, detail="Источник не найден")

    news_items = db.query(News).filter(News.source_id == source_id).all()
    if news_items:
        if not cascade:
            raise HTTPException(
                status_code=409,
                detail=f"Нельзя удалить источник: у него есть {len(news_items)} материалов. Включите каскадное удаление.",
            )
        for item in news_items:
            db.delete(item)
        db.flush()

    db.delete(source)
    db.commit()


@router.post("/{source_id}/parse")
def parse_source_now(source_id: DatabaseId, db: Session = Depends(get_db), _=Depends(require_admin)):
    source = db.query(Source).filter(Source.id == source_id).first()
    if not source:
        raise HTTPException(status_code=404, detail="Источник не найден")
    from backend.parsers.runner import parse_source_by_id

    result = parse_source_by_id(source_id, db=db)
    return result