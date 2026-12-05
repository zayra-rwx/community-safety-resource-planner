# Technical notes

Details moved from the README: deployment, the data pipeline, metric definitions,
the backend API and the earlier notebook workflow.

## Deploy on Streamlit Community Cloud

Use repository `zayra-rwx/community-safety-resource-planner`, branch `main`, main
file `app.py`, and Python 3.12 or 3.13 under Advanced settings. No secrets are
needed. Cloud installs from `requirements.txt`, which includes the pinned dashboard
requirements, and redeploys when `main` changes.

## Canonical data and reproducibility

- Raw: `data/raw/LAPD_NIBRS_Offenses_Dataset_20261004.csv` (178,693,032 bytes;
  489,956 physical lines; 489,955 data rows; 31 source columns).
- SHA-256: `97a8dbadafe60eee4b4d86e99769df3aaa23307d45539283879414f8760b39e5`.
- Processed: `data/processed/lapd_nibrs_offenses.parquet`, all 489,955 rows,
  45 source/derived/audit columns, approximately 24.46 MB with Zstandard compression.
- The cleaning command checks the exact approved source before writing outputs.
  Raw CSVs remain ignored, read-only, and outside ordinary Git; no LFS setup is needed.
- `data/raw/lapd_nibrs_offenses_raw.csv` and all existing notebook artifacts are
  preserved, but are not inputs to this Phase 2 pipeline.

