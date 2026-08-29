"""BOV project workflow: comps selection, valuation runs, narrative, PDF."""

from __future__ import annotations

import io
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import schemas
from ..audit import log_action
from ..auth import get_current_user
from ..database import get_db
from ..models import (
    Availability,
    BovComp,
    BovProject,
    Lease,
    LeaseComp,
    Property,
    ReportVersion,
    SaleComp,
    User,
    ValuationAssumptions,
    ValuationResult,
)
from ..services import valuation
from ..services.pdf_report import ReportData, generate_bov_pdf

router = APIRouter(prefix="/api/bov-projects", tags=["bov"])

REPORTS_DIR = Path("generated_reports")


def _get_project(project_id: uuid.UUID, db: Session, user: User) -> BovProject:
    project = db.get(BovProject, project_id)
    if project is None or project.organization_id != user.organization_id:
        raise HTTPException(status_code=404, detail="BOV project not found")
    return project


@router.post("", response_model=schemas.BovProjectOut, status_code=201)
def create_project(
    payload: schemas.BovProjectCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    subject = db.get(Property, payload.subject_property_id)
    if subject is None or subject.organization_id != user.organization_id:
        raise HTTPException(status_code=404, detail="Subject property not found")

    project = BovProject(
        organization_id=user.organization_id,
        created_by=user.id,
        subject_property_id=payload.subject_property_id,
        project_name=payload.project_name,
        client_name=payload.client_name,
        broker_name=payload.broker_name,
    )
    if payload.valuation_date:
        project.valuation_date = payload.valuation_date
    db.add(project)
    db.flush()
    log_action(db, user, "bov_project", project.id, "create", new_value={"name": payload.project_name})
    db.commit()
    return project


@router.get("/{project_id}", response_model=schemas.BovProjectOut)
def get_project(
    project_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return _get_project(project_id, db, user)


@router.put("/{project_id}", response_model=schemas.BovProjectOut)
def update_project(
    project_id: uuid.UUID,
    payload: schemas.BovProjectUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    project = _get_project(project_id, db, user)
    changes = payload.model_dump(exclude_unset=True)
    for key, value in changes.items():
        setattr(project, key, value)
    log_action(db, user, "bov_project", project.id, "update",
               new_value={k: str(v) for k, v in changes.items()})
    db.commit()
    return project


@router.post("/{project_id}/select-comps")
def select_comps(
    project_id: uuid.UUID,
    payload: schemas.SelectCompsRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    project = _get_project(project_id, db, user)

    # Replace the current selection with the submitted one.
    for existing in db.scalars(select(BovComp).where(BovComp.bov_project_id == project.id)):
        db.delete(existing)

    count = 0
    for comp_id in payload.lease_comp_ids:
        if db.get(LeaseComp, comp_id) is None:
            raise HTTPException(status_code=404, detail=f"Lease comp {comp_id} not found")
        db.add(BovComp(
            bov_project_id=project.id,
            lease_comp_id=comp_id,
            adjustment_percent=payload.adjustments.get(comp_id, 0),
        ))
        count += 1
    for comp_id in payload.sale_comp_ids:
        if db.get(SaleComp, comp_id) is None:
            raise HTTPException(status_code=404, detail=f"Sale comp {comp_id} not found")
        db.add(BovComp(
            bov_project_id=project.id,
            sale_comp_id=comp_id,
            adjustment_percent=payload.adjustments.get(comp_id, 0),
        ))
        count += 1

    log_action(db, user, "bov_project", project.id, "select_comps", new_value={"count": count})
    db.commit()
    return {"selected": count}


def _selected_comps(db: Session, project: BovProject) -> list[BovComp]:
    return db.scalars(
        select(BovComp).where(BovComp.bov_project_id == project.id, BovComp.selected.is_(True))
    ).all()


@router.post("/{project_id}/calculate", response_model=list[schemas.ValuationResultOut])
def calculate(
    project_id: uuid.UUID,
    payload: schemas.CalculateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    project = _get_project(project_id, db, user)
    subject = db.get(Property, project.subject_property_id)
    subject_area = float(subject.building_area_sf) if subject.building_area_sf else None

    # Persist (upsert) the approved assumptions.
    assumptions = db.scalar(
        select(ValuationAssumptions).where(ValuationAssumptions.bov_project_id == project.id)
    )
    if assumptions is None:
        assumptions = ValuationAssumptions(bov_project_id=project.id)
        db.add(assumptions)
    for key, value in payload.assumptions.model_dump().items():
        setattr(assumptions, key, value)

    # Clear previous results for a clean recalculation.
    for old in db.scalars(select(ValuationResult).where(ValuationResult.bov_project_id == project.id)):
        db.delete(old)

    indications: dict[str, dict] = {}
    results: list[ValuationResult] = []

    # Sales comparison from selected sale comps, applying percent adjustments.
    adjusted_psf: list[float] = []
    for bc in _selected_comps(db, project):
        if bc.sale_comp_id is None:
            continue
        sale = db.get(SaleComp, bc.sale_comp_id)
        if sale and sale.sale_price_psf:
            factor = 1 + float(bc.adjustment_percent or 0) / 100.0
            adjusted_psf.append(float(sale.sale_price_psf) * factor)

    if adjusted_psf and subject_area:
        sc = valuation.sales_comparison_value(adjusted_psf, subject_area)
        indications["sales_comparison"] = sc
        results.append(ValuationResult(
            bov_project_id=project.id,
            method="sales_comparison",
            low_value=sc["low_value"],
            midpoint_value=sc["midpoint_value"],
            high_value=sc["high_value"],
            value_per_sf=sc["value_per_sf"],
            calculation_json={"adjusted_comps_psf": adjusted_psf, "subject_area_sf": subject_area},
        ))

    # Income capitalization from approved assumptions.
    a = payload.assumptions
    if a.stabilized_noi and a.capitalization_rate:
        ic = valuation.income_capitalization_range(
            a.stabilized_noi, a.capitalization_rate, subject_area
        )
        indications["income_capitalization"] = ic
        results.append(ValuationResult(
            bov_project_id=project.id,
            method="income_capitalization",
            low_value=ic["low_value"],
            midpoint_value=ic["midpoint_value"],
            high_value=ic["high_value"],
            value_per_sf=ic.get("value_per_sf"),
            implied_cap_rate=a.capitalization_rate,
            calculation_json={"stabilized_noi": a.stabilized_noi, "cap_rate": a.capitalization_rate},
        ))

    if not indications:
        raise HTTPException(
            status_code=422,
            detail="Nothing to calculate: select sale comps (with subject area set) "
                   "and/or provide stabilized_noi + capitalization_rate",
        )

    reconciled = valuation.reconcile_value(indications, payload.method_weights)
    results.append(ValuationResult(
        bov_project_id=project.id,
        method="reconciled",
        low_value=reconciled["low_value"],
        midpoint_value=reconciled["midpoint_value"],
        high_value=reconciled["high_value"],
        value_per_sf=(reconciled["midpoint_value"] / subject_area) if subject_area else None,
        calculation_json={"weights": payload.method_weights or {}, "methods": reconciled["methods"]},
    ))

    db.add_all(results)
    log_action(db, user, "bov_project", project.id, "calculate",
               new_value={"methods": list(indications.keys())})
    db.commit()
    return results


@router.post("/{project_id}/generate-narrative")
def generate_narrative(
    project_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Draft a deterministic narrative from stored data.

    LLM-assisted drafting is Phase 4; this template keeps the endpoint useful
    and honest (facts only, no invented language) until then.
    """
    project = _get_project(project_id, db, user)
    subject = db.get(Property, project.subject_property_id)
    reconciled = db.scalar(
        select(ValuationResult).where(
            ValuationResult.bov_project_id == project.id,
            ValuationResult.method == "reconciled",
        )
    )
    comp_count = len(_selected_comps(db, project))

    parts = [
        f"The subject property at {subject.address_line_1}"
        + (f", {subject.city}, {subject.state}" if subject.city else "")
        + (f" is a {subject.property_type or 'commercial'} property" )
        + (f" of approximately {float(subject.building_area_sf):,.0f} SF" if subject.building_area_sf else "")
        + ".",
        f"The analysis relies on {comp_count} broker-selected comparable transaction(s).",
    ]
    if reconciled and reconciled.midpoint_value:
        parts.append(
            f"Reconciling the value indications supports a range of "
            f"${float(reconciled.low_value):,.0f} to ${float(reconciled.high_value):,.0f}, "
            f"with a point estimate of ${float(reconciled.midpoint_value):,.0f}."
        )
    parts.append(
        "This narrative was drafted by software from broker-approved data and "
        "requires broker review before delivery."
    )
    narrative = " ".join(parts)
    project.conclusion_text = narrative
    log_action(db, user, "bov_project", project.id, "generate_narrative")
    db.commit()
    return {"narrative": narrative}


@router.post("/{project_id}/generate-pdf")
def generate_pdf(
    project_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    project = _get_project(project_id, db, user)
    subject = db.get(Property, project.subject_property_id)

    lease_rows, sale_rows = [], []
    for bc in _selected_comps(db, project):
        if bc.sale_comp_id:
            sale = db.get(SaleComp, bc.sale_comp_id)
            prop = db.get(Property, sale.property_id) if sale.property_id else None
            sale_rows.append({
                "property_name": prop.property_name if prop else None,
                "address": prop.address_line_1 if prop else "",
                "sale_date": sale.sale_date,
                "sale_price": float(sale.sale_price) if sale.sale_price else None,
                "sale_price_psf": float(sale.sale_price_psf) if sale.sale_price_psf else 0,
                "cap_rate": float(sale.cap_rate) if sale.cap_rate else None,
            })
        if bc.lease_comp_id:
            lc = db.get(LeaseComp, bc.lease_comp_id)
            lease = db.get(Lease, lc.lease_id) if lc.lease_id else None
            prop = db.get(Property, lc.property_id) if lc.property_id else None
            lease_rows.append({
                "property_name": prop.property_name if prop else None,
                "address": prop.address_line_1 if prop else "",
                "lease_date": lease.execution_date if lease else "",
                "area_sf": float(lease.area_sf) if lease and lease.area_sf else 0,
                "rent_psf": float(lease.starting_rent_psf) if lease and lease.starting_rent_psf else 0,
                "rent_type": lease.rent_structure if lease else None,
            })

    availabilities = [
        {
            "property_name": None,
            "address": subject.address_line_1,
            "suite_number": av.rent_type,
            "area_sf": float(av.area_sf) if av.area_sf else 0,
            "asking_rent_psf": float(av.asking_rent_psf) if av.asking_rent_psf else 0,
            "status": av.status,
        }
        for av in db.scalars(
            select(Availability).where(Availability.property_id == subject.id).limit(20)
        )
    ]

    assumptions_row = db.scalar(
        select(ValuationAssumptions).where(ValuationAssumptions.bov_project_id == project.id)
    )
    assumptions = {}
    if assumptions_row:
        for col in (
            "market_rent_psf", "vacancy_percent", "stabilized_noi", "capitalization_rate",
            "exit_cap_rate", "discount_rate", "holding_period_years",
        ):
            value = getattr(assumptions_row, col)
            if value is not None:
                assumptions[col] = float(value)

    valuation_results = {}
    for vr in db.scalars(select(ValuationResult).where(ValuationResult.bov_project_id == project.id)):
        valuation_results[vr.method] = {
            "low_value": float(vr.low_value) if vr.low_value else None,
            "midpoint_value": float(vr.midpoint_value) if vr.midpoint_value else None,
            "high_value": float(vr.high_value) if vr.high_value else None,
        }

    data = ReportData(
        project_name=project.project_name,
        client_name=project.client_name or "Client",
        broker_name=project.broker_name or (user.full_name or user.email),
        valuation_date=project.valuation_date,
        property_summary={
            "property_name": subject.property_name,
            "address": subject.address_line_1,
            "city": subject.city,
            "state": subject.state,
            "property_type": subject.property_type,
            "building_class": subject.building_class,
            "year_built": subject.year_built,
            "building_area_sf": f"{float(subject.building_area_sf):,.0f}" if subject.building_area_sf else None,
            "occupancy_percent": float(subject.occupancy_percent) if subject.occupancy_percent else None,
        },
        assumptions=assumptions,
        lease_comps=lease_rows,
        sale_comps=sale_rows,
        availabilities=availabilities,
        valuation_results=valuation_results,
        narrative=project.conclusion_text or "",
        sources=["Organization records", "Imported comparable data"],
    )
    pdf_bytes = generate_bov_pdf(data)

    # Persist a copy and record the version.
    version_number = 1 + (
        db.scalar(
            select(ReportVersion.version_number)
            .where(ReportVersion.bov_project_id == project.id)
            .order_by(ReportVersion.version_number.desc())
            .limit(1)
        )
        or 0
    )
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    file_path = REPORTS_DIR / f"bov_{project.id}_v{version_number}.pdf"
    file_path.write_bytes(pdf_bytes)

    db.add(ReportVersion(
        bov_project_id=project.id,
        version_number=version_number,
        pdf_url=str(file_path),
        generated_by=user.id,
    ))
    log_action(db, user, "bov_project", project.id, "generate_pdf",
               new_value={"version": version_number})
    db.commit()

    return StreamingResponse(
        io.BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="bov_v{version_number}.pdf"'
        },
    )


@router.get("/{project_id}/versions", response_model=list[schemas.ReportVersionOut])
def list_versions(
    project_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    project = _get_project(project_id, db, user)
    return db.scalars(
        select(ReportVersion)
        .where(ReportVersion.bov_project_id == project.id)
        .order_by(ReportVersion.version_number.desc())
    ).all()
