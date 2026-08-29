---
name: cre-bov
description: Run the CRE BOV (Broker Opinion of Value) workflow directly in Claude with a local SQLite database — no server or web app. Use when the user wants to import lease/sale/availability comps from CSV, search or rank comparables, value a property (sales comparison, income capitalization, reconciliation), or produce a BOV as a PDF and an Obsidian Markdown note. Triggers on "BOV", "value this property", "import comps", "rank comps", "comp database", "opinion of value".
---

# CRE BOV Toolkit

Claude is the interface for this workflow: the user talks, you run `bov.py`
commands and interpret the results. All data lives in one SQLite file; BOV
reports export as a PDF plus a Markdown note with YAML frontmatter that drops
straight into an Obsidian vault.

## Setup

The tool is `claude-toolkit/bov.py` (Python 3.10+, stdlib only except
`reportlab` for PDF export — if reportlab is missing, use `--md-only`).

Database resolution order: `--db PATH` → `$BOV_DB` → `./bov.db`.
Report output resolution order: `--vault PATH` → `$BOV_VAULT` → `.`.

**Storing in Obsidian:** point both at the vault so the database syncs with
it and notes land beside it, e.g.

```bash
export BOV_DB="$HOME/Obsidian/CRE/BOV/bov.db"
export BOV_VAULT="$HOME/Obsidian/CRE/BOV"
```

Ask the user once where their vault (or preferred data folder) is, then use
those paths consistently. `bov.py init` creates the database and folders.

## Cloud and mobile sessions (repo-hosted database)

When the session is remote (the user is on a phone or claude.ai/code) there
is no local vault or OneDrive access. In that case the database lives in the
repository at `cre-bov-platform/data/bov.db`:

- Set `BOV_DB=cre-bov-platform/data/bov.db` (relative to the repo root) for
  every command.
- **Pull before you start and commit + push `data/bov.db` after any change**
  — the container is ephemeral, so an unpushed database is lost when the
  session ends. Commit message: what was imported or valued.
- The user's source CSVs arrive as chat attachments (often exported from
  OneDrive); import them from wherever the harness saved them.
- Send generated PDFs and Markdown notes back to the user as files so they
  can save them to OneDrive or their vault; also commit them under
  `cre-bov-platform/data/reports/` so they persist with the database.
- Treat the repo as single-writer: finish and push in one session before
  starting BOV work in another, because SQLite files do not merge.

## Workflow

Follow this sequence when producing a BOV; individual steps also stand alone.

1. **Subject property** — `bov.py add-property "150 Main St" --city Chicago
   --state IL --type Office --area-sf 100000 --year-built 2001 --lat 41.8781
   --lon -87.6298`. Coordinates enable distance-based ranking; get them from
   the user or a geocode if available.
2. **Import comps** — `bov.py import lease-comps file.csv`, `import
   sale-comps file.csv`, `import availability file.csv`. Column formats are
   in the platform README (§11). The importer matches addresses against
   existing properties (different street numbers never merge); rows flagged
   `[REVIEW]` in listings need the user's confirmation. Report per-row errors
   to the user — good rows still import.
3. **Browse** — `bov.py properties [--q text]`, `bov.py comps sales|leases`.
4. **Rank** — `bov.py rank --subject ID --type sale [--ids 1,2,3]`. Scores
   blend distance, size, building age, recency, submarket, and property
   type. Present the ranking and let the user pick the comps.
5. **Project** —
   - `bov.py project create --name "..." --subject ID --client "..." --broker "..."`
   - `bov.py project select ID --sales 1,2,3 --adjust 1=2.5,2=-1`
     (adjustments are percent changes to comp $/SF, the user's call)
   - `bov.py project calculate ID --noi 1300000 --cap-rate 0.0675
     [--weights '{"income_capitalization":2}']` — runs sales comparison from
     the selected comps, income capitalization from NOI/cap rate, and a
     weighted reconciliation.
   - `bov.py project report ID [--vault DIR] [--md-only]` — writes
     `BOV - <name>.pdf` and `BOV - <name>.md`.
6. **List projects** — `bov.py projects`.

## Rules for Claude

- The broker owns every judgment call: comp selection, adjustments, NOI, cap
  rate, method weights, and the final range. Propose, show the math, and ask —
  never silently choose valuation inputs.
- Never present output as an appraisal; the report carries the BOV
  disclosure and the narrative is a draft requiring broker review.
- When a calculation looks off (cap rate above ~12% or below ~3%, $/SF wildly
  outside the comp range), flag it to the user instead of proceeding.
- The Markdown note's YAML frontmatter (value_low/mid/high, subject, dates)
  is what makes BOVs queryable in Obsidian — keep it intact when editing.
- The SQLite file is the source of truth. It is safe to query directly with
  `sqlite3` for anything the CLI doesn't expose (ad-hoc analytics, bulk
  fixes), but write through the CLI when a command exists.
