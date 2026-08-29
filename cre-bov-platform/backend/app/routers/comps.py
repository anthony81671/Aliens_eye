"""Comp search, geographic (PostGIS) nearby lookup, and ranking."""

from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, text
from sqlalchemy.orm import Session, joinedload

from .. import schemas
from ..auth import get_current_user
from ..database import get_db
from ..models import Lease, LeaseComp, Property, SaleComp, User
from ..services.ranking import RankingWeights, haversine_miles, rank_comp, size_difference_percent

router = APIRouter(prefix="/api/comps", tags=["comps"])

_NEARBY_SQL = text(
    """
    SELECT id,
           property_name,
           address_line_1,
           city,
           state,
           latitude,
           longitude,
           ST_Distance(geom, ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography) / 1609.344
               AS distance_miles
    FROM properties
    WHERE organization_id = :org_id
      AND geom IS NOT NULL
      AND ST_DWithin(geom, ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography, :radius_m)
    ORDER BY distance_miles
    LIMIT :limit
    """
)


@router.get("/leases", response_model=list[schemas.LeaseCompOut])
def search_lease_comps(
    property_type: str | None = None,
    city: str | None = None,
    state: str | None = None,
    min_area_sf: float | None = None,
    max_area_sf: float | None = None,
    limit: int = Query(50, le=500),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    stmt = (
        select(LeaseComp)
        .join(Property, LeaseComp.property_id == Property.id)
        .options(joinedload(LeaseComp.property))
        .where(Property.organization_id == user.organization_id)
    )
    if property_type:
        stmt = stmt.where(Property.property_type == property_type)
    if city:
        stmt = stmt.where(Property.city.ilike(city))
    if state:
        stmt = stmt.where(Property.state.ilike(state))
    if min_area_sf is not None or max_area_sf is not None:
        stmt = stmt.join(Lease, LeaseComp.lease_id == Lease.id)
        if min_area_sf is not None:
            stmt = stmt.where(Lease.area_sf >= min_area_sf)
        if max_area_sf is not None:
            stmt = stmt.where(Lease.area_sf <= max_area_sf)
    return db.scalars(stmt.limit(limit)).unique().all()


@router.get("/sales", response_model=list[schemas.SaleCompOut])
def search_sale_comps(
    property_type: str | None = None,
    city: str | None = None,
    state: str | None = None,
    min_price: float | None = None,
    max_price: float | None = None,
    min_cap_rate: float | None = None,
    max_cap_rate: float | None = None,
    sold_after: date | None = None,
    limit: int = Query(50, le=500),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    stmt = (
        select(SaleComp)
        .join(Property, SaleComp.property_id == Property.id)
        .options(joinedload(SaleComp.property))
        .where(Property.organization_id == user.organization_id)
    )
    if property_type:
        stmt = stmt.where(Property.property_type == property_type)
    if city:
        stmt = stmt.where(Property.city.ilike(city))
    if state:
        stmt = stmt.where(Property.state.ilike(state))
    if min_price is not None:
        stmt = stmt.where(SaleComp.sale_price >= min_price)
    if max_price is not None:
        stmt = stmt.where(SaleComp.sale_price <= max_price)
    if min_cap_rate is not None:
        stmt = stmt.where(SaleComp.cap_rate >= min_cap_rate)
    if max_cap_rate is not None:
        stmt = stmt.where(SaleComp.cap_rate <= max_cap_rate)
    if sold_after is not None:
        stmt = stmt.where(SaleComp.sale_date >= sold_after)
    return db.scalars(stmt.order_by(SaleComp.sale_date.desc()).limit(limit)).unique().all()


@router.get("/nearby", response_model=list[schemas.NearbyComp])
def nearby_properties(
    latitude: float,
    longitude: float,
    radius_miles: float = Query(3.0, gt=0, le=100),
    limit: int = Query(25, le=200),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    rows = db.execute(
        _NEARBY_SQL,
        {
            "org_id": str(user.organization_id),
            "lat": latitude,
            "lon": longitude,
            "radius_m": radius_miles * 1609.344,
            "limit": limit,
        },
    ).mappings()
    return [
        schemas.NearbyComp(
            property_id=r["id"],
            property_name=r["property_name"],
            address_line_1=r["address_line_1"],
            city=r["city"],
            state=r["state"],
            latitude=r["latitude"],
            longitude=r["longitude"],
            distance_miles=round(r["distance_miles"], 2),
        )
        for r in rows
    ]


@router.post("/rank", response_model=list[schemas.RankedComp])
def rank_comps(
    payload: schemas.RankRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    subject = db.get(Property, payload.subject_property_id)
    if subject is None or subject.organization_id != user.organization_id:
        raise HTTPException(status_code=404, detail="Subject property not found")

    weights = RankingWeights(**payload.weights) if payload.weights else RankingWeights()
    today = date.today()
    results: list[schemas.RankedComp] = []

    for comp_id in payload.comp_ids:
        prop: Property | None = None
        comp_area: float | None = None
        comp_date: date | None = None

        if payload.comp_type == "sale":
            comp = db.get(SaleComp, comp_id)
            if comp:
                prop = db.get(Property, comp.property_id) if comp.property_id else None
                comp_area = float(comp.building_area_sf) if comp.building_area_sf else None
                comp_date = comp.sale_date
        else:
            comp = db.get(LeaseComp, comp_id)
            if comp:
                prop = db.get(Property, comp.property_id) if comp.property_id else None
                lease = db.get(Lease, comp.lease_id) if comp.lease_id else None
                if lease:
                    comp_area = float(lease.area_sf) if lease.area_sf else None
                    comp_date = lease.execution_date

        if comp is None or prop is None or prop.organization_id != user.organization_id:
            continue

        distance = None
        if None not in (subject.latitude, subject.longitude, prop.latitude, prop.longitude):
            distance = haversine_miles(subject.latitude, subject.longitude, prop.latitude, prop.longitude)

        subject_area = float(subject.building_area_sf) if subject.building_area_sf else None
        size_diff = (
            size_difference_percent(subject_area, comp_area)
            if subject_area and comp_area
            else 0.0
        )
        age_diff = (
            abs((subject.year_built or 0) - (prop.year_built or 0))
            if subject.year_built and prop.year_built
            else 0.0
        )
        months_old = ((today - comp_date).days / 30.44) if comp_date else 0.0
        same_type = bool(
            subject.property_type
            and prop.property_type
            and subject.property_type.lower() == prop.property_type.lower()
        )
        same_submarket = bool(
            subject.city and prop.city and subject.city.lower() == prop.city.lower()
        )
        quality = float(prop.data_quality_score or 0)

        factors = {
            "distance_miles": round(distance, 2) if distance is not None else None,
            "size_difference_percent": round(size_diff, 1),
            "age_difference_years": age_diff,
            "date_age_months": round(months_old, 1),
            "same_submarket": same_submarket,
            "same_property_type": same_type,
            "quality_score": quality,
        }
        score = rank_comp(
            distance_miles=distance if distance is not None else 100.0,
            size_difference_percent=size_diff,
            age_difference_years=age_diff,
            date_age_months=months_old,
            same_submarket=same_submarket,
            same_property_type=same_type,
            quality_score=quality,
            weights=weights,
        )
        results.append(
            schemas.RankedComp(
                comp_id=comp_id,
                score=score,
                distance_miles=factors["distance_miles"],
                factors=factors,
            )
        )

    results.sort(key=lambda r: r.score, reverse=True)
    return results
