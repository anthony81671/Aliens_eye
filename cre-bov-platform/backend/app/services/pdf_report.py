"""BOV report PDF generation with reportlab.

Renders the 21-section report structure from already-approved data. The
caller assembles a ``ReportData`` payload; nothing here queries the database.
"""

from __future__ import annotations

import io
from dataclasses import dataclass, field
from datetime import date

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

DISCLOSURE_TEXT = (
    "This Broker Opinion of Value (BOV) is an opinion of probable value prepared "
    "by a licensed real estate broker for the exclusive use of the named client. "
    "It is not an appraisal and has not been prepared in accordance with USPAP. "
    "Portions of the analysis were assisted by software, including AI-based "
    "document extraction; all facts, comparable selections, assumptions, and "
    "conclusions have been reviewed and approved by the signing broker. Values "
    "are estimates based on information believed reliable but not guaranteed."
)

SECTION_TITLES = [
    "Executive Summary",
    "Assignment and Valuation Date",
    "Property Overview",
    "Location Overview",
    "Building and Tenancy Information",
    "Rent-Roll Summary",
    "Lease-Expiration Schedule",
    "Market Overview",
    "Selected Lease Comparables",
    "Selected Sale Comparables",
    "Current Availability Comparison",
    "Valuation Assumptions",
    "Sales-Comparison Analysis",
    "Income-Capitalization Analysis",
    "Reconciliation of Value Indications",
    "Recommended Value Range",
    "Risks and Opportunities",
    "Sources and Methodology",
    "Disclosures",
    "Broker Signature",
]


@dataclass
class ReportData:
    project_name: str
    client_name: str
    broker_name: str
    valuation_date: date
    property_summary: dict
    assumptions: dict
    lease_comps: list[dict] = field(default_factory=list)
    sale_comps: list[dict] = field(default_factory=list)
    availabilities: list[dict] = field(default_factory=list)
    valuation_results: dict = field(default_factory=dict)
    narrative: str = ""
    sources: list[str] = field(default_factory=list)


def _money(value) -> str:
    if value is None:
        return "—"
    return f"${value:,.0f}"


def _table(headers: list[str], rows: list[list[str]]) -> Table:
    table = Table([headers] + rows, hAlign="LEFT")
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f3a5f")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#eef2f7")]),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    return table


