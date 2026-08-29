"""SQLAlchemy ORM models mirroring backend/db/init.sql.

The database schema is owned by init.sql (extensions, indexes, the PostGIS
trigger); these models only map it. The ``geom`` geography column is not
mapped — it is maintained by a database trigger from latitude/longitude and
queried with raw SQL in the comps router, which avoids a GeoAlchemy2
dependency for the MVP.
"""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def _uuid_pk():
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def _now():
    return mapped_column(DateTime(timezone=True), server_default=text("NOW()"))


class Organization(Base):
    __tablename__ = "organizations"
    id: Mapped[uuid.UUID] = _uuid_pk()
    name: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = _now()


class User(Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = _uuid_pk()
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"))
    email: Mapped[str] = mapped_column(Text, unique=True)
    full_name: Mapped[str | None] = mapped_column(Text)
    hashed_password: Mapped[str] = mapped_column(Text)
    role: Mapped[str] = mapped_column(Text, default="analyst")
    created_at: Mapped[datetime] = _now()


class DataSource(Base):
    __tablename__ = "data_sources"
    id: Mapped[uuid.UUID] = _uuid_pk()
    organization_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("organizations.id"))
    name: Mapped[str] = mapped_column(Text)
    source_type: Mapped[str] = mapped_column(Text)
    license_classification: Mapped[str | None] = mapped_column(Text)
    imported_at: Mapped[datetime] = _now()


class Property(Base):
    __tablename__ = "properties"
    id: Mapped[uuid.UUID] = _uuid_pk()
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"))
    source_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("data_sources.id"))
    external_id: Mapped[str | None] = mapped_column(Text)
    property_name: Mapped[str | None] = mapped_column(Text)
    address_line_1: Mapped[str] = mapped_column(Text)
    address_line_2: Mapped[str | None] = mapped_column(Text)
    city: Mapped[str | None] = mapped_column(Text)
    state: Mapped[str | None] = mapped_column(Text)
    postal_code: Mapped[str | None] = mapped_column(Text)
    country: Mapped[str | None] = mapped_column(Text, default="USA")
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    property_type: Mapped[str | None] = mapped_column(Text)
    property_subtype: Mapped[str | None] = mapped_column(Text)
    building_class: Mapped[str | None] = mapped_column(Text)
    year_built: Mapped[int | None] = mapped_column(Integer)
    renovated_year: Mapped[int | None] = mapped_column(Integer)
    building_area_sf: Mapped[float | None] = mapped_column(Numeric)
    lot_area_sf: Mapped[float | None] = mapped_column(Numeric)
    number_of_floors: Mapped[int | None] = mapped_column(Integer)
    occupancy_percent: Mapped[float | None] = mapped_column(Numeric)
    owner_name: Mapped[str | None] = mapped_column(Text)
    data_quality_score: Mapped[float | None] = mapped_column(Numeric, default=0)
    created_at: Mapped[datetime] = _now()
    updated_at: Mapped[datetime] = _now()


class Space(Base):
    __tablename__ = "spaces"
    id: Mapped[uuid.UUID] = _uuid_pk()
    property_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("properties.id"))
    suite_number: Mapped[str | None] = mapped_column(Text)
    floor_number: Mapped[str | None] = mapped_column(Text)
    area_sf: Mapped[float | None] = mapped_column(Numeric)
    space_type: Mapped[str | None] = mapped_column(Text)
    condition: Mapped[str | None] = mapped_column(Text)
    available_date: Mapped[date | None] = mapped_column(Date)
    asking_rent_psf: Mapped[float | None] = mapped_column(Numeric)
    rent_type: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _now()


class Tenant(Base):
    __tablename__ = "tenants"
    id: Mapped[uuid.UUID] = _uuid_pk()
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"))
    tenant_name: Mapped[str] = mapped_column(Text)
    industry: Mapped[str | None] = mapped_column(Text)
    parent_company: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _now()


