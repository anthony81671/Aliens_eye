# CRE BOV Intelligence Platform

A commercial real estate intelligence and Broker Opinion of Value platform that combines:

- Lease comparable transactions
- Sale comparable transactions
- Property information
- Current availability
- Rent rolls
- Operating statements
- Market reports
- AI-assisted analysis
- Broker-approved valuation assumptions
- Branded BOV report generation

The system is designed for brokers, investment-sales teams, asset managers, appraisers, lenders, and CRE analysts.

## 1. Product Concept

The platform converts raw commercial real estate data into an explainable valuation workflow.

A broker creates a subject property, uploads available documents, selects comparable leases and sales, reviews market conditions, enters valuation assumptions, and generates a branded BOV report.

The AI assists with:

- Extracting information from documents
- Matching properties across data sources
- Finding comparable transactions
- Ranking comparable properties
- Summarizing market reports
- Identifying inconsistencies
- Drafting report narratives
- Explaining valuation calculations

The broker remains responsible for approving:

- Comparable selection
- Property facts
- Valuation assumptions
- Final value range
- Final report language

## 2. Primary Users

### Broker

Creates BOVs, selects comps, edits conclusions, and exports client reports.

### Analyst

Imports data, validates property records, manages comp quality, and prepares valuation analysis.

### Administrator

Manages users, data sources, permissions, integrations, and audit logs.

### Client

Optionally receives a read-only report or secure report link.

## 3. Initial MVP

The first release should include:

1. User login
2. Property creation and editing
3. CSV import for lease comps
4. CSV import for sale comps
5. CSV import for availability
6. Property and address matching
7. Comp search and filtering
8. Map-based comp display
9. Comp ranking
10. Sales-comparison valuation
11. Income-capitalization valuation
12. Market-report upload
13. AI document extraction
14. BOV report builder
15. PDF export
16. Source references
17. Version history
18. Audit logging

## 4. Database Design

### Database Type

Use PostgreSQL as the primary relational database.

Required extensions:

```sql
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
```

### Why PostgreSQL

PostgreSQL is suitable because it supports:

- Strong relational data integrity
- Complex financial queries
- Geographic searches
- Full-text search
- JSON fields for flexible source data
- Vector embeddings through pgvector
- Transactional consistency
- Mature backup and replication options

### Main Tables

- users
- organizations
- properties
- buildings
- spaces
- tenants
- leases
- lease_comps
- sale_comps
- availabilities
- market_reports
- report_metrics
- documents
- document_chunks
- bov_projects
- bov_comps
- valuation_methods
- valuation_assumptions
- valuation_results
- report_versions
- audit_logs
- data_sources

The full schema lives in [`backend/db/init.sql`](backend/db/init.sql) and is applied automatically the first time the database container starts.

## 5. Data Relationships

```text
Organization
 ├── Users
 ├── Properties
 └── BOV Projects

Property
 ├── Building
 ├── Spaces
 ├── Leases
 ├── Sale Transactions
 ├── Availability Records
 └── Documents

BOV Project
 ├── Subject Property
 ├── Selected Lease Comps
 ├── Selected Sale Comps
 ├── Market Reports
 ├── Valuation Assumptions
 ├── Valuation Results
 └── Report Versions
```

## 6. Repository Layout

```text
cre-bov-platform/
├── README.md
├── docker-compose.yml
├── .env.example
├── backend/               FastAPI application
│   ├── app/
│   │   ├── main.py        Application entry point
│   │   ├── config.py      Settings from environment
│   │   ├── database.py    SQLAlchemy engine and session
│   │   ├── models.py      ORM models (mirror of init.sql)
│   │   ├── schemas.py     Pydantic request/response models
│   │   ├── auth.py        JWT authentication
│   │   ├── routers/       API endpoints
│   │   └── services/      Valuation, ranking, matching, imports, PDF
│   ├── db/init.sql        Canonical PostgreSQL schema
│   └── tests/             Unit tests for the pure business logic
└── frontend/              Next.js web application
```