Use Python 3.11 or later. From the repository root, use this setup path (Windows
PowerShell; use `.venv/bin/python` on macOS/Linux):

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-phase2.txt
.venv\Scripts\python.exe -m src.clean_data
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m src.validate_phase2
.venv\Scripts\python.exe -m src.analysis --top 10
```

Place the approved CSV at the exact raw path first. Dependencies are pinned in
`requirements-phase2.txt`: Pandas for tabular analysis, PyArrow for Parquet, and
pytest for tests. Existing Jupyter dependencies remain in `requirements.txt`.
Cleaning regenerates the Parquet, data-quality JSON and dictionary; validation
regenerates aggregate example outputs and reconciliation results. The decision
log is maintained documentation, not overwritten by cleaning.

## Monthly data refresh

The values above describe the original approved source (2026-10-04 download). The
approved source's identity now lives in `data/source_manifest.json`, which
`src/config.py` reads, so `verify_source` and the dashboard's hash check follow it.

`.github/workflows/monthly-data-refresh.yml` runs on the 1st of each month at 14:00
UTC (and from the Actions tab via "Run workflow", with an optional force switch). It
runs `python -m src.refresh`, which:

1. Skips if the portal's `rowsUpdatedAt` for `k7nn-b2ep` hasn't changed, or if the
   downloaded file is byte-identical to the approved source.
2. Pre-checks the download: the same 31 columns, and at least 98% of the previous
   row count.
3. Writes the new identity to the manifest, then runs `src.clean_data` and
   `src.validate_phase2` unchanged, plus `src.dashboard.check_load`, the app's own
   startup check. The first real refresh (Dec 1 file) passed cleaning and validation
   but failed this check: dates in the new format were stored at a different time
   precision, so the app would have refused to load. `parse_dates` now pins the
   original precision, and a test covers it.
4. Drift checks against the previous run: data must not end earlier, at most 0.1%
   unparseable dates, district count within ±2%, mapped coverage at least 99%, and
   nighttime offenses over the previous window within ±3% (late reports allowed).
5. Rewrites the README's data-scope numbers (between the `data-scope` markers) and
   writes `reports/refresh/latest.md`, including whether the city's streetlight
   dataset (`twzm-wihy`) has a newer version. Streetlight data is only checked, not
   downloaded.

Any failure restores every file it touched and exits nonzero, so nothing is
committed. If everything passes, the workflow runs `pytest`, which includes the
Streamlit `AppTest` load of `app.py`. It then commits to a `data-refresh/<date>`
branch, opens a pull request with the summary as its body, and merges it.
Streamlit Cloud redeploys from `main`. To roll back, revert that merge commit.

The portal's CSV export now writes dates as `05/15/2025 02:23:02 PM` instead of the
original `2025 May 15 02:23:02 PM`. `clean_data.parse_dates` accepts both, trying the
original format first, so the 2026-10-04 file cleans exactly as before.

After a refresh (or a failed one), run the `refresh-reviewer` agent
(`.claude/agents/refresh-reviewer.md`) in Claude Code. It runs the tests and the load check,
gets exact before/after facts from `python -m src.review_refresh --base <before> --head <after>`,
and writes a briefing to `docs/refresh-reviews/<date>.md`. It reports only.

Run it locally with `python -m src.refresh` (downloads about 180 MB), or with
`--csv <path>` to test a file you already have.

## Streetlight data

Implements the BUILD_SPEC section 5 extension.

- **Source:** City of Los Angeles STLIGHT, `data.lacity.org` dataset `twzm-wihy`,
  Bureau of Street Lighting, CC0. Imported 2026-12-01 (portal update 2026-11-05):
  222,137 lights, all kept. Every `SLID` is unique, every `POINT (lon lat)` parses,
  and none fall outside the coordinate box. Statuses: AsBuilt 210,504, Energized
  9,665, Not BSL Maintained 1,967, blank 1. All are included; the file has no
  outage or brightness field.
- **Build:** `python -m src.streetlights --download` (or `--csv <file>`) writes
  `data/processed/streetlights.parquet`, `data/processed/offense_streetlight.parquet`
  and `reports/streetlights/quality.json`. The raw CSV stays in `data/raw/`
  (ignored by Git). The monthly refresh runs `--offenses-only` so distances follow
  each new NIBRS month; a newer streetlight file is only flagged in its summary.
- **Measures:** for each offense with valid coordinates, the nearest-light distance
  and the count of lights within 150 ft (inclusive), from a `scipy` KD-tree.
  The Overview table and Compare count, per district, the selected mapped nighttime
  offenses with no listed light within 150 ft; District Evidence shows that share and
  the median distance ("typical distance"). The maps show listed lights as layers:
  powered (city record "Energized") in yellow, power unknown in grey.
- **Distance method:** BUILD_SPEC names EPSG:2229. To avoid a GIS dependency we use
  a local planar projection in US survey feet centred on 34.05, -118.25. Its scale
  error across the city is under 0.4% (under 1 ft at 150 ft).
  `tests/test_streetlights.py` checks it against great-circle distance at four
  points across the city, and checks the committed results against a brute-force
  great-circle search over all lights (agreement within 0.2 ft).
- **Isolation:** if the streetlight files are missing or invalid, the app shows an
  "unavailable" note and everything else works. A test confirms the ranked table
  is identical with and without streetlight data.
- **Limits:** offense points are LAPD hundred-block locations, so distances describe
  the recorded block, not the exact spot.

## Streetlight outage reports (MyLA311)

Display-only context, like the streetlight data: it never enters the score or ranks.

- **Source:** MyLA311 Cases 2026, `data.lacity.org` dataset `2cy6-i7zn`, cases of type
  "Streetlight Repair Services". First download 2026-12-05: 37,757 cases, 37,725 with a
  location, 20,631 open. Open means any status other than Closed or Cancelled, so a
  status the city adds later counts as open.
- **2025 gap:** MyLA311 cases from late March to December 2025 (`73a2-6ar5`) are
  published without a location, so they cannot be used. The older system's file
  (`h73f-gn57`) has locations but ends in late March 2025. On 2026-03-25 about 7,400
  cases were created in one hour with consecutive case numbers, most likely older
  requests moved into the new system. They keep their locations and count while open;
  `reports/outages/quality.json` records how many.
- **Build:** `python -m src.outages --download` (or `--csv <file>`) writes
  `data/processed/outage_reports.parquet`, `data/processed/offense_outage.parquet` and
  `reports/outages/quality.json`. Only case number, dates, status and coordinates
  (rounded to 5 decimals) are kept; no addresses. The raw CSV stays in `data/raw/`.
  The monthly refresh downloads the current cases, and recounts from the saved copy
  if the download fails.
- **Measure:** for each offense with valid coordinates, the number of open requests
  within 150 ft (inclusive), with the same distance method as the streetlights. The
  ranked table's "Open outage" column counts the selected mapped nighttime offenses
  with at least one.
- **Limits:** "open" is the status on the download date, not at the time of the
  offense. Reports show where people noticed and called, not every outage. A test
  confirms the ranked table is identical with and without this data.

## Canonical definitions

- One record represents one NIBRS offense. Count distinct nonmissing
  `UniqueNIBRNo`; never deduplicate on `CaseNo`. Remove only completely identical
  source rows. Retain and flag nonidentical repeated offense IDs for review;
  attribution-based analysis rejects those conflicts. The approved input has none.
- Trim surrounding text whitespace; preserve missingness, identifier formatting
  and category distinctions. Convert dates, numeric counts and coordinates to
  appropriate nullable types. Source date/time/coordinate text is retained in
  audit columns. See `reports/phase2/data_dictionary.csv` for every column.
- Preserve full history in Parquet. Metrics use inclusive occurrence dates from
  January 1, 2025 through the available maximum (September 19, 2026). Missing or
  invalid dates, times, district keys or offense IDs cannot enter district metrics.
- Nighttime is **18:00–05:59** using valid HHMM: hour 00–23, minute 00–59.
  Preserve `0000` as midnight, flag it separately and include it in nighttime
  counts. This supersedes the historical notebook's 20:00 start and treatment
  of midnight. Invalid times remain in quality totals, excluded from metrics.
- Coordinates pass a broad inclusive box: latitude **33.5–34.9**, longitude
  **−118.9–−117.5**. Missing, nonnumeric, zero or outside-box values fail. These
  offenses still contribute to district metrics; they cannot enter map/spatial
  inputs. The box is a screening check, not a verified city boundary.
- **On-screen words for these terms:** persistence is shown as "regularity" (score part)
  and "% of months with offenses"; active months as "months with offenses"; eligible
  months as "months in the period"; eligible districts as "districts that match your
  filters". The definitions below are unchanged.
- Geographic unit: `RPT Dist No`; persistence unit: calendar month. Monthly
  outputs include zero-count months, including partial months intersecting the
  selected interval. Eligible months are the number of those calendar months;
  active months have at least one qualifying offense.
- **Persistence = active months / eligible months**; **average monthly nighttime
  offenses = nighttime offenses / eligible months**. Return zero for a zero
  denominator. No population-adjusted rates are calculated.
- **Priority score = (0.60 × frequency percentile + 0.40 × persistence percentile)
  × 100**. Percentiles use ascending average rank divided by district count
  (`rank(method="average", pct=True)`), within [0, 1]. Districts represented after
  date/area/offense/crime-against/premise filters form the universe, including
  districts with only daytime offenses. A district with zero nighttime offenses
  has score zero. District display/comparison selection never changes that
  universe, percentile, score, or rank. Compute without rounding, then sort score,
  nighttime count, persistence descending and numeric district code ascending
  (source string breaks any residual tie).
- Recent counts use the latest up to three **complete calendar months** contained
  in the selected interval, capped by the canonical maximum date, before
  categorical filtering. Zero-offense months remain eligible. Partial start/end
  months are excluded. Return period labels; no complete months means zero and
  no period. The default recent period is June 1–August 31, 2026.
- Streetlight proximity means, for each offense with valid coordinates, the
  distance to the nearest listed light and the number of distinct listed lights
  within **150 feet** (inclusive). It is context only and is not included in
  scoring. See "Streetlight data" below.

## Reusable backend

```python
from src.analysis import (
    Filters, load_processed, filter_offenses, nighttime_offenses,
    count_nighttime_offenses, monthly_counts, ranked_districts,
    category_summary, compare_districts, recent_period,
)

