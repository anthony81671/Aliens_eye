#!/usr/bin/env python3
"""CRE BOV toolkit — a Claude-native, serverless version of the platform.

One SQLite file holds everything (keep it in your Obsidian vault to sync it);
BOV reports export as branded PDFs and as Markdown notes with YAML
frontmatter for Obsidian. Reuses the platform's tested business logic from
backend/app/services — no server, database daemon, or frontend required.

Database location (first match wins):
  --db PATH argument, BOV_DB environment variable, ./bov.db

Markdown export location (first match wins):
  --vault PATH argument, BOV_VAULT environment variable, current directory
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.services import importer, matching, ranking, valuation  # noqa: E402

SCHEMA = """
CREATE TABLE IF NOT EXISTS properties (
    id INTEGER PRIMARY KEY,
    name TEXT,
    address TEXT NOT NULL,
    city TEXT,
    state TEXT,
    property_type TEXT,
    building_class TEXT,
    year_built INTEGER,
    building_area_sf REAL,
    latitude REAL,
    longitude REAL,
    notes TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS lease_comps (
    id INTEGER PRIMARY KEY,
    property_id INTEGER REFERENCES properties(id),
    lease_date TEXT,
    area_sf REAL,
    rent_psf REAL,
    rent_type TEXT,
    term_months INTEGER,
    transaction_type TEXT,
    concessions TEXT,
    source TEXT,
    match_flag TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS sale_comps (
    id INTEGER PRIMARY KEY,
    property_id INTEGER REFERENCES properties(id),
    sale_date TEXT,
    sale_price REAL,
    sale_price_psf REAL,
    cap_rate REAL,
    building_area_sf REAL,
    occupancy_percent REAL,
    buyer TEXT,
    seller TEXT,
    source TEXT,
    match_flag TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS availabilities (
    id INTEGER PRIMARY KEY,
    property_id INTEGER REFERENCES properties(id),
    record_date TEXT,
    suite TEXT,
    area_sf REAL,
    asking_rent_psf REAL,
    rent_type TEXT,
    available_date TEXT,
    status TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS bov_projects (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    subject_property_id INTEGER REFERENCES properties(id),
    client TEXT,
    broker TEXT,
    valuation_date TEXT,
    status TEXT DEFAULT 'draft',
    narrative TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS bov_selected_comps (
    bov_id INTEGER REFERENCES bov_projects(id),
    comp_type TEXT CHECK (comp_type IN ('sale', 'lease')),
    comp_id INTEGER,
    adjustment_percent REAL DEFAULT 0,
    PRIMARY KEY (bov_id, comp_type, comp_id)
);
CREATE TABLE IF NOT EXISTS valuation_results (
    id INTEGER PRIMARY KEY,
    bov_id INTEGER REFERENCES bov_projects(id),
    method TEXT,
    low REAL, mid REAL, high REAL,
    value_per_sf REAL,
    detail_json TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);
"""


def db_path(args) -> Path:
    return Path(args.db or os.environ.get("BOV_DB") or "bov.db").expanduser()


def connect(args) -> sqlite3.Connection:
    path = db_path(args)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def vault_dir(args) -> Path:
    return Path(getattr(args, "vault", None) or os.environ.get("BOV_VAULT") or ".").expanduser()


def money(v) -> str:
    return f"${v:,.0f}" if v is not None else "—"


# --- Property matching (shared by all importers) ---

def match_or_create_property(conn, row: dict) -> tuple[int, str]:
    """Return (property_id, 'match' | 'review' | 'new') using the platform matcher."""
    best_id, best_score = None, 0.0
    for prop in conn.execute("SELECT id, address, city, state FROM properties"):
        score = matching.match_score(
            row["address"], prop["address"],
            row.get("city"), prop["city"],
            row.get("state"), prop["state"],
        )
        if score > best_score:
            best_id, best_score = prop["id"], score

    outcome = matching.classify_match(best_score)
    if outcome in ("match", "review") and best_id is not None:
        return best_id, outcome

    cur = conn.execute(
        "INSERT INTO properties (name, address, city, state, property_type, building_class, building_area_sf) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (row.get("property_name"), row["address"], row.get("city"), row.get("state"),
         row.get("property_type"), row.get("building_class"), row.get("building_area_sf")),
    )
    return cur.lastrowid, "new"


# --- Commands ---

def cmd_init(args):
    conn = connect(args)
    conn.close()
    print(f"Database ready: {db_path(args)}")


def cmd_add_property(args):
    conn = connect(args)
    cur = conn.execute(
        "INSERT INTO properties (name, address, city, state, property_type, building_class, "
        "year_built, building_area_sf, latitude, longitude, notes) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (args.name, args.address, args.city, args.state, args.type, getattr(args, "class"),
         args.year_built, args.area_sf, args.lat, args.lon, args.notes),
    )
    conn.commit()
    print(f"Property #{cur.lastrowid}: {args.address}" + (f", {args.city}" if args.city else ""))


def cmd_properties(args):
    conn = connect(args)
    query = "SELECT * FROM properties"
    params: tuple = ()
    if args.q:
        query += " WHERE address LIKE ? OR name LIKE ? OR city LIKE ?"
        params = (f"%{args.q}%",) * 3
    rows = conn.execute(query + " ORDER BY id", params).fetchall()
    if not rows:
        print("No properties.")
        return
    for p in rows:
        sf = f"{p['building_area_sf']:,.0f} SF" if p["building_area_sf"] else "— SF"
        print(f"#{p['id']:<4} {p['address']:<28} {p['city'] or '—':<14} {p['state'] or '—':<3} "
              f"{p['property_type'] or '—':<11} {sf:>12}  {p['name'] or ''}")


def cmd_import(args):
    kind_map = {"lease-comps": "lease_comps", "sale-comps": "sale_comps", "availability": "availability"}
    kind = kind_map[args.kind]
    rows, errors = importer.parse_csv(Path(args.file).read_bytes(), kind)
    conn = connect(args)
    outcomes = {"match": 0, "review": 0, "new": 0}
    for row in rows:
        prop_id, outcome = match_or_create_property(conn, row)
        outcomes[outcome] += 1
        flag = "review" if outcome == "review" else None
        if kind == "lease_comps":
            conn.execute(
                "INSERT INTO lease_comps (property_id, lease_date, area_sf, rent_psf, rent_type, "
                "term_months, transaction_type, concessions, source, match_flag) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (prop_id, str(row["lease_date"]), row["area_sf"], row["rent_psf"], row.get("rent_type"),
                 row.get("lease_term_months"), row.get("transaction_type"), row.get("concessions"),
                 row.get("source"), flag),
            )
        elif kind == "sale_comps":
            conn.execute(
                "INSERT INTO sale_comps (property_id, sale_date, sale_price, sale_price_psf, cap_rate, "
                "building_area_sf, occupancy_percent, buyer, seller, source, match_flag) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (prop_id, str(row["sale_date"]), row["sale_price"], row.get("sale_price_psf"),
                 row.get("cap_rate"), row.get("building_area_sf"), row.get("occupancy_percent"),
                 row.get("buyer"), row.get("seller"), row.get("source"), flag),
            )
        else:
            conn.execute(
                "INSERT INTO availabilities (property_id, record_date, suite, area_sf, asking_rent_psf, "
                "rent_type, available_date, status) VALUES (?,?,?,?,?,?,?,?)",
                (prop_id, str(row["record_date"]), row.get("suite_number"), row.get("area_sf"),
                 row.get("asking_rent_psf"), row.get("rent_type"),
                 str(row["available_date"]) if row.get("available_date") else None, row.get("status")),
            )
    conn.commit()
    print(f"Imported {len(rows)} row(s): {outcomes['match']} matched existing properties, "
          f"{outcomes['new']} new, {outcomes['review']} flagged for review.")
    for err in errors:
        print(f"  ! row {err['row']}: {err['error']}")


def cmd_comps(args):
    conn = connect(args)
    if args.kind == "sales":
        rows = conn.execute(
            "SELECT s.*, p.address, p.city, p.name FROM sale_comps s "
            "JOIN properties p ON p.id = s.property_id ORDER BY s.sale_date DESC"
        ).fetchall()
        for c in rows:
            cap = f"{c['cap_rate']*100:.2f}%" if c["cap_rate"] else "—"
            flag = " [REVIEW]" if c["match_flag"] else ""
            print(f"#{c['id']:<4} {c['sale_date']}  {money(c['sale_price']):>13}  "
                  f"${c['sale_price_psf'] or 0:>7,.2f}/SF  cap {cap:<7} {c['address']}, {c['city'] or ''}{flag}")
    else:
        rows = conn.execute(
            "SELECT l.*, p.address, p.city FROM lease_comps l "
            "JOIN properties p ON p.id = l.property_id ORDER BY l.lease_date DESC"
        ).fetchall()
        for c in rows:
            flag = " [REVIEW]" if c["match_flag"] else ""
            print(f"#{c['id']:<4} {c['lease_date']}  {c['area_sf'] or 0:>9,.0f} SF  "
                  f"${c['rent_psf'] or 0:>6,.2f}/SF {c['rent_type'] or '—':<13} {c['address']}, {c['city'] or ''}{flag}")
    if not rows:
        print("No comps.")


def _rank_factors(conn, subject, comp_type: str, comp) -> dict:
    prop = conn.execute("SELECT * FROM properties WHERE id = ?", (comp["property_id"],)).fetchone()
    comp_area = comp["building_area_sf"] if comp_type == "sale" else comp["area_sf"]
    comp_date = comp["sale_date"] if comp_type == "sale" else comp["lease_date"]

    distance = None
    if all(v is not None for v in (subject["latitude"], subject["longitude"], prop["latitude"], prop["longitude"])):
        distance = ranking.haversine_miles(subject["latitude"], subject["longitude"],
                                           prop["latitude"], prop["longitude"])
    size_diff = (
        ranking.size_difference_percent(subject["building_area_sf"], comp_area)
        if subject["building_area_sf"] and comp_area else 0.0
    )
    age_diff = (abs(subject["year_built"] - prop["year_built"])
                if subject["year_built"] and prop["year_built"] else 0.0)
    months_old = ((date.today() - date.fromisoformat(comp_date)).days / 30.44) if comp_date else 0.0
    return {
        "distance_miles": distance,
        "size_difference_percent": size_diff,
        "age_difference_years": age_diff,
        "date_age_months": months_old,
        "same_submarket": bool(subject["city"] and prop["city"]
                               and subject["city"].lower() == prop["city"].lower()),
        "same_property_type": bool(subject["property_type"] and prop["property_type"]
                                   and subject["property_type"].lower() == prop["property_type"].lower()),
        "address": f"{prop['address']}, {prop['city'] or ''}",
    }


def cmd_rank(args):
    conn = connect(args)
    subject = conn.execute("SELECT * FROM properties WHERE id = ?", (args.subject,)).fetchone()
    if subject is None:
        sys.exit(f"No property #{args.subject}")
    table = "sale_comps" if args.type == "sale" else "lease_comps"
    comp_ids = ([int(i) for i in args.ids.split(",")] if args.ids
                else [r["id"] for r in conn.execute(f"SELECT id FROM {table}")])
    scored = []
    for cid in comp_ids:
        comp = conn.execute(f"SELECT * FROM {table} WHERE id = ?", (cid,)).fetchone()
        if comp is None:
            continue
        f = _rank_factors(conn, subject, args.type, comp)
        score = ranking.rank_comp(
            distance_miles=f["distance_miles"] if f["distance_miles"] is not None else 100.0,
            size_difference_percent=f["size_difference_percent"],
            age_difference_years=f["age_difference_years"],
            date_age_months=f["date_age_months"],
            same_submarket=f["same_submarket"],
            same_property_type=f["same_property_type"],
            quality_score=0,
        )
        scored.append((score, cid, f))
    scored.sort(reverse=True)
    print(f"Ranked {args.type} comps vs #{subject['id']} {subject['address']}:")
    for score, cid, f in scored:
        dist = f"{f['distance_miles']:.2f} mi" if f["distance_miles"] is not None else "no coords"
        print(f"  {score:>6.2f}  #{cid:<4} {dist:<10} size {f['size_difference_percent']:+.0f}%  "
              f"{f['date_age_months']:.0f} mo old  {f['address']}")


def cmd_project(args):
    conn = connect(args)
    action = args.action

    if action == "create":
        cur = conn.execute(
            "INSERT INTO bov_projects (name, subject_property_id, client, broker, valuation_date) "
            "VALUES (?,?,?,?,?)",
            (args.name, args.subject, args.client, args.broker,
             args.valuation_date or date.today().isoformat()),
        )
        conn.commit()
        print(f"BOV project #{cur.lastrowid}: {args.name}")
        return

    project = conn.execute("SELECT * FROM bov_projects WHERE id = ?", (args.id,)).fetchone()
    if project is None:
        sys.exit(f"No BOV project #{args.id}")
    subject = conn.execute("SELECT * FROM properties WHERE id = ?",
                           (project["subject_property_id"],)).fetchone()

    if action == "select":
        adjustments = {}
        for pair in (args.adjust or "").split(","):
            if "=" in pair:
                cid, pct = pair.split("=")
                adjustments[int(cid)] = float(pct)
        conn.execute("DELETE FROM bov_selected_comps WHERE bov_id = ?", (project["id"],))
        count = 0
        for comp_type, ids in (("sale", args.sales), ("lease", args.leases)):
            for cid in ([int(i) for i in ids.split(",")] if ids else []):
                conn.execute(
                    "INSERT INTO bov_selected_comps (bov_id, comp_type, comp_id, adjustment_percent) "
                    "VALUES (?,?,?,?)",
                    (project["id"], comp_type, cid, adjustments.get(cid, 0)),
                )
                count += 1
        conn.commit()
        print(f"Selected {count} comp(s) for BOV #{project['id']}.")
        return

    if action == "calculate":
        indications: dict[str, dict] = {}
        adjusted_psf = []
        for sel in conn.execute(
            "SELECT * FROM bov_selected_comps WHERE bov_id = ? AND comp_type = 'sale'", (project["id"],)
        ):
            comp = conn.execute("SELECT * FROM sale_comps WHERE id = ?", (sel["comp_id"],)).fetchone()
            if comp and comp["sale_price_psf"]:
                adjusted_psf.append(comp["sale_price_psf"] * (1 + sel["adjustment_percent"] / 100.0))
        if adjusted_psf and subject["building_area_sf"]:
            indications["sales_comparison"] = valuation.sales_comparison_value(
                adjusted_psf, subject["building_area_sf"])
        if args.noi and args.cap_rate:
            indications["income_capitalization"] = valuation.income_capitalization_range(
                args.noi, args.cap_rate, subject["building_area_sf"])
        if not indications:
            sys.exit("Nothing to calculate: select sale comps (with subject SF set) "
                     "and/or pass --noi and --cap-rate.")
        weights = json.loads(args.weights) if args.weights else None
        reconciled = valuation.reconcile_value(indications, weights)
        indications["reconciled"] = reconciled

        conn.execute("DELETE FROM valuation_results WHERE bov_id = ?", (project["id"],))
        for method, r in indications.items():
            conn.execute(
                "INSERT INTO valuation_results (bov_id, method, low, mid, high, value_per_sf, detail_json) "
                "VALUES (?,?,?,?,?,?,?)",
                (project["id"], method, r["low_value"], r["midpoint_value"], r["high_value"],
                 r.get("value_per_sf"), json.dumps({k: v for k, v in r.items() if k != "methods"})),
            )
        narrative = (
            f"The subject property at {subject['address']}"
            + (f", {subject['city']}, {subject['state']}" if subject["city"] else "")
            + (f" contains approximately {subject['building_area_sf']:,.0f} SF" if subject["building_area_sf"] else "")
            + f". Reconciling the value indications supports a range of {money(reconciled['low_value'])} "
              f"to {money(reconciled['high_value'])}, with a point estimate of "
              f"{money(reconciled['midpoint_value'])}. Drafted by software from broker-approved data; "
              "requires broker review before delivery."
        )
        conn.execute("UPDATE bov_projects SET narrative = ?, status = 'calculated' WHERE id = ?",
                     (narrative, project["id"]))
        conn.commit()
        for method, r in indications.items():
            print(f"  {method:<22} {money(r['low_value']):>14}  {money(r['midpoint_value']):>14}  "
                  f"{money(r['high_value']):>14}")
        return

    if action == "report":
        _write_reports(conn, args, project, subject)
        return

    sys.exit(f"Unknown action: {action}")


def _selected(conn, project, comp_type: str):
    table = "sale_comps" if comp_type == "sale" else "lease_comps"
    return conn.execute(
        f"SELECT c.*, p.address, p.city, p.name AS prop_name, s.adjustment_percent "
        f"FROM bov_selected_comps s JOIN {table} c ON c.id = s.comp_id "
        f"JOIN properties p ON p.id = c.property_id "
        f"WHERE s.bov_id = ? AND s.comp_type = ?",
        (project["id"], comp_type),
    ).fetchall()


def _results(conn, project) -> dict:
    return {
        r["method"]: {"low_value": r["low"], "midpoint_value": r["mid"], "high_value": r["high"]}
        for r in conn.execute("SELECT * FROM valuation_results WHERE bov_id = ?", (project["id"],))
    }


def _write_reports(conn, args, project, subject):
    results = _results(conn, project)
    sales = _selected(conn, project, "sale")
    leases = _selected(conn, project, "lease")

    out_paths = []
    if not args.md_only:
        from app.services.pdf_report import ReportData, generate_bov_pdf  # lazy: needs reportlab

        data = ReportData(
            project_name=project["name"],
            client_name=project["client"] or "Client",
            broker_name=project["broker"] or "Broker",
            valuation_date=date.fromisoformat(project["valuation_date"]),
            property_summary={
                "property_name": subject["name"], "address": subject["address"],
                "city": subject["city"], "state": subject["state"],
                "property_type": subject["property_type"], "building_class": subject["building_class"],
                "year_built": subject["year_built"],
                "building_area_sf": f"{subject['building_area_sf']:,.0f}" if subject["building_area_sf"] else None,
            },
            assumptions={},
            sale_comps=[{
                "property_name": c["prop_name"], "address": c["address"],
                "sale_date": c["sale_date"], "sale_price": c["sale_price"],
                "sale_price_psf": c["sale_price_psf"] or 0, "cap_rate": c["cap_rate"],
            } for c in sales],
            lease_comps=[{
                "property_name": c["prop_name"], "address": c["address"],
                "lease_date": c["lease_date"], "area_sf": c["area_sf"] or 0,
                "rent_psf": c["rent_psf"] or 0, "rent_type": c["rent_type"],
            } for c in leases],
            valuation_results=results,
            narrative=project["narrative"] or "",
            sources=["Local BOV database"],
        )
        pdf_path = vault_dir(args) / f"BOV - {project['name']}.pdf"
        pdf_path.parent.mkdir(parents=True, exist_ok=True)
        pdf_path.write_bytes(generate_bov_pdf(data))
        out_paths.append(pdf_path)

    md_path = vault_dir(args) / f"BOV - {project['name']}.md"
    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text(_markdown_note(project, subject, results, sales, leases))
    out_paths.append(md_path)
    for p in out_paths:
        print(f"Wrote {p}")


def _markdown_note(project, subject, results, sales, leases) -> str:
    reconciled = results.get("reconciled", {})
    lines = [
        "---",
        "type: bov",
        f"project: {project['name']}",
        f"subject: {subject['address']}, {subject['city'] or ''} {subject['state'] or ''}".rstrip(),
        f"property_type: {subject['property_type'] or ''}",
        f"valuation_date: {project['valuation_date']}",
        f"client: {project['client'] or ''}",
        f"broker: {project['broker'] or ''}",
        f"value_low: {round(reconciled['low_value']) if reconciled else ''}",
        f"value_mid: {round(reconciled['midpoint_value']) if reconciled else ''}",
        f"value_high: {round(reconciled['high_value']) if reconciled else ''}",
        f"status: {project['status']}",
        f"generated: {datetime.now().isoformat(timespec='seconds')}",
        "tags: [bov, cre]",
        "---",
        "",
        f"# BOV — {project['name']}",
        "",
        f"**Subject:** {subject['address']}, {subject['city'] or ''}, {subject['state'] or ''} — "
        f"{subject['property_type'] or 'commercial'}"
        + (f", {subject['building_area_sf']:,.0f} SF" if subject["building_area_sf"] else "")
        + (f", built {subject['year_built']}" if subject["year_built"] else ""),
        f"**Valuation date:** {project['valuation_date']}   **Client:** {project['client'] or '—'}",
        "",
        "## Recommended Value Range",
        "",
    ]
    if reconciled:
        lines += [f"**{money(reconciled['low_value'])} – {money(reconciled['high_value'])}** "
                  f"(point estimate {money(reconciled['midpoint_value'])})", ""]
    else:
        lines += ["_Not yet calculated._", ""]

    lines += ["## Value Indications", "", "| Method | Low | Midpoint | High |", "|---|---|---|---|"]
    for method, r in results.items():
        label = method.replace("_", " ").title()
        lines.append(f"| {label} | {money(r['low_value'])} | {money(r['midpoint_value'])} | {money(r['high_value'])} |")

    if sales:
        lines += ["", "## Selected Sale Comps", "",
                  "| Property | Date | Price | $/SF | Cap | Adj. |", "|---|---|---|---|---|---|"]
        for c in sales:
            cap = f"{c['cap_rate']*100:.2f}%" if c["cap_rate"] else "—"
            lines.append(f"| {c['prop_name'] or c['address']} | {c['sale_date']} | {money(c['sale_price'])} | "
                         f"${c['sale_price_psf'] or 0:,.2f} | {cap} | {c['adjustment_percent']:+.1f}% |")
    if leases:
        lines += ["", "## Selected Lease Comps", "",
                  "| Property | Date | SF | Rent/SF | Type |", "|---|---|---|---|---|"]
        for c in leases:
            lines.append(f"| {c['prop_name'] or c['address']} | {c['lease_date']} | {c['area_sf'] or 0:,.0f} | "
                         f"${c['rent_psf'] or 0:,.2f} | {c['rent_type'] or '—'} |")

    if project["narrative"]:
        lines += ["", "## Narrative (draft)", "", project["narrative"]]
    lines += ["", "---", "_Broker Opinion of Value — not an appraisal. Broker review required "
              "before any external delivery._", ""]
    return "\n".join(lines)


def cmd_projects(args):
    conn = connect(args)
    rows = conn.execute(
        "SELECT b.*, p.address FROM bov_projects b "
        "LEFT JOIN properties p ON p.id = b.subject_property_id ORDER BY b.id"
    ).fetchall()
    if not rows:
        print("No BOV projects.")
    for b in rows:
        print(f"#{b['id']:<4} {b['name']:<30} {b['status']:<11} {b['valuation_date']}  {b['address'] or ''}")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="bov", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--db", help="SQLite database path (default: $BOV_DB or ./bov.db)")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init", help="Create the database").set_defaults(func=cmd_init)

    p = sub.add_parser("add-property", help="Add a property record")
    p.add_argument("address")
    p.add_argument("--name")
    p.add_argument("--city")
    p.add_argument("--state")
    p.add_argument("--type")
    p.add_argument("--class", dest="class")
    p.add_argument("--year-built", type=int)
    p.add_argument("--area-sf", type=float)
    p.add_argument("--lat", type=float)
    p.add_argument("--lon", type=float)
    p.add_argument("--notes")
    p.set_defaults(func=cmd_add_property)

    p = sub.add_parser("properties", help="List/search properties")
    p.add_argument("--q")
    p.set_defaults(func=cmd_properties)

    p = sub.add_parser("import", help="Import a CSV")
    p.add_argument("kind", choices=["lease-comps", "sale-comps", "availability"])
    p.add_argument("file")
    p.set_defaults(func=cmd_import)

    p = sub.add_parser("comps", help="List comps")
    p.add_argument("kind", choices=["sales", "leases"])
    p.set_defaults(func=cmd_comps)

    p = sub.add_parser("rank", help="Rank comps against a subject property")
    p.add_argument("--subject", type=int, required=True)
    p.add_argument("--type", choices=["sale", "lease"], default="sale")
    p.add_argument("--ids", help="Comma-separated comp ids (default: all)")
    p.set_defaults(func=cmd_rank)

    p = sub.add_parser("project", help="BOV project workflow")
    p.add_argument("action", choices=["create", "select", "calculate", "report"])
    p.add_argument("id", nargs="?", type=int, help="Project id (all actions except create)")
    p.add_argument("--name")
    p.add_argument("--subject", type=int)
    p.add_argument("--client")
    p.add_argument("--broker")
    p.add_argument("--valuation-date")
    p.add_argument("--sales", help="select: comma-separated sale comp ids")
    p.add_argument("--leases", help="select: comma-separated lease comp ids")
    p.add_argument("--adjust", help="select: id=pct adjustments, e.g. 1=2.5,2=-1")
    p.add_argument("--noi", type=float, help="calculate: stabilized NOI")
    p.add_argument("--cap-rate", type=float, help="calculate: capitalization rate, e.g. 0.0675")
    p.add_argument("--weights", help='calculate: JSON method weights, e.g. {"income_capitalization":2}')
    p.add_argument("--vault", help="report: output directory (default: $BOV_VAULT or .)")
    p.add_argument("--md-only", action="store_true", help="report: skip the PDF")
    p.set_defaults(func=cmd_project)

    sub.add_parser("projects", help="List BOV projects").set_defaults(func=cmd_projects)

    args = parser.parse_args(argv)
    if args.command == "project" and args.action == "create":
        if not args.name or not args.subject:
            parser.error("project create requires --name and --subject")
    elif args.command == "project" and args.id is None:
        parser.error(f"project {args.action} requires a project id")
    args.func(args)


if __name__ == "__main__":
    main()
