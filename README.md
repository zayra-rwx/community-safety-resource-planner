# Community Safety Resource Planner: Streetlight Assessment

- **Live app:** https://community-safety-resource-planner-dso576.streamlit.app/ (no sign-in needed)
- **Demo video:** (6:02) https://uscedu-my.sharepoint.com/:v:/g/personal/jiatongy_usc_edu/IQC8gSWsIfIJQ7wyvWGkOpJIASDH6_kawtxu2hCkxE03kSA?e=Bu29cf
- **Response letter (final submission):** [docs/response-letter.md](docs/response-letter.md)

## Intended users and decision

The dashboard is for an LA Bureau of Street Lighting program manager deciding which
LAPD reporting districts should receive on-site lighting assessments first. It ranks
districts by how often and how consistently nighttime offenses are reported there.

Reported-offense patterns identify places for further assessment. They do not
establish that lighting conditions caused offenses or that additional lighting will
reduce them.

## Data scope

- **Source:** [LAPD NIBRS Offenses Dataset](https://data.lacity.org/Public-Safety/LAPD-NIBRS-Offenses-Dataset/k7nn-b2ep)
  from the City of Los Angeles open data portal.
<!-- data-scope:start -->
- **No random sample or row limit.** The app loads all 524,994 cleaned offense rows.
- **Date subset:** metrics use offenses that occurred from January 1, 2025 through
  November 14, 2026 (414,415 rows). Older records stay in the file but never
  enter the metrics or the app's date range.
- **Default results:** 195,294 nighttime offenses (18:00 through 05:59) across 1,164
  reporting districts. Of those offenses, 194,993 have valid map coordinates.
<!-- data-scope:end -->
- **Monthly refresh:** on the 1st of each month a GitHub workflow downloads the newest
  file, reruns cleaning and validation, and updates the app only if every check and
  test passes. The numbers above update with it; see
  [reports/refresh/latest.md](reports/refresh/latest.md) for the latest change.
- **Map:** coordinates are rounded to 3 decimal places for display. Offenses without
  valid coordinates still count for their district but do not appear on the map.

## Current limitations

- **Streetlights are context, not condition.** Streetlight locations come from the
  City of LA [STLIGHT dataset](https://data.lacity.org/d/twzm-wihy) (222,137 listed
  lights). It has no outage, brightness or working/not-working field. Open outage
  reports come from [MyLA311](https://data.lacity.org/d/2cy6-i7zn) (2026 requests only:
  late-March to December 2025 requests are published without a location) and show
  where people reported a problem, not every outage. Distances are measured from LAPD
  hundred-block points. Neither enters the priority score; rankings use reported-offense
  volume and regularity (months with offenses) only.
- Reported offenses are not all actual offenses, and recent months can still receive
  late reports. The newest month is partial, so the default view leaves it out.
- No verified district population exists, so no population-adjusted rates are shown.
- Some locations are approximate, and some two-digit district codes are area-level
  entries ranked as recorded.
- Recorded midnight (0000) may be a source convention for unknown times; it is kept
  and flagged.
- Rankings support assessment prioritization only. They are not predictions, danger
  labels or enforcement recommendations.

The app's **Methods and Data Quality** tab has the full list.

## Run the dashboard

Use Python 3.11 or later. From the repository root (Windows PowerShell; use
`.venv/bin/python` on macOS/Linux):

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-phase3.txt
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m streamlit run app.py
```

The app opens at http://localhost:8501. It needs only three committed files:
`data/processed/lapd_nibrs_offenses.parquet`, `reports/phase2/data_quality.json`
and `reports/phase2/data_dictionary.csv`. The raw CSV is not needed to run it. The
streetlight and 311 files in `data/processed/` and `reports/` are optional: without
them the app shows blanks for those columns and everything else works.

## Dashboard views

The dashboard opens on the **last 12 complete months** of data. A partial newest month is
left out so every month compares like with like. Any range back to January 1, 2025 can be
chosen in the sidebar. The data-scope numbers above and the saved reports use the full range.

- **Priority Overview:** ranked districts, totals, an approximate offense map, and
  the worklist CSV and metadata downloads. Two context columns sit beside the score
  and never change it: **No listed light** (offenses with no streetlight on the city
  list within 150 ft) and **Open outage** (offenses within 150 ft of a streetlight
  repair request still open in MyLA311; 2026 requests only, see
  [technical notes](docs/technical-notes.md)).
- **District Evidence:** one district's rank, score breakdown (volume and regularity
  points), monthly counts, months with offenses, offense and premise composition,
  the share of offenses with no listed light or an open outage report within 150 ft,
  a map with streetlight and outage layers, and **spots to check on site**: the
  ~100 m areas with the most nighttime offenses and no listed streetlight within
  150 ft, numbered on the map. Spots show their most common premise, because
  airports, ports, freeways and private lots have their own lighting that the city
  list does not include (district 1494 is labelled "LAX and surroundings" for this
  reason). Offenses recorded far outside their district (likely location errors)
  are left out of spots.
- **Compare Districts:** 2 to 5 districts with the Overview's columns plus months with
  offenses, side-by-side charts and monthly lines. Ranks match the Overview.
- **Methods and Data Quality:** limitations, how zeros are handled, definitions,
  streetlight and 311 methods, and technical details (source audit, files, load checks).

District labels such as `0182 · Central · near S Flower St` combine the official
code and LAPD area with the most common street recorded in that district. The street
is a landmark we derive, not an official name. The first two digits of a code are
the LAPD area; two-digit codes are area-level entries. Downloads keep plain codes,
so import `RPT Dist No` as text to retain leading zeros.

## Repository layout

| Path | Contents |
| --- | --- |
| `app.py` | Streamlit UI and session state |
| `src/analysis.py`, `src/clean_data.py`, `src/config.py`, `src/validate_phase2.py` | Backend: cleaning, metrics, validation |
| `src/streetlights.py`, `src/outages.py` | Streetlight and MyLA311 outage data: download, checks, distances to offenses |
| `src/refresh.py`, `src/review_refresh.py` | Monthly data refresh and the facts for its reviewer agent |
| `src/dashboard/` | Adapters, charts, map, export, loading, validation, settings and styling |
| `assets/` | Favicon |
| `.streamlit/config.toml` | Theme and app settings |
| `tests/` | Backend, label and app tests |
| `data/processed/`, `reports/phase2/` | Canonical data, quality report, dictionary and validation evidence |
| `audits/<name>/`, `change-requests.md` | Individual Module 9 audits and the shared change requests |
| `BUILD_SPEC.md`, `project-start.md`, `members.md` | Project specification, vision and team |
| `docs/technical-notes.md` | Deployment, metric definitions, backend API and earlier workflow |
| `docs/response-letter.md` | Final response letter: feedback, agent and skill, checks, tests, contributions |
| `docs/agent/`, `docs/refresh-reviews/` | Skill audit, agent decision log and the refresh-reviewer's reviews |

## Skill and agent in our workflow

**Skill (design):** we use the `hallmark-streamlit` Claude Code skill, written by teammate Jiatong
(Thomas) Yin ([github.com/jiatongy-svg/hallmark-streamlit](https://github.com/jiatongy-svg/hallmark-streamlit)),
a Streamlit port of [Hallmark](https://github.com/Nutlope/hallmark) (Together AI, MIT).
It lives in [.claude/skills/](.claude/skills/). Our PORTS instructions are in
[PORTS.md](.claude/skills/hallmark-streamlit/PORTS.md), its audit of the dashboard in
[docs/agent/hallmark-audit.md](docs/agent/hallmark-audit.md), and what we accepted or
rejected in [docs/agent/agent-log.md](docs/agent/agent-log.md).

**Agent (data review):** [`refresh-reviewer`](.claude/agents/refresh-reviewer.md) is a Claude Code
subagent with PORTS instructions. After each monthly data refresh, or when one fails, it runs the
test suite and the app's load check, gathers exact before/after facts with
`python -m src.review_refresh`, and writes a plain-language briefing for the planning manager in
`docs/refresh-reviews/`. It flags unusual changes and diagnoses failures, but it only reports and
proposes; it never edits code or data. In Claude Code, ask: "use the refresh-reviewer agent on the
latest refresh".

## Troubleshooting

- **Changes under `src/` don't appear, or an `AttributeError` names a new function:**
  stop the server with `Ctrl+C` and start it again. Refreshing the browser does not
  reload those modules.
- **A named data error appears on launch:** restore the file it names from `main`.
  The app never falls back to a sample or other dataset.
- **The map background is blank:** basemap tiles load from the internet. Metrics,
  charts and downloads keep working without them.
- **Some map points seem missing:** the map opens on where most points are. Zoom out;
  the caption under the map says how many plot outside the opening view.
- **Results are all 0:** a filter has "All" unticked with nothing chosen, which means
  no records. Tick "All" or use **Reset all to defaults**.

Metric definitions, deployment settings and the backend API are in
[docs/technical-notes.md](docs/technical-notes.md).