def generate_bov_pdf(data: ReportData) -> bytes:
    """Render the report and return the PDF bytes."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        title=data.project_name,
        leftMargin=0.8 * inch,
        rightMargin=0.8 * inch,
    )
    styles = getSampleStyleSheet()
    h1 = styles["Heading1"]
    h2 = styles["Heading2"]
    body = styles["BodyText"]
    cover_style = ParagraphStyle("Cover", parent=h1, fontSize=26, spaceAfter=18)

    story = []

    # 1. Cover page
    story.append(Spacer(1, 2 * inch))
    story.append(Paragraph("Broker Opinion of Value", cover_style))
    story.append(Paragraph(data.project_name, h1))
    story.append(Spacer(1, 0.3 * inch))
    story.append(Paragraph(f"Prepared for: {data.client_name}", body))
    story.append(Paragraph(f"Prepared by: {data.broker_name}", body))
    story.append(Paragraph(f"Valuation date: {data.valuation_date.isoformat()}", body))
    story.append(PageBreak())

    def section(title: str):
        story.append(Paragraph(title, h2))

    # 2. Executive summary
    section("Executive Summary")
    reconciled = data.valuation_results.get("reconciled", {})
    if reconciled:
        story.append(
            Paragraph(
                f"Recommended value range: {_money(reconciled.get('low_value'))} to "
                f"{_money(reconciled.get('high_value'))}, with a point estimate of "
                f"{_money(reconciled.get('midpoint_value'))}.",
                body,
            )
        )
    if data.narrative:
        story.append(Paragraph(data.narrative, body))

    # 3. Assignment
    section("Assignment and Valuation Date")
    story.append(
        Paragraph(
            f"This BOV was prepared for {data.client_name} with a valuation date of "
            f"{data.valuation_date.isoformat()}. The intended use is internal decision "
            "support; it is not an appraisal.",
            body,
        )
    )

    # 4-6. Property / location / building & tenancy
    section("Property Overview")
    prop_rows = [[k.replace("_", " ").title(), str(v)] for k, v in data.property_summary.items() if v is not None]
    if prop_rows:
        story.append(_table(["Attribute", "Value"], prop_rows))
    section("Location Overview")
    story.append(Paragraph(data.property_summary.get("location_notes") or "See market overview.", body))
    section("Building and Tenancy Information")
    story.append(Paragraph(data.property_summary.get("tenancy_notes") or "See rent-roll summary.", body))

    # 7-8. Rent roll / expirations (populated when rent-roll data is loaded)
    section("Rent-Roll Summary")
    story.append(Paragraph("Rent-roll detail is attached when a rent roll has been imported.", body))
    section("Lease-Expiration Schedule")
    story.append(Paragraph("Expiration detail is attached when a rent roll has been imported.", body))

    # 9. Market overview
    section("Market Overview")
    story.append(Paragraph(data.property_summary.get("market_notes") or "Market-report summary pending.", body))

    # 10. Lease comps
    section("Selected Lease Comparables")
    if data.lease_comps:
        rows = [
            [
                c.get("property_name") or c.get("address", ""),
                str(c.get("lease_date", "")),
                f"{c.get('area_sf', 0):,.0f}",
                f"${c.get('rent_psf', 0):,.2f}",
                c.get("rent_type") or "",
            ]
            for c in data.lease_comps
        ]
        story.append(_table(["Property", "Date", "SF", "Rent/SF", "Type"], rows))
    else:
        story.append(Paragraph("No lease comparables selected.", body))

    # 11. Sale comps
    section("Selected Sale Comparables")
    if data.sale_comps:
        rows = [
            [
                c.get("property_name") or c.get("address", ""),
                str(c.get("sale_date", "")),
                _money(c.get("sale_price")),
                f"${c.get('sale_price_psf', 0):,.2f}",
                f"{c.get('cap_rate') * 100:.2f}%" if c.get("cap_rate") else "—",
            ]
            for c in data.sale_comps
        ]
        story.append(_table(["Property", "Date", "Price", "$/SF", "Cap Rate"], rows))
    else:
        story.append(Paragraph("No sale comparables selected.", body))

    # 12. Availability
    section("Current Availability Comparison")
    if data.availabilities:
        rows = [
            [
                a.get("property_name") or a.get("address", ""),
                a.get("suite_number") or "",
                f"{a.get('area_sf', 0):,.0f}",
                f"${a.get('asking_rent_psf', 0):,.2f}",
                a.get("status") or "",
            ]
            for a in data.availabilities
        ]
        story.append(_table(["Property", "Suite", "SF", "Asking/SF", "Status"], rows))
    else:
        story.append(Paragraph("No competing availability records loaded.", body))

    # 13. Assumptions
    section("Valuation Assumptions")
    assumption_rows = [
        [k.replace("_", " ").title(), str(v)] for k, v in data.assumptions.items() if v is not None
    ]
    if assumption_rows:
        story.append(_table(["Assumption", "Value"], assumption_rows))

    # 14-16. Method analyses and reconciliation
    for key, title in (
        ("sales_comparison", "Sales-Comparison Analysis"),
        ("income_capitalization", "Income-Capitalization Analysis"),
        ("reconciled", "Reconciliation of Value Indications"),
    ):
        section(title)
        result = data.valuation_results.get(key)
        if result:
            story.append(
                _table(
                    ["Low", "Midpoint", "High"],
                    [[_money(result.get("low_value")), _money(result.get("midpoint_value")), _money(result.get("high_value"))]],
                )
            )
        else:
            story.append(Paragraph("Not calculated.", body))

    # 17. Recommended range
    section("Recommended Value Range")
    if reconciled:
        story.append(
            Paragraph(
                f"{_money(reconciled.get('low_value'))} — {_money(reconciled.get('high_value'))}",
                h1,
            )
        )
    else:
        story.append(Paragraph("Run the valuation calculation to populate this section.", body))

    # 18-19. Risks / sources
    section("Risks and Opportunities")
    story.append(Paragraph(data.property_summary.get("risk_notes") or "Reviewed with the broker.", body))
    section("Sources and Methodology")
    for source in data.sources or ["Internal records"]:
        story.append(Paragraph(f"• {source}", body))

    # 20. Disclosures
    section("Disclosures")
    story.append(Paragraph(DISCLOSURE_TEXT, body))

    # 21. Signature
    section("Broker Signature")
    story.append(Spacer(1, 0.6 * inch))
    story.append(Paragraph("_" * 40, body))
    story.append(Paragraph(data.broker_name, body))

    doc.build(story)
    return buffer.getvalue()