class Lease(Base):
    __tablename__ = "leases"
    id: Mapped[uuid.UUID] = _uuid_pk()
    property_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("properties.id"))
    space_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("spaces.id"))
    tenant_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("tenants.id"))
    lease_type: Mapped[str | None] = mapped_column(Text)
    transaction_type: Mapped[str | None] = mapped_column(Text)
    execution_date: Mapped[date | None] = mapped_column(Date)
    commencement_date: Mapped[date | None] = mapped_column(Date)
    expiration_date: Mapped[date | None] = mapped_column(Date)
    lease_term_months: Mapped[int | None] = mapped_column(Integer)
    area_sf: Mapped[float | None] = mapped_column(Numeric)
    starting_rent_psf: Mapped[float | None] = mapped_column(Numeric)
    effective_rent_psf: Mapped[float | None] = mapped_column(Numeric)
    rent_frequency: Mapped[str | None] = mapped_column(Text)
    rent_structure: Mapped[str | None] = mapped_column(Text)
    annual_escalation_percent: Mapped[float | None] = mapped_column(Numeric)
    free_rent_months: Mapped[float | None] = mapped_column(Numeric)
    tenant_improvement_psf: Mapped[float | None] = mapped_column(Numeric)
    leasing_commission_percent: Mapped[float | None] = mapped_column(Numeric)
    source_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("data_sources.id"))
    confidence_score: Mapped[float | None] = mapped_column(Numeric, default=0)
    created_at: Mapped[datetime] = _now()

    property: Mapped[Property] = relationship()


class LeaseComp(Base):
    __tablename__ = "lease_comps"
    id: Mapped[uuid.UUID] = _uuid_pk()
    property_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("properties.id"))
    lease_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("leases.id"))
    comp_status: Mapped[str | None] = mapped_column(Text, default="active")
    verified: Mapped[bool | None] = mapped_column(Boolean, default=False)
    analyst_notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _now()

    property: Mapped[Property] = relationship()
    lease: Mapped[Lease] = relationship()


class SaleComp(Base):
    __tablename__ = "sale_comps"
    id: Mapped[uuid.UUID] = _uuid_pk()
    property_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("properties.id"))
    sale_date: Mapped[date | None] = mapped_column(Date)
    sale_price: Mapped[float | None] = mapped_column(Numeric)
    sale_price_psf: Mapped[float | None] = mapped_column(Numeric)
    cap_rate: Mapped[float | None] = mapped_column(Numeric)
    building_area_sf: Mapped[float | None] = mapped_column(Numeric)
    occupancy_percent: Mapped[float | None] = mapped_column(Numeric)
    buyer_name: Mapped[str | None] = mapped_column(Text)
    seller_name: Mapped[str | None] = mapped_column(Text)
    transaction_type: Mapped[str | None] = mapped_column(Text)
    source_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("data_sources.id"))
    verified: Mapped[bool | None] = mapped_column(Boolean, default=False)
    confidence_score: Mapped[float | None] = mapped_column(Numeric, default=0)
    analyst_notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _now()

    property: Mapped[Property] = relationship()


class Availability(Base):
    __tablename__ = "availabilities"
    id: Mapped[uuid.UUID] = _uuid_pk()
    property_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("properties.id"))
    space_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("spaces.id"))
    record_date: Mapped[date] = mapped_column(Date)
    area_sf: Mapped[float | None] = mapped_column(Numeric)
    asking_rent_psf: Mapped[float | None] = mapped_column(Numeric)
    rent_type: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str | None] = mapped_column(Text)
    available_date: Mapped[date | None] = mapped_column(Date)
    broker_name: Mapped[str | None] = mapped_column(Text)
    source_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("data_sources.id"))
    created_at: Mapped[datetime] = _now()

    property: Mapped[Property] = relationship()


class Document(Base):
    __tablename__ = "documents"
    id: Mapped[uuid.UUID] = _uuid_pk()
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"))
    property_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("properties.id"))
    document_type: Mapped[str | None] = mapped_column(Text)
    file_name: Mapped[str] = mapped_column(Text)
    storage_url: Mapped[str] = mapped_column(Text)
    mime_type: Mapped[str | None] = mapped_column(Text)
    publication_date: Mapped[date | None] = mapped_column(Date)
    reporting_period: Mapped[str | None] = mapped_column(Text)
    source_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("data_sources.id"))
    created_at: Mapped[datetime] = _now()