data = load_processed()
filters = Filters(start="2025-01-01", end="2026-09-19", areas=("Central",))
ranking = ranked_districts(data, filters)
monthly = monthly_counts(data, filters)
mapped = nighttime_offenses(data, filters, mapped_only=True)
categories = category_summary(data, "NIBR Description", filters)
premises = category_summary(data, "Premise Desc", filters)
comparison = compare_districts(data, ranking.head(2)["RPT Dist No"], filters)
```

Pass the canonical full frame and explicit `Filters` to each function. Filter
options are `start`, `end`, `areas`, `districts`, `codes`, `descriptions`,
`crime_against`, and `premises`. `None` means unrestricted; an empty tuple means
no selections and produces empty results. Multiple category filters intersect.
Functions return new dataframes/scalars/dictionaries and do not mutate inputs.
Do not prefilter the canonical frame to selected display districts before ranking.
Unknown premises are labeled `Unknown` only in summary output.

## Reports and limitations

`reports/phase2/` contains `data_quality.json`, `cleaning_decisions.md`,
`data_dictionary.csv`, `backend_validation.json`, `district_ranking.csv`,
`example_comparison_monthly.csv`, `offense_summary.csv`, and `premise_summary.csv`.
Tests cover time boundaries, duplicates, coordinate eligibility, dates, zero-filled
months, denominators, score weights, deterministic ties, comparison invariance,
categorical filters, empty results and source verification failures.

Reported offenses are not all actual offenses. Reporting-system changes, historical
date anomalies, approximate locations, missing data, and midnight source conventions
limit interpretation. The newest month may be incomplete; complete calendar months
can still have reporting delays. The coordinate box does not establish jurisdiction.
Multiple area labels in a district are shown together rather than silently choosing
one. No verified district population denominator is available. Streetlights are
listed assets only (no outage or brightness data). No causal effect, danger
prediction or enforcement recommendation is inferred.

## Historical notebook workflow (preserved)

## Project

This project cleans the LAPD NIBRS Offenses Dataset to support prioritization of geographic areas for on-site street-lighting assessments. The analysis does not claim that lighting conditions caused reported offenses.

## Data source

- **Dataset:** LAPD NIBRS Offenses Dataset.
- **Official source:** https://data.lacity.org/Public-Safety/LAPD-NIBRS-Offenses-Dataset/k7nn-b2ep
- **Raw filename:** `lapd_nibrs_offenses_raw.csv`.
- **Download date:** October 3, 2026 (confirmed by Olga).
- **Version (SHA-256):** `8003ffd45a3e17938913b5794a5bad0a8078bfafec736591123005212614d1cf`.
- **Coverage:** Supplied export, not the earlier 2,500-row sample; completeness against the live dataset is unverified.

The original raw file is not modified and is excluded from Git.

## Files

- Cleaning notebook: `notebooks/data_cleaning.ipynb`.
- Raw data: `data/raw/lapd_nibrs_offenses_raw.csv`.
- Cleaned sample: `data/cleaned/lapd_nibrs_cleaned_sample.csv`.
- Decision log: `data/cleaned/cleaning_decision_log.csv`.
- Record verification: `data/cleaned/five_record_checks.csv`.
- Dependencies: `requirements.txt`.

## How to run

1. From the repository root, install dependencies with `pip install -r requirements.txt`.
2. Place the original LAPD CSV at `data/raw/lapd_nibrs_offenses_raw.csv`.
3. Open `notebooks/data_cleaning.ipynb` and select the Python environment with the installed dependencies.
4. Run all cells from top to bottom.
5. Find the three generated outputs in `data/cleaned/`.

## Expected outputs

- `lapd_nibrs_cleaned_sample.csv`: Up to 50 cleaned records with selection reasons.
- `cleaning_decision_log.csv`: Cleaning rules, reasons, affected counts, and limitations.
- `five_record_checks.csv`: Expected and actual results for five individual record checks.

Audits, reconciliation, metrics, and compact district/month previews are displayed in the notebook. Complete result tables remain in memory; their shapes appear in section 11. The full cleaned master remains in memory as `df`. No builder script is needed.

## Submission information

- **Branch:** `Olga`.
- **Branch URL:** https://github.com/zayra-rwx/community-safety-resource-planner/tree/Olga.
- Verified analysis commit: 23b559daa432455ea86fa43a7403a1cf6f4fa055
