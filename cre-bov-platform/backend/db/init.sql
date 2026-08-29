-- CRE BOV Intelligence Platform — canonical PostgreSQL schema.
-- Applied automatically by the db container on first start
-- (mounted into /docker-entrypoint-initdb.d).

CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

CREATE TABLE organizations (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    organization_id UUID NOT NULL REFERENCES organizations(id),
    email TEXT NOT NULL UNIQUE,
    full_name TEXT,
    hashed_password TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'analyst',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE data_sources (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    organization_id UUID REFERENCES organizations(id),
    name TEXT NOT NULL,
    source_type TEXT NOT NULL,
    license_classification TEXT,
    imported_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE properties (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    organization_id UUID NOT NULL REFERENCES organizations(id),
    source_id UUID REFERENCES data_sources(id),
    external_id TEXT,
    property_name TEXT,
    address_line_1 TEXT NOT NULL,
    address_line_2 TEXT,
    city TEXT,
    state TEXT,
    postal_code TEXT,
    country TEXT DEFAULT 'USA',
    latitude DOUBLE PRECISION,
    longitude DOUBLE PRECISION,
    geom GEOGRAPHY(Point, 4326),
    property_type TEXT,
    property_subtype TEXT,
    building_class TEXT,
    year_built INTEGER,
    renovated_year INTEGER,
    building_area_sf NUMERIC,
    lot_area_sf NUMERIC,
    number_of_floors INTEGER,
    occupancy_percent NUMERIC,
    owner_name TEXT,
    data_quality_score NUMERIC DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX properties_geom_idx ON properties USING GIST (geom);
CREATE INDEX properties_address_idx ON properties USING GIN (
    (address_line_1 || ' ' || COALESCE(city, '') || ' ' || COALESCE(state, ''))
    gin_trgm_ops
);

CREATE TABLE spaces (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    property_id UUID NOT NULL REFERENCES properties(id),
    suite_number TEXT,
    floor_number TEXT,
    area_sf NUMERIC,
    space_type TEXT,
    condition TEXT,
    available_date DATE,
    asking_rent_psf NUMERIC,
    rent_type TEXT,
    status TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE tenants (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    organization_id UUID NOT NULL REFERENCES organizations(id),
    tenant_name TEXT NOT NULL,
    industry TEXT,
    parent_company TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE leases (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    property_id UUID NOT NULL REFERENCES properties(id),
    space_id UUID REFERENCES spaces(id),
    tenant_id UUID REFERENCES tenants(id),
    lease_type TEXT,
    transaction_type TEXT,
    execution_date DATE,
    commencement_date DATE,
    expiration_date DATE,
    lease_term_months INTEGER,
    area_sf NUMERIC,
    starting_rent_psf NUMERIC,
    effective_rent_psf NUMERIC,
    rent_frequency TEXT,
    rent_structure TEXT,
    annual_escalation_percent NUMERIC,
    free_rent_months NUMERIC,
    tenant_improvement_psf NUMERIC,
    leasing_commission_percent NUMERIC,
    source_id UUID REFERENCES data_sources(id),
    confidence_score NUMERIC DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE lease_comps (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    property_id UUID REFERENCES properties(id),
    lease_id UUID REFERENCES leases(id),
    comp_status TEXT DEFAULT 'active',
    verified BOOLEAN DEFAULT FALSE,
    analyst_notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE sale_comps (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    property_id UUID REFERENCES properties(id),
    sale_date DATE,
    sale_price NUMERIC,
    sale_price_psf NUMERIC,
    cap_rate NUMERIC,
    building_area_sf NUMERIC,
    occupancy_percent NUMERIC,
    buyer_name TEXT,
    seller_name TEXT,
    transaction_type TEXT,
    source_id UUID REFERENCES data_sources(id),
    verified BOOLEAN DEFAULT FALSE,
    confidence_score NUMERIC DEFAULT 0,
    analyst_notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE availabilities (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    property_id UUID NOT NULL REFERENCES properties(id),
    space_id UUID REFERENCES spaces(id),
    record_date DATE NOT NULL,
    area_sf NUMERIC,
    asking_rent_psf NUMERIC,
    rent_type TEXT,
    status TEXT,
    available_date DATE,
    broker_name TEXT,
    source_id UUID REFERENCES data_sources(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE documents (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    organization_id UUID NOT NULL REFERENCES organizations(id),
    property_id UUID REFERENCES properties(id),
    document_type TEXT,
    file_name TEXT NOT NULL,
    storage_url TEXT NOT NULL,
    mime_type TEXT,
    publication_date DATE,
    reporting_period TEXT,
    source_id UUID REFERENCES data_sources(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE document_chunks (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    document_id UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    page_number INTEGER,
    section_title TEXT,
    content TEXT NOT NULL,
    embedding VECTOR(1536),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX document_chunks_embedding_idx
ON document_chunks
USING hnsw (embedding vector_cosine_ops);

CREATE TABLE bov_projects (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    organization_id UUID NOT NULL REFERENCES organizations(id),
    created_by UUID NOT NULL REFERENCES users(id),
    subject_property_id UUID NOT NULL REFERENCES properties(id),
    project_name TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft',
    valuation_date DATE NOT NULL DEFAULT CURRENT_DATE,
    client_name TEXT,
    broker_name TEXT,
    conclusion_text TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE bov_comps (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    bov_project_id UUID NOT NULL REFERENCES bov_projects(id) ON DELETE CASCADE,
    lease_comp_id UUID REFERENCES lease_comps(id),
    sale_comp_id UUID REFERENCES sale_comps(id),
    selected BOOLEAN DEFAULT TRUE,
    adjustment_amount NUMERIC DEFAULT 0,
    adjustment_percent NUMERIC DEFAULT 0,
    analyst_comment TEXT
);

CREATE TABLE valuation_assumptions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    bov_project_id UUID NOT NULL REFERENCES bov_projects(id) ON DELETE CASCADE,
    market_rent_psf NUMERIC,
    vacancy_percent NUMERIC,
    expense_growth_percent NUMERIC,
    stabilized_noi NUMERIC,
    capitalization_rate NUMERIC,
    exit_cap_rate NUMERIC,
    discount_rate NUMERIC,
    holding_period_years NUMERIC,
    tenant_improvement_cost NUMERIC,
    leasing_commission_cost NUMERIC,
    capital_expenditure_cost NUMERIC,
    notes TEXT
);

CREATE TABLE valuation_results (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    bov_project_id UUID NOT NULL REFERENCES bov_projects(id) ON DELETE CASCADE,
    method TEXT NOT NULL,
    low_value NUMERIC,
    midpoint_value NUMERIC,
    high_value NUMERIC,
    value_per_sf NUMERIC,
    implied_cap_rate NUMERIC,
    calculation_json JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE report_versions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    bov_project_id UUID NOT NULL REFERENCES bov_projects(id) ON DELETE CASCADE,
    version_number INTEGER NOT NULL,
    report_status TEXT DEFAULT 'draft',
    pdf_url TEXT,
    generated_by UUID REFERENCES users(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE audit_logs (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    organization_id UUID REFERENCES organizations(id),
    user_id UUID REFERENCES users(id),
    entity_type TEXT NOT NULL,
    entity_id UUID,
    action TEXT NOT NULL,
    old_value JSONB,
    new_value JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Keep the geography column in sync with latitude/longitude.
CREATE OR REPLACE FUNCTION sync_property_geom() RETURNS trigger AS $$
BEGIN
    IF NEW.latitude IS NOT NULL AND NEW.longitude IS NOT NULL THEN
        NEW.geom = ST_SetSRID(ST_MakePoint(NEW.longitude, NEW.latitude), 4326)::geography;
    END IF;
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER properties_sync_geom
BEFORE INSERT OR UPDATE ON properties
FOR EACH ROW EXECUTE FUNCTION sync_property_geom();
