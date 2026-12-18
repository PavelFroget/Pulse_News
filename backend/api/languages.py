from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.app.schemas import DatabaseId, LanguageCreate, LanguageOut, LanguageUpdate
from backend.app.security import require_admin
from backend.db.database import get_db
from backend.db.models import Language, News

router = APIRouter(prefix="/languages", tags=["Языки (CRUD)"])


@router.get("", response_model=List[LanguageOut])
def list_languages(db: Session = Depends(get_db)):
    return db.query(Language).order_by(Language.name).all()


@router.get("/{language_id}", response_model=LanguageOut)
def get_language(language_id: DatabaseId, db: Session = Depends(get_db)):
    language = db.query(Language).filter(Language.id == language_id).first()
    if not language:
        raise HTTPException(status_code=404, detail="Язык не найден")
    return language


@router.post("", response_model=LanguageOut, status_code=status.HTTP_201_CREATED)
def create_language(payload: LanguageCreate, db: Session = Depends(get_db), _=Depends(require_admin)):
    if db.query(Language).filter((Language.name == payload.name) | (Language.code == payload.code)).first():
        raise HTTPException(status_code=400, detail="Язык с таким названием или кодом уже существует")
    language = Language(**payload.model_dump())
    db.add(language)
    db.commit()
    db.refresh(language)
    return language


@router.put("/{language_id}", response_model=LanguageOut)
def update_language(language_id: DatabaseId, payload: LanguageUpdate, db: Session = Depends(get_db), _=Depends(require_admin)):
    language = db.query(Language).filter(Language.id == language_id).first()
    if not language:
        raise HTTPException(status_code=404, detail="Язык не найден")
    data = payload.model_dump(exclude_unset=True)
    new_name = data["name"] if data.get("name") is not None else language.name
    new_code = data["code"] if data.get("code") is not None else language.code
    duplicate = (
        db.query(Language)
        .filter(
            Language.id != language.id,
            (Language.name == new_name) | (Language.code == new_code),
        )
        .first()
    )
    if duplicate:
        raise HTTPException(status_code=400, detail="Язык с таким названием или кодом уже существует")
    for key, value in data.items():
        setattr(language, key, value)
    db.commit()
    db.refresh(language)
    return language


@router.delete("/{language_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_language(language_id: DatabaseId, db: Session = Depends(get_db), _=Depends(require_admin)):
    language = db.query(Language).filter(Language.id == language_id).first()
    if not language:
        raise HTTPException(status_code=404, detail="Язык не найден")
    if db.query(News).filter(News.language_code == language.code).count():
        raise HTTPException(status_code=409, detail="Язык используется в новостях")
    db.delete(language)
    db.commit()