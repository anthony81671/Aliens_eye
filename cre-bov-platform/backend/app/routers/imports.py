"""CSV import endpoints: parse, match-or-create properties, insert records."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .. import schemas
from ..audit import log_action
from ..auth import get_current_user
from ..database import get_db
from ..models import Availability, DataSource, Lease, LeaseComp, Property, SaleComp, User
from ..services import importer, matching

router = APIRouter(prefix="/api/import", tags=["imports"])

# pg_trgm candidate search: cheap DB-side prefilter; the final match decision
# uses matching.match_score in-process so the rules stay consistent and tested.
_CANDIDATE_SQL = text(
    """
    SELECT id
    FROM properties
    WHERE organization_id = :org_id
      AND similarity(
            address_line_1 || ' ' || COALESCE(city, '') || ' ' || COALESCE(state, ''),
            :address
          ) > 0.3
    ORDER BY similarity(
            address_line_1 || ' ' || COALESCE(city, '') || ' ' || COALESCE(state, ''),
            :address
          ) DESC
    LIMIT 5
    """
)


def _match_or_create_property(db: Session, user: User, row: dict, source: DataSource) -> tuple[Property, str]:
    """Return (property, outcome) where outcome is 'match', 'review', or 'new'."""
    full_address = " ".join(filter(None, [row["address"], row.get("city"), row.get("state")]))
    candidate_ids = db.scalars(
        _CANDIDATE_SQL, {"org_id": str(user.organization_id), "address": full_address}
    ).all()

    best: Property | None = None
    best_score = 0.0
    for cid in candidate_ids:
        candidate = db.get(Property, cid)
        score = matching.match_score(
            row["address"], candidate.address_line_1,
            row.get("city"), candidate.city,
            row.get("state"), candidate.state,
        )
        if score > best_score:
            best, best_score = candidate, score

    outcome = matching.classify_match(best_score)
    if outcome in ("match", "review") and best is not None:
        return best, outcome

    prop = Property(
        organization_id=user.organization_id,
        source_id=source.id,
        property_name=row.get("property_name"),
        address_line_1=row["address"],
        city=row.get("city"),
        state=row.get("state"),
        property_type=row.get("property_type"),
        building_class=row.get("building_class"),
        building_area_sf=row.get("building_area_sf"),
    )
    db.add(prop)
    db.flush()
    return prop, "new"


def _get_source(db: Session, user: User, name: str | None, kind: str) -> DataSource:
    source_name = name or "Internal"
    source = db.scalar(
        select(DataSource).where(
            DataSource.organization_id == user.organization_id,
            DataSource.name == source_name,
            DataSource.source_type == kind,
        )
    )
    if source is None:
        source = DataSource(organization_id=user.organization_id, name=source_name, source_type=kind)
        db.add(source)
        db.flush()
    return source


async def _read_upload(file: UploadFile) -> bytes:
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")
    return content


def _import_result(rows, errors, outcomes) -> schemas.ImportResult:
    return schemas.ImportResult(
        imported=len(rows),
        matched_properties=sum(1 for o in outcomes if o == "match"),
        created_properties=sum(1 for o in outcomes if o == "new"),
        review_queue=sum(1 for o in outcomes if o == "review"),
        errors=errors,
    )


@router.post("/lease-comps", response_model=schemas.ImportResult)
async def import_lease_comps(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    rows, errors = importer.parse_csv(await _read_upload(file), "lease_comps")
    outcomes = []
    for row in rows:
        source = _get_source(db, user, row.get("source"), "lease_comp_csv")
        prop, outcome = _match_or_create_property(db, user, row, source)
        outcomes.append(outcome)
        lease = Lease(
            property_id=prop.id,
            transaction_type=row.get("transaction_type"),
            execution_date=row["lease_date"],
            lease_term_months=int(row["lease_term_months"]) if row.get("lease_term_months") else None,
            area_sf=row["area_sf"],
            starting_rent_psf=row["rent_psf"],
            rent_structure=row.get("rent_type"),
            source_id=source.id,
        )
        db.add(lease)
        db.flush()
        db.add(LeaseComp(property_id=prop.id, lease_id=lease.id, analyst_notes=row.get("concessions")))
    log_action(db, user, "lease_comp", None, "import", new_value={"rows": len(rows), "errors": len(errors)})
    db.commit()
    return _import_result(rows, errors, outcomes)


@router.post("/sale-comps", response_model=schemas.ImportResult)
async def import_sale_comps(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    rows, errors = importer.parse_csv(await _read_upload(file), "sale_comps")
    outcomes = []
    for row in rows:
        source = _get_source(db, user, row.get("source"), "sale_comp_csv")
        prop, outcome = _match_or_create_property(db, user, row, source)
        outcomes.append(outcome)
        db.add(
            SaleComp(
                property_id=prop.id,
                sale_date=row["sale_date"],
                sale_price=row["sale_price"],
                sale_price_psf=row.get("sale_price_psf"),
                cap_rate=row.get("cap_rate"),
                building_area_sf=row.get("building_area_sf"),
                occupancy_percent=row.get("occupancy_percent"),
                buyer_name=row.get("buyer"),
                seller_name=row.get("seller"),
                source_id=source.id,
            )
        )
    log_action(db, user, "sale_comp", None, "import", new_value={"rows": len(rows), "errors": len(errors)})
    db.commit()
    return _import_result(rows, errors, outcomes)


@router.post("/availability", response_model=schemas.ImportResult)
async def import_availability(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    rows, errors = importer.parse_csv(await _read_upload(file), "availability")
    outcomes = []
    for row in rows:
        source = _get_source(db, user, None, "availability_csv")
        prop, outcome = _match_or_create_property(db, user, row, source)
        outcomes.append(outcome)
        db.add(
            Availability(
                property_id=prop.id,
                record_date=row["record_date"],
                area_sf=row.get("area_sf"),
                asking_rent_psf=row.get("asking_rent_psf"),
                rent_type=row.get("rent_type"),
                status=row.get("status"),
                available_date=row.get("available_date"),
                source_id=source.id,
            )
        )
    log_action(db, user, "availability", None, "import", new_value={"rows": len(rows), "errors": len(errors)})
    db.commit()
    return _import_result(rows, errors, outcomes)
