"""CSV parsing and normalization for lease comps, sale comps, and availability.

Parsing is pure (bytes/str in, normalized dicts + row errors out); database
writes happen in the import router so this module stays unit-testable.
"""

from __future__ import annotations

import csv
import io
from datetime import date, datetime
from typing import Any

LEASE_COMP_COLUMNS = {
    "property_name", "address", "city", "state", "property_type",
    "building_class", "lease_date", "area_sf", "rent_psf", "rent_type",
    "lease_term_months", "transaction_type", "concessions", "source",
}
SALE_COMP_COLUMNS = {
    "property_name", "address", "city", "state", "property_type", "sale_date",
    "building_area_sf", "sale_price", "sale_price_psf", "cap_rate",
    "occupancy_percent", "buyer", "seller", "source",
}
AVAILABILITY_COLUMNS = {
    "property_name", "address", "city", "state", "suite_number", "area_sf",
    "asking_rent_psf", "rent_type", "available_date", "status", "record_date",
}


class RowError(Exception):
    """A row failed validation; the message says which field and why."""


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


def _num(row: dict, field: str, required: bool = False) -> float | None:
    raw = _clean(row.get(field))
    if raw is None:
        if required:
            raise RowError(f"{field} is required")
        return None
    try:
        return float(raw.replace(",", "").replace("$", ""))
    except ValueError as exc:
        raise RowError(f"{field} is not a number: {raw!r}") from exc


def _date(row: dict, field: str, required: bool = False) -> date | None:
    raw = _clean(row.get(field))
    if raw is None:
        if required:
            raise RowError(f"{field} is required")
        return None
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y"):
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    raise RowError(f"{field} is not a date: {raw!r}")


def _read_rows(content: bytes | str) -> list[dict]:
    if isinstance(content, bytes):
        content = content.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(content))
    if reader.fieldnames is None:
        raise RowError("CSV file is empty")
    return list(reader)


def _require_address(row: dict) -> str:
    address = _clean(row.get("address"))
    if not address:
        raise RowError("address is required")
    return address


def parse_lease_comp_row(row: dict) -> dict[str, Any]:
    return {
        "property_name": _clean(row.get("property_name")),
        "address": _require_address(row),
        "city": _clean(row.get("city")),
        "state": _clean(row.get("state")),
        "property_type": _clean(row.get("property_type")),
        "building_class": _clean(row.get("building_class")),
        "lease_date": _date(row, "lease_date", required=True),
        "area_sf": _num(row, "area_sf", required=True),
        "rent_psf": _num(row, "rent_psf", required=True),
        "rent_type": _clean(row.get("rent_type")),
        "lease_term_months": _num(row, "lease_term_months"),
        "transaction_type": _clean(row.get("transaction_type")),
        "concessions": _clean(row.get("concessions")),
        "source": _clean(row.get("source")),
    }


def parse_sale_comp_row(row: dict) -> dict[str, Any]:
    parsed = {
        "property_name": _clean(row.get("property_name")),
        "address": _require_address(row),
        "city": _clean(row.get("city")),
        "state": _clean(row.get("state")),
        "property_type": _clean(row.get("property_type")),
        "sale_date": _date(row, "sale_date", required=True),
        "building_area_sf": _num(row, "building_area_sf"),
        "sale_price": _num(row, "sale_price", required=True),
        "sale_price_psf": _num(row, "sale_price_psf"),
        "cap_rate": _num(row, "cap_rate"),
        "occupancy_percent": _num(row, "occupancy_percent"),
        "buyer": _clean(row.get("buyer")),
        "seller": _clean(row.get("seller")),
        "source": _clean(row.get("source")),
    }
    # Derive $/SF when it is missing but derivable.
    if parsed["sale_price_psf"] is None and parsed["building_area_sf"]:
        parsed["sale_price_psf"] = round(parsed["sale_price"] / parsed["building_area_sf"], 2)
    return parsed


def parse_availability_row(row: dict) -> dict[str, Any]:
    return {
        "property_name": _clean(row.get("property_name")),
        "address": _require_address(row),
        "city": _clean(row.get("city")),
        "state": _clean(row.get("state")),
        "suite_number": _clean(row.get("suite_number")),
        "area_sf": _num(row, "area_sf"),
        "asking_rent_psf": _num(row, "asking_rent_psf"),
        "rent_type": _clean(row.get("rent_type")),
        "available_date": _date(row, "available_date"),
        "status": _clean(row.get("status")),
        "record_date": _date(row, "record_date", required=True),
    }


_PARSERS = {
    "lease_comps": parse_lease_comp_row,
    "sale_comps": parse_sale_comp_row,
    "availability": parse_availability_row,
}


def parse_csv(content: bytes | str, kind: str) -> tuple[list[dict], list[dict]]:
    """Parse a CSV upload. Returns (parsed_rows, errors).

    Each error is {"row": 1-based data row number, "error": message}. Good rows
    are still imported when some rows fail, so one bad line does not block a
    thousand good ones.
    """
    parser = _PARSERS[kind]
    parsed: list[dict] = []
    errors: list[dict] = []
    for i, row in enumerate(_read_rows(content), start=1):
        try:
            parsed.append(parser(row))
        except RowError as exc:
            errors.append({"row": i, "error": str(exc)})
    return parsed, errors
