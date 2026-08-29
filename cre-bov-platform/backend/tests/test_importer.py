from datetime import date

import pytest

from app.services.importer import RowError, parse_csv

LEASE_CSV = """property_name,address,city,state,property_type,building_class,lease_date,area_sf,rent_psf,rent_type,lease_term_months,transaction_type,concessions,source
Example Tower,100 Main St,Chicago,IL,Office,A,2025-10-01,15000,32.50,Full Service,120,New Lease,6 months free,Internal
"""

SALE_CSV = """property_name,address,city,state,property_type,sale_date,building_area_sf,sale_price,sale_price_psf,cap_rate,occupancy_percent,buyer,seller,source
Example Center,200 Market St,Chicago,IL,Office,2025-08-15,125000,24000000,192.00,0.068,0.91,Buyer LLC,Seller LLC,Internal
"""

AVAILABILITY_CSV = """property_name,address,city,state,suite_number,area_sf,asking_rent_psf,rent_type,available_date,status,record_date
Example Tower,100 Main St,Chicago,IL,1200,18000,34.00,Full Service,2026-09-01,Available,2026-08-01
"""


class TestLeaseComps:
    def test_parse_readme_sample(self):
        rows, errors = parse_csv(LEASE_CSV, "lease_comps")
        assert errors == []
        row = rows[0]
        assert row["address"] == "100 Main St"
        assert row["lease_date"] == date(2025, 10, 1)
        assert row["area_sf"] == 15000.0
        assert row["rent_psf"] == 32.5
        assert row["lease_term_months"] == 120.0

    def test_missing_required_field_reported_per_row(self):
        bad = LEASE_CSV + "No Rent,300 Oak St,Chicago,IL,Office,B,2025-01-01,5000,,Gross,60,Renewal,,Internal\n"
        rows, errors = parse_csv(bad, "lease_comps")
        assert len(rows) == 1  # good row still imports
        assert len(errors) == 1
        assert errors[0]["row"] == 2
        assert "rent_psf" in errors[0]["error"]


class TestSaleComps:
    def test_parse_readme_sample(self):
        rows, errors = parse_csv(SALE_CSV, "sale_comps")
        assert errors == []
        row = rows[0]
        assert row["sale_date"] == date(2025, 8, 15)
        assert row["sale_price"] == 24_000_000.0
        assert row["cap_rate"] == 0.068

    def test_derives_price_psf_when_missing(self):
        csv_text = SALE_CSV.replace(",192.00,", ",,")
        rows, _ = parse_csv(csv_text, "sale_comps")
        assert rows[0]["sale_price_psf"] == pytest.approx(192.0)

    def test_currency_symbols_and_commas_tolerated(self):
        csv_text = SALE_CSV.replace("24000000", '"$24,000,000"')
        rows, errors = parse_csv(csv_text, "sale_comps")
        assert errors == []
        assert rows[0]["sale_price"] == 24_000_000.0

    def test_us_date_format_tolerated(self):
        csv_text = SALE_CSV.replace("2025-08-15", "08/15/2025")
        rows, errors = parse_csv(csv_text, "sale_comps")
        assert errors == []
        assert rows[0]["sale_date"] == date(2025, 8, 15)


class TestAvailability:
    def test_parse_readme_sample(self):
        rows, errors = parse_csv(AVAILABILITY_CSV, "availability")
        assert errors == []
        row = rows[0]
        assert row["suite_number"] == "1200"
        assert row["record_date"] == date(2026, 8, 1)
        assert row["asking_rent_psf"] == 34.0


class TestGeneral:
    def test_bytes_input_with_bom(self):
        rows, errors = parse_csv(b"\xef\xbb\xbf" + LEASE_CSV.encode(), "lease_comps")
        assert errors == []
        assert len(rows) == 1

    def test_empty_file(self):
        with pytest.raises(RowError):
            parse_csv("", "lease_comps")

    def test_missing_address_is_row_error(self):
        csv_text = LEASE_CSV.replace("100 Main St", "")
        rows, errors = parse_csv(csv_text, "lease_comps")
        assert rows == []
        assert "address" in errors[0]["error"]
