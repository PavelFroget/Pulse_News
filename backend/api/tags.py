from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.app.idempotency import RequestKey, idempotent
from backend.app.schemas import DatabaseId, TagCreate, TagOut, TagUpdate
from backend.app.security import require_admin
from backend.db.database import get_db
from backend.db.models import Tag

router = APIRouter(prefix="/tags", tags=["Теги (CRUD)"])


@router.get("", response_model=List[TagOut])
def list_tags(db: Session = Depends(get_db)):
    return db.query(Tag).order_by(Tag.name).all()


@router.get("/{tag_id}", response_model=TagOut)
def get_tag(tag_id: DatabaseId, db: Session = Depends(get_db)):
    tag = db.query(Tag).filter(Tag.id == tag_id).first()
    if not tag:
        raise HTTPException(status_code=404, detail="Тег не найден")
    return tag


@router.post("", response_model=TagOut, status_code=status.HTTP_201_CREATED)
@idempotent(TagOut)
def create_tag(payload: TagCreate, request_key: RequestKey, db: Session = Depends(get_db), actor=Depends(require_admin)):
    if db.query(Tag).filter((Tag.name == payload.name) | (Tag.slug == payload.slug.lower())).first():
        raise HTTPException(status_code=400, detail="Тег с таким названием или slug уже существует")
    tag = Tag(name=payload.name, slug=payload.slug.lower(), is_system=payload.is_system)
    db.add(tag)
    db.flush()
    db.refresh(tag)
    return tag


@router.put("/{tag_id}", response_model=TagOut)
def update_tag(tag_id: DatabaseId, payload: TagUpdate, db: Session = Depends(get_db), _=Depends(require_admin)):
    tag = db.query(Tag).filter(Tag.id == tag_id).first()
    if not tag:
        raise HTTPException(status_code=404, detail="Тег не найден")
    data = payload.model_dump(exclude_unset=True)
    if "slug" in data and data["slug"]:
        data["slug"] = data["slug"].lower()
    new_name = data["name"] if data.get("name") is not None else tag.name
    new_slug = data["slug"] if data.get("slug") is not None else tag.slug
    duplicate = (
        db.query(Tag)
        .filter(
            Tag.id != tag.id,
            (Tag.name == new_name) | (Tag.slug == new_slug),
        )
        .first()
    )
    if duplicate:
        raise HTTPException(status_code=400, detail="Тег с таким названием или slug уже существует")
    for key, value in data.items():
        setattr(tag, key, value)
    db.commit()
    db.refresh(tag)
    return tag


@router.delete("/{tag_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_tag(tag_id: DatabaseId, db: Session = Depends(get_db), _=Depends(require_admin)):
    tag = db.query(Tag).filter(Tag.id == tag_id).first()
    if not tag:
        raise HTTPException(status_code=404, detail="Тег не найден")
    db.delete(tag)
    db.commit()