class BovProject(Base):
    __tablename__ = "bov_projects"
    id: Mapped[uuid.UUID] = _uuid_pk()
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"))
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    subject_property_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("properties.id"))
    project_name: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, default="draft")
    valuation_date: Mapped[date] = mapped_column(Date, server_default=text("CURRENT_DATE"))
    client_name: Mapped[str | None] = mapped_column(Text)
    broker_name: Mapped[str | None] = mapped_column(Text)
    conclusion_text: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _now()
    updated_at: Mapped[datetime] = _now()

    subject_property: Mapped[Property] = relationship()


class BovComp(Base):
    __tablename__ = "bov_comps"
    id: Mapped[uuid.UUID] = _uuid_pk()
    bov_project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bov_projects.id", ondelete="CASCADE"))
    lease_comp_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("lease_comps.id"))
    sale_comp_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("sale_comps.id"))
    selected: Mapped[bool | None] = mapped_column(Boolean, default=True)
    adjustment_amount: Mapped[float | None] = mapped_column(Numeric, default=0)
    adjustment_percent: Mapped[float | None] = mapped_column(Numeric, default=0)
    analyst_comment: Mapped[str | None] = mapped_column(Text)

    lease_comp: Mapped[LeaseComp] = relationship()
    sale_comp: Mapped[SaleComp] = relationship()


class ValuationAssumptions(Base):
    __tablename__ = "valuation_assumptions"
    id: Mapped[uuid.UUID] = _uuid_pk()
    bov_project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bov_projects.id", ondelete="CASCADE"))
    market_rent_psf: Mapped[float | None] = mapped_column(Numeric)
    vacancy_percent: Mapped[float | None] = mapped_column(Numeric)
    expense_growth_percent: Mapped[float | None] = mapped_column(Numeric)
    stabilized_noi: Mapped[float | None] = mapped_column(Numeric)
    capitalization_rate: Mapped[float | None] = mapped_column(Numeric)
    exit_cap_rate: Mapped[float | None] = mapped_column(Numeric)
    discount_rate: Mapped[float | None] = mapped_column(Numeric)
    holding_period_years: Mapped[float | None] = mapped_column(Numeric)
    tenant_improvement_cost: Mapped[float | None] = mapped_column(Numeric)
    leasing_commission_cost: Mapped[float | None] = mapped_column(Numeric)
    capital_expenditure_cost: Mapped[float | None] = mapped_column(Numeric)
    notes: Mapped[str | None] = mapped_column(Text)


class ValuationResult(Base):
    __tablename__ = "valuation_results"
    id: Mapped[uuid.UUID] = _uuid_pk()
    bov_project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bov_projects.id", ondelete="CASCADE"))
    method: Mapped[str] = mapped_column(Text)
    low_value: Mapped[float | None] = mapped_column(Numeric)
    midpoint_value: Mapped[float | None] = mapped_column(Numeric)
    high_value: Mapped[float | None] = mapped_column(Numeric)
    value_per_sf: Mapped[float | None] = mapped_column(Numeric)
    implied_cap_rate: Mapped[float | None] = mapped_column(Numeric)
    calculation_json: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = _now()


class ReportVersion(Base):
    __tablename__ = "report_versions"
    id: Mapped[uuid.UUID] = _uuid_pk()
    bov_project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bov_projects.id", ondelete="CASCADE"))
    version_number: Mapped[int] = mapped_column(Integer)
    report_status: Mapped[str | None] = mapped_column(Text, default="draft")
    pdf_url: Mapped[str | None] = mapped_column(Text)
    generated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = _now()


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[uuid.UUID] = _uuid_pk()
    organization_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("organizations.id"))
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    entity_type: Mapped[str] = mapped_column(Text)
    entity_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    action: Mapped[str] = mapped_column(Text)
    old_value: Mapped[dict | None] = mapped_column(JSONB)
    new_value: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = _now()