## 7. Valuation Engine

Implemented in [`backend/app/services/valuation.py`](backend/app/services/valuation.py):

- **Sales comparison** — adjusted comp $/SF range applied to the subject area (low / midpoint / high).
- **Income capitalization** — stabilized NOI divided by the capitalization rate, with input validation.
- **Reconciliation** — weighted blend of the method indications into a recommended value range.

Comp ranking is implemented in [`backend/app/services/ranking.py`](backend/app/services/ranking.py) with a **configurable weight model** (distance, size, age, recency, submarket, property type, data quality) rather than fixed assumptions.

## 8. AI Workflow

### Document Processing

1. Upload document
2. Store original file
3. Extract text with OCR
4. Split text into page-aware chunks
5. Generate embeddings
6. Save chunks and embeddings
7. Extract structured fields
8. Send uncertain fields for human review

The `documents` and `document_chunks` tables (with a pgvector `embedding` column and HNSW index) are in place; the extraction pipeline is Phase 4 of the roadmap and the API endpoints are stubbed until the core calculations are validated.

### AI Prompt for Property Extraction

```text
You are a commercial real estate analyst.

Extract only information explicitly supported by the document.

Return valid JSON with these fields:

{
  "property_name": null,
  "address": null,
  "property_type": null,
  "building_class": null,
  "building_area_sf": null,
  "year_built": null,
  "occupancy_percent": null,
  "asking_rent_psf": null,
  "vacancy_percent": null,
  "net_absorption": null,
  "new_supply": null,
  "cap_rate": null,
  "source_pages": []
}

For every extracted value, include the page number.
Use null when the information is not available.
Do not estimate or infer missing information.
```

### AI Prompt for BOV Narrative

```text
You are assisting a commercial real estate broker.

Write a professional BOV narrative using only the supplied property data,
selected comparable transactions, approved valuation assumptions, and
market-report facts.

Do not invent facts.
Clearly distinguish:
- Verified property facts
- Comparable transaction data
- Market forecasts
- Broker assumptions
- Calculated valuation results

Mention the strongest supporting comps and explain material limitations.
Do not present the AI output as a final appraisal.
```

## 9. API Endpoints

```text
POST   /api/auth/login
GET    /api/properties
POST   /api/properties
GET    /api/properties/{id}
PUT    /api/properties/{id}

POST   /api/import/lease-comps
POST   /api/import/sale-comps
POST   /api/import/availability

GET    /api/comps/leases
GET    /api/comps/sales
GET    /api/comps/nearby
POST   /api/comps/rank

POST   /api/documents/upload
POST   /api/documents/{id}/extract
GET    /api/documents/{id}/search

POST   /api/bov-projects
GET    /api/bov-projects/{id}
PUT    /api/bov-projects/{id}

POST   /api/bov-projects/{id}/select-comps
POST   /api/bov-projects/{id}/calculate
POST   /api/bov-projects/{id}/generate-narrative
POST   /api/bov-projects/{id}/generate-pdf
GET    /api/bov-projects/{id}/versions
```

Interactive documentation is served at `/docs` when the backend is running.

## 10. Local Development

### Requirements

- Docker Desktop
- Docker Compose
- Node.js 20+
- Python 3.12+
- PostgreSQL, if running outside Docker

### Environment Variables

Copy `.env.example` to `.env` and fill in real values:

```env
DATABASE_URL=postgresql+psycopg://cre_user:cre_password@db:5432/cre_bov
OPENAI_API_KEY=replace_me
STORAGE_BUCKET=cre-documents
STORAGE_ENDPOINT=http://minio:9000
STORAGE_ACCESS_KEY=minioadmin
STORAGE_SECRET_KEY=minioadmin
JWT_SECRET=replace_with_long_random_secret
```

### Start the Platform

```bash
docker compose up --build
```

Open:

```text
Frontend: http://localhost:3000
API documentation: http://localhost:8000/docs
Database: localhost:5432
MinIO console: http://localhost:9001
```

