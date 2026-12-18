from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.app.schemas import DatabaseId, CategoryCreate, CategoryOut, CategoryUpdate
from backend.app.security import require_admin
from backend.db.database import get_db
from backend.db.models import Category, News

router = APIRouter(prefix="/categories", tags=["Категории (CRUD)"])


@router.get("", response_model=List[CategoryOut])
def list_categories(db: Session = Depends(get_db)):
    return db.query(Category).order_by(Category.id).all()


@router.get("/{category_id}", response_model=CategoryOut)
def get_category(category_id: DatabaseId, db: Session = Depends(get_db)):
    category = db.query(Category).filter(Category.id == category_id).first()
    if not category:
        raise HTTPException(status_code=404, detail="Категория не найдена")
    return category


@router.post("", response_model=CategoryOut, status_code=status.HTTP_201_CREATED)
def create_category(payload: CategoryCreate, db: Session = Depends(get_db), _=Depends(require_admin)):
    if db.query(Category).filter((Category.name == payload.name) | (Category.slug == payload.slug.lower())).first():
        raise HTTPException(status_code=409, detail="Категория с таким названием или slug уже существует")
    category = Category(name=payload.name, slug=payload.slug.lower())
    db.add(category)
    db.commit()
    db.refresh(category)
    return category


@router.put("/{category_id}", response_model=CategoryOut)
def update_category(category_id: DatabaseId, payload: CategoryUpdate, db: Session = Depends(get_db), _=Depends(require_admin)):
    category = db.query(Category).filter(Category.id == category_id).first()
    if not category:
        raise HTTPException(status_code=404, detail="Категория не найдена")
    data = payload.model_dump(exclude_unset=True)
    if "slug" in data and data["slug"]:
        data["slug"] = data["slug"].lower()
    new_name = data["name"] if data.get("name") is not None else category.name
    new_slug = data["slug"] if data.get("slug") is not None else category.slug
    duplicate = (
        db.query(Category)
        .filter(
            Category.id != category.id,
            (Category.name == new_name) | (Category.slug == new_slug),
        )
        .first()
    )
    if duplicate:
        raise HTTPException(status_code=409, detail="Категория с таким названием или slug уже существует")
    for key, value in data.items():
        setattr(category, key, value)
    db.commit()
    db.refresh(category)
    return category


@router.delete("/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_category(category_id: DatabaseId, db: Session = Depends(get_db), _=Depends(require_admin)):
    category = db.query(Category).filter(Category.id == category_id).first()
    if not category:
        raise HTTPException(status_code=404, detail="Категория не найдена")
    if db.query(News).filter(News.category_id == category_id).count():
        raise HTTPException(status_code=409, detail="Категория используется в новостях")
    db.delete(category)
    db.commit()