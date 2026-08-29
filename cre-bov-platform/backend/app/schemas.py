"""Pydantic request/response models for the API."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- Auth ---

class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    full_name: str | None = None
    organization_name: str


class UserOut(ORMModel):
    id: uuid.UUID
    email: str
    full_name: str | None
    role: str
    organization_id: uuid.UUID


# --- Properties ---

class PropertyBase(BaseModel):
    property_name: str | None = None
    address_line_1: str
    address_line_2: str | None = None
    city: str | None = None
    state: str | None = None
    postal_code: str | None = None
    country: str | None = "USA"
    latitude: float | None = None
    longitude: float | None = None
    property_type: str | None = None
    property_subtype: str | None = None
    building_class: str | None = None
    year_built: int | None = None
    renovated_year: int | None = None
    building_area_sf: float | None = None
    lot_area_sf: float | None = None
    number_of_floors: int | None = None
    occupancy_percent: float | None = None
    owner_name: str | None = None


class PropertyCreate(PropertyBase):
    pass


class PropertyUpdate(PropertyBase):
    address_line_1: str | None = None


class PropertyOut(PropertyBase):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    organization_id: uuid.UUID
    data_quality_score: float | None
    created_at: datetime
    updated_at: datetime


# --- Imports ---

class ImportResult(BaseModel):
    imported: int
    matched_properties: int
    created_properties: int
    review_queue: int
    errors: list[dict]


# --- Comps ---

class LeaseCompOut(ORMModel):
    id: uuid.UUID
    property_id: uuid.UUID | None
    lease_id: uuid.UUID | None
    comp_status: str | None
    verified: bool | None
    analyst_notes: str | None
    property: PropertyOut | None = None


class SaleCompOut(ORMModel):
    id: uuid.UUID
    property_id: uuid.UUID | None
    sale_date: date | None
    sale_price: float | None
    sale_price_psf: float | None
    cap_rate: float | None
    building_area_sf: float | None
    occupancy_percent: float | None
    buyer_name: str | None
    seller_name: str | None
    transaction_type: str | None
    verified: bool | None
    property: PropertyOut | None = None


class NearbyComp(BaseModel):
    property_id: uuid.UUID
    property_name: str | None
    address_line_1: str
    city: str | None
    state: str | None
    latitude: float | None
    longitude: float | None
    distance_miles: float


class RankRequest(BaseModel):
    subject_property_id: uuid.UUID
    comp_type: str = Field(pattern="^(sale|lease)$")
    comp_ids: list[uuid.UUID]
    weights: dict[str, float] | None = None


class RankedComp(BaseModel):
    comp_id: uuid.UUID
    score: float
    distance_miles: float | None
    factors: dict


# --- BOV ---

class BovProjectCreate(BaseModel):
    project_name: str
    subject_property_id: uuid.UUID
    client_name: str | None = None
    broker_name: str | None = None
    valuation_date: date | None = None


class BovProjectUpdate(BaseModel):
    project_name: str | None = None
    status: str | None = None
    client_name: str | None = None
    broker_name: str | None = None
    conclusion_text: str | None = None
    valuation_date: date | None = None


class BovProjectOut(ORMModel):
    id: uuid.UUID
    project_name: str
    status: str
    valuation_date: date
    subject_property_id: uuid.UUID
    client_name: str | None
    broker_name: str | None
    conclusion_text: str | None
    created_at: datetime
    updated_at: datetime


class SelectCompsRequest(BaseModel):
    lease_comp_ids: list[uuid.UUID] = []
    sale_comp_ids: list[uuid.UUID] = []
    adjustments: dict[uuid.UUID, float] = {}


class AssumptionsIn(BaseModel):
    market_rent_psf: float | None = None
    vacancy_percent: float | None = None
    expense_growth_percent: float | None = None
    stabilized_noi: float | None = None
    capitalization_rate: float | None = None
    exit_cap_rate: float | None = None
    discount_rate: float | None = None
    holding_period_years: float | None = None
    tenant_improvement_cost: float | None = None
    leasing_commission_cost: float | None = None
    capital_expenditure_cost: float | None = None
    notes: str | None = None


class CalculateRequest(BaseModel):
    assumptions: AssumptionsIn
    method_weights: dict[str, float] | None = None


class ValuationResultOut(ORMModel):
    id: uuid.UUID
    method: str
    low_value: float | None
    midpoint_value: float | None
    high_value: float | None
    value_per_sf: float | None
    implied_cap_rate: float | None
    calculation_json: dict | None
    created_at: datetime


class ReportVersionOut(ORMModel):
    id: uuid.UUID
    version_number: int
    report_status: str | None
    pdf_url: str | None
    created_at: datetime
