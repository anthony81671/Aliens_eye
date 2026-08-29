import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .. import schemas
from ..audit import log_action
from ..auth import get_current_user
from ..database import get_db
from ..models import Property, User

router = APIRouter(prefix="/api/properties", tags=["properties"])


def get_org_property(property_id: uuid.UUID, db: Session, user: User) -> Property:
    prop = db.get(Property, property_id)
    if prop is None or prop.organization_id != user.organization_id:
        raise HTTPException(status_code=404, detail="Property not found")
    return prop


@router.get("", response_model=list[schemas.PropertyOut])
def list_properties(
    q: str | None = Query(None, description="Search name/address/city"),
    property_type: str | None = None,
    city: str | None = None,
    state: str | None = None,
    limit: int = Query(50, le=500),
    offset: int = 0,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    stmt = select(Property).where(Property.organization_id == user.organization_id)
    if q:
        pattern = f"%{q}%"
        stmt = stmt.where(
            or_(
                Property.property_name.ilike(pattern),
                Property.address_line_1.ilike(pattern),
                Property.city.ilike(pattern),
            )
        )
    if property_type:
        stmt = stmt.where(Property.property_type == property_type)
    if city:
        stmt = stmt.where(Property.city.ilike(city))
    if state:
        stmt = stmt.where(Property.state.ilike(state))
    stmt = stmt.order_by(Property.created_at.desc()).limit(limit).offset(offset)
    return db.scalars(stmt).all()


@router.post("", response_model=schemas.PropertyOut, status_code=201)
def create_property(
    payload: schemas.PropertyCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    prop = Property(organization_id=user.organization_id, **payload.model_dump())
    db.add(prop)
    db.flush()
    log_action(db, user, "property", prop.id, "create", new_value=payload.model_dump(mode="json"))
    db.commit()
    return prop


@router.get("/{property_id}", response_model=schemas.PropertyOut)
def get_property(
    property_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return get_org_property(property_id, db, user)


@router.put("/{property_id}", response_model=schemas.PropertyOut)
def update_property(
    property_id: uuid.UUID,
    payload: schemas.PropertyUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    prop = get_org_property(property_id, db, user)
    changes = payload.model_dump(exclude_unset=True)
    old = {k: getattr(prop, k) for k in changes}
    for key, value in changes.items():
        setattr(prop, key, value)
    log_action(
        db, user, "property", prop.id, "update",
        old_value={k: str(v) for k, v in old.items()},
        new_value={k: str(v) for k, v in changes.items()},
    )
    db.commit()
    return prop