### Run the Backend Tests

```bash
cd backend
pip install -r requirements.txt
pytest
```

The tests cover the pure business logic (valuation math, comp ranking, address matching, CSV parsing) and run without a database.

## 11. Import Format

### Lease Comp CSV

```csv
property_name,address,city,state,property_type,building_class,lease_date,area_sf,rent_psf,rent_type,lease_term_months,transaction_type,concessions,source
Example Tower,100 Main St,Chicago,IL,Office,A,2025-10-01,15000,32.50,Full Service,120,New Lease,6 months free,Internal
```

### Sale Comp CSV

```csv
property_name,address,city,state,property_type,sale_date,building_area_sf,sale_price,sale_price_psf,cap_rate,occupancy_percent,buyer,seller,source
Example Center,200 Market St,Chicago,IL,Office,2025-08-15,125000,24000000,192.00,0.068,0.91,Buyer LLC,Seller LLC,Internal
```

### Availability CSV

```csv
property_name,address,city,state,suite_number,area_sf,asking_rent_psf,rent_type,available_date,status,record_date
Example Tower,100 Main St,Chicago,IL,1200,18000,34.00,Full Service,2026-09-01,Available,2026-08-01
```

## 12. BOV Report Structure

The generated report contains:

1. Cover page
2. Executive summary
3. Assignment and valuation date
4. Property overview
5. Location overview
6. Building and tenancy information
7. Rent-roll summary
8. Lease-expiration schedule
9. Market overview
10. Selected lease comps
11. Selected sale comps
12. Current availability comparison
13. Valuation assumptions
14. Sales-comparison analysis
15. Income-capitalization analysis
16. Reconciliation of value indications
17. Recommended value range
18. Risks and opportunities
19. Sources and methodology
20. Disclosures
21. Broker signature page

## 13. Data Quality Rules

Each record should receive a quality score based on:

- Address verification
- Property match confidence
- Source reliability
- Date completeness
- Rent or price completeness
- Transaction verification
- Property-type match
- Recency
- Duplicate status

Every displayed metric should store:

- Original value
- Normalized value
- Source
- Source record ID
- Date obtained
- Date effective
- Confidence score
- Last reviewer

## 14. Security

Implement:

- Organization-level data separation
- Role-based permissions
- Encrypted file storage
- Encrypted database connections
- Signed document URLs
- Audit logs
- Automatic backups
- API rate limits
- No client access to unlicensed source data
- Human approval before external report delivery

## 15. Development Roadmap

### Phase 1: Foundation

- Database
- User accounts
- Property records
- CSV imports
- Search and filters
- Data-quality dashboard

### Phase 2: Comp Intelligence

- Lease-comp ranking
- Sale-comp ranking
- Map view
- Market trend charts
- Property matching
- Exportable comp packages

### Phase 3: BOV Engine

- Valuation assumptions
- Sales comparison
- Capitalization method
- DCF support
- Broker review workflow
- PDF report generation

### Phase 4: AI

- Document extraction
- Natural-language search
- Market-report summaries
- Comp recommendations
- BOV narrative generation
- Forecast-versus-actual analysis

### Phase 5: Enterprise

- Provider APIs
- Accounting integrations
- CRM integrations
- Property-management integrations
- Client portal
- Portfolio analytics
- Multi-market benchmarking

## 16. Initial Success Metrics

Measure:

- Import accuracy
- Duplicate rate
- Property-matching accuracy
- Comp-selection acceptance rate
- Time required to create a BOV
- AI extraction accuracy
- Analyst correction rate
- Report-generation time
- User activity
- Revenue per customer

## 17. Data Licensing

The most important implementation issue is data licensing: verify that Moody's Analytics, CoStar, and market-report agreements permit storage, transformation, AI processing, derived analytics, and customer-facing display. Every imported record carries a `data_sources.license_classification` so unlicensed data can be excluded from client-facing output.
