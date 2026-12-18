from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.app.idempotency import RequestKey, idempotent
from backend.app.schemas import DatabaseId, RegionCreate, RegionOut, RegionUpdate
from backend.app.security import require_admin
from backend.db.database import get_db
from backend.db.models import News, Region

router = APIRouter(prefix="/regions", tags=["Регионы (CRUD)"])


@router.get("", response_model=List[RegionOut])
def list_regions(db: Session = Depends(get_db)):
    return db.query(Region).order_by(Region.name).all()


@router.get("/{region_id}", response_model=RegionOut)
def get_region(region_id: DatabaseId, db: Session = Depends(get_db)):
    region = db.query(Region).filter(Region.id == region_id).first()
    if not region:
        raise HTTPException(status_code=404, detail="Регион не найден")
    return region


@router.post("", response_model=RegionOut, status_code=status.HTTP_201_CREATED)
@idempotent(RegionOut)
def create_region(payload: RegionCreate, request_key: RequestKey, db: Session = Depends(get_db), actor=Depends(require_admin)):
    if db.query(Region).filter((Region.name == payload.name) | (Region.code == payload.code)).first():
        raise HTTPException(status_code=400, detail="Регион с таким названием или кодом уже существует")
    region = Region(**payload.model_dump())
    db.add(region)
    db.flush()
    db.refresh(region)
    return region


@router.put("/{region_id}", response_model=RegionOut)
def update_region(region_id: DatabaseId, payload: RegionUpdate, db: Session = Depends(get_db), _=Depends(require_admin)):
    region = db.query(Region).filter(Region.id == region_id).first()
    if not region:
        raise HTTPException(status_code=404, detail="Регион не найден")
    data = payload.model_dump(exclude_unset=True)
    new_name = data["name"] if data.get("name") is not None else region.name
    new_code = data["code"] if data.get("code") is not None else region.code
    duplicate = (
        db.query(Region)
        .filter(
            Region.id != region.id,
            (Region.name == new_name) | (Region.code == new_code),
        )
        .first()
    )
    if duplicate:
        raise HTTPException(status_code=400, detail="Регион с таким названием или кодом уже существует")
    for key, value in data.items():
        setattr(region, key, value)
    db.commit()
    db.refresh(region)
    return region


@router.delete("/{region_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_region(region_id: DatabaseId, db: Session = Depends(get_db), _=Depends(require_admin)):
    region = db.query(Region).filter(Region.id == region_id).first()
    if not region:
        raise HTTPException(status_code=404, detail="Регион не найден")
    if db.query(News).filter(News.region_id == region_id).count():
        raise HTTPException(status_code=409, detail="Регион используется в новостях")
    db.delete(region)
    db.commit()