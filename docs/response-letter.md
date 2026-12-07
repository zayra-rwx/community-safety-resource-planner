# Response Letter: Community Safety Resource Planner

**DSO 576 Team Final Project** · Team: Zayra Martinez, Jiatong (Thomas) Yin, Olga Tovstogan,
Yu (Ansel) Lin, Caroline Romero

| | Link |
| --- | --- |
| **GitHub repo** | https://github.com/zayra-rwx/community-safety-resource-planner |
| **Live web app** (no sign-in) | https://community-safety-resource-planner-dso576.streamlit.app/ |
| **Demo video** (5-8 min) | https://uscedu-my.sharepoint.com/:v:/g/personal/jiatongy_usc_edu/IQC8gSWsIfIJQ7wyvWGkOpJIASDH6_kawtxu2hCkxE03kSA?e=Bu29cf |

**User and decision.** A planning manager at the LA Bureau of Street Lighting (BSL) decides which LAPD
reporting districts get an on-site lighting assessment first. Today BSL works mostly from MyLA311
repair requests, one complaint at a time. The app adds a district-level view: where nighttime offenses
are reported most often and most regularly, with listed streetlights and open 311 outage reports beside
each district, so a manager can defend a visit list instead of reacting to the loudest complaint.

**Example decision (default view, Nov 1, 2025 to Oct 31, 2026).** The top three districts score 85.57,
85.51 and 85.46: close to tied. 0182 (Central) and 0636 (Hollywood) go first. District 1494 is labelled
"LAX and surroundings": its high "No listed light" count comes from airport lighting that the city list
does not cover, and it has only 1 offense near an open outage report, so the manager can defend moving
it down. In District Evidence, 1525 (N Hollywood) shows five numbered "spots to check", led by Gilmore St
(7 nighttime offenses with no listed light within 150 ft), which gives the crew a street-level start.

---

## 1. Phase 3 feedback, item by item

> Instructor feedback: "Parts of your dashboard are too dense for a user to get the info. For example the
> score detail is not showing score in a nice way."

We split this into two items.

### Item 1. Parts of the dashboard are too dense (required)

**What we changed**

- **Header:** three figures (nighttime offenses, share with no listed light within 150 ft, districts with
  offenses every month) and one short line with the period and scope.
- **Overview table:** by default only Rank, district, Score, Nighttime and Trend, plus two streetlight
  context columns (was 11 columns); "All columns" shows the rest. Long captions became one line, with details in (?)
  tooltips. The duplicate "Data-quality summary" box was removed (it repeated the Methods tab).
- **District Evidence:** one opening line instead of a paragraph that repeated the figures; one row of
  four figures (Rank, Priority score, Nighttime reported offenses, Months with offenses).
- **Maps:** one-line captions; the color bar moved under the map so the map uses its full width.
- **Methods:** the three technical boxes are combined into one "Technical details" box.
- **Plain words:** "persistence" became "regularity" / "months with offenses", "eligible" became
  "districts that match your filters", "Original rank" became "Rank", and one date format is used
  throughout.

**Where to verify:** live app, Priority Overview and District Evidence tabs.
`tests/test_score_display.py::test_overview_table_is_compact_until_all_columns_is_on` checks the default
columns; `test_evidence_leads_with_four_figures_and_a_score_breakdown` checks the four figures.

### Item 2. Score detail is not shown in a nice way (required)

**What we changed**

- **District Evidence, "Why this score":** a plain sentence and a stacked bar split each score into its
  two parts, for example "Score 85.57 = 60.00 of 60 points for volume (how many nighttime offenses) +
  25.57 of 40 points for regularity (offenses in 12 of 12 months)."
- When a district ties on regularity, the sentence says so: many districts had offenses every month and
  share the top regularity rank, so a perfect record earns only part of the 40 points.
- **Priority Overview, "How the priority score works":** the same split for every listed district,
  plus why streetlights are not in the score.
- Scores show 2 decimals everywhere, because the top districts are about 0.05 points apart.

**Where to verify:** live app, District Evidence ("Why this score") and Priority Overview ("How the
priority score works"). `tests/test_score_display.py` checks that the two parts add up to every
committed score.

---

## 2. Agents and Skills in our Workflow

We added one agent and one skill, each written with PORTS instructions (Purpose, Outputs, Rules,
Tools, Sources).

### Agent: `refresh-reviewer`

- **What it is:** a subagent (not a skill) that reviews each monthly LAPD data refresh. It runs the
  tests and load check, compares before-and-after facts, and writes a plain-language briefing for the
  manager. It may write only its review file.
- **Where it lives:** `.claude/agents/refresh-reviewer.md`, written directly in PORTS.
- **Its first review:** `docs/refresh-reviews/2026-12-01-trial.md`. **Our decision on each finding:**
  `docs/agent/agent-log.md` (rows 24-28).

#### Findings we accepted

The refresh summary claimed a merge that had not happened, and the validation report said streetlight
data was unavailable (agent log rows 24-25). We fixed both.

#### Findings we noted without changing

27 blank `LOCATION` values appeared. We left them, because coordinates were unaffected (row 27).

### Skill: `hallmark-streamlit`

- **What it is:** a Streamlit design-audit skill. Jiatong ported it from Hallmark (Together AI, MIT) at
  [github.com/jiatongy-svg/hallmark-streamlit](https://github.com/jiatongy-svg/hallmark-streamlit).
- **Where it lives:** `.claude/skills/hallmark-streamlit/` (with its reference files in
  `.claude/skills/hallmark/`).
- **Our PORTS instructions:** `.claude/skills/hallmark-streamlit/PORTS.md` (quoted below).
- **Its audit:** `docs/agent/hallmark-audit.md`. **Our decision on each suggestion:**
  `docs/agent/agent-log.md`.
- **Task from our action list:** feedback items 1 and 2 (density and score detail).

#### Instructions we used (PORTS)

**Purpose.** Phase 3 feedback said parts of the dashboard are too dense for a user to get the
information, and that the score detail does not show the score in a nice way. Find what makes a
first-time LA Bureau of Street Lighting planning manager slow to answer: "Which districts should get
on-site lighting assessments first, and why does this district rank where it does?"

**Outputs.**
1. An audit list, one line per finding: `gate · file:line · what a first-time user sees · proposed fix`,
   Floor findings first, each marked **fact** (observed in code or on screen) or **judgment** (design
   opinion).
2. A short list of the 3 to 6 changes with the most effect on density and score readability, each with
   before/after copy or layout.
3. Save the audit to `docs/agent/hallmark-audit.md`. The team records what it accepted, changed or
   rejected in `docs/agent/agent-log.md`.

**Rules.**
- Audit mode first: report only, change nothing until the team approves.
- Never change analysis or adapter calculations, scores, ranks, figures, widget keys, session-state
  names or tests to make something look better. Every number on screen must still come from
  `src/analysis.py` through `src/dashboard/adapters.py`.
- Keep the required warning text (BUILD_SPEC section 3), the limitations, and the streetlight caveats
  (listed assets, not condition; not part of the score).
- Keep the district label format `0182 · Central · near S Flower St`. It is tested and it is how
  managers find districts.
- No full redesign. Polish (copy, layout order, grouping, what is shown by default) and, since
  2026-12-01 by team decision, a restyle (config, stylesheet and chart theme only) are allowed; record
  the video after any restyle.
- After any approved change: `python -m pytest -q` must pass, and the app must load
  (`python -m src.dashboard.check_load`).

**Tools.**
- `python .claude/skills/hallmark-streamlit/scripts/hs_lint.py src/dashboard/style.py --app app.py
  --config .streamlit/config.toml --contrast`
- Reading `app.py`, `src/dashboard/*.py`, `.streamlit/config.toml`
- `streamlit run app.py` or Streamlit `AppTest`, and `pytest`

**Sources.**
- This repository, mainly `app.py`, `src/dashboard/settings.py`, `src/dashboard/style.py`
- Phase 3 feedback (quoted above)
- `BUILD_SPEC.md` sections 3 and 8 (user, decision, required text, views)
- Hallmark references: `gates.md`, `craft.md`, `data-viz.md`, and the skill's `streamlit-map.md`

#### How we used it

We ran `/hallmark-streamlit audit app.py` with the PORTS instructions. The audit listed what slowed a
first-time manager down (a nine-box Evidence page, an 11-column table, three long captions, a score
detail hidden in an expander showing raw percentiles to 4 decimals). We approved changes one by one,
re-ran the tests after each, and logged every decision (rows 1-23 and 29 of the agent log).

#### A suggestion we accepted

**Score detail as weighted parts (agent log row 2).** The skill proposed showing each score as its two
weighted parts. We built the "Why this score" sentence and stacked bar from it, with a test that the
parts add up to every committed score. This is the core of our answer to feedback item 2.

#### Suggestions we changed or rejected

- **Changed: the wording of that score detail (row 2).** The skill proposed "more than X% of districts".
  We changed it because the top district cannot be busier than 100% of districts, itself included. In
  the final plain-language pass we removed percentiles from the sentence altogether and show points out
  of 60 and 40 instead.
- **Rejected: replace middle-dot labels (row 1).** The skill flagged `0182 · Central · near S Flower St`
  as a design pattern to avoid. We kept it: it is how a manager finds a district in every selector, and
  two test files cover it.
- **Changed our mind: the full redesign (rows 15-23 and 29).** The team first reverted two whole-look passes
  (row 23). After the density fixes were in, the team reviewed Jiatong's Midnight redesign, built with
  the same skill, and merged it (PR #4, row 29) because it put the city map and the conclusions first. Its
  scores and ranks are unchanged, and all tests pass.

**Resulting improvement:** see feedback items 1 and 2 above; before and after are in
`docs/agent/hallmark-audit.md` and the agent log.

---

## 3. Result correctness: independent checks

- **Backend reconciliation:** `src/validate_phase2.py` re-derives counts, monthly totals, coverage,
  categories, filters, comparisons and the recent period, and checks them against the metrics
  (`reports/phase2/backend_validation.json`, status "passed": 195,294 nighttime offenses, 194,993
  mapped).
- **Individual audits:** each teammate recomputed one metric independently in `audits/<name>/`.
  Examples: Ansel rebuilt district 1494's recent count by hand (49 + 47 + 35 = 131); Caroline checked
  the persistence rate (`check_persistence.py`); Olga checked the priority score and district order.
- **Score parts:** volume plus regularity points equal the stored priority score for every district
  (`tests/test_score_display.py`).
- **Streetlight distances:** our planar distance agrees with a great-circle calculation within 1 ft
  across the city, and with a brute-force search over all lights within 0.2 ft
  (`tests/test_streetlights.py`).
- **311 outage counts:** the 150 ft radius is checked by hand at 149.9 ft and 160 ft, and district counts
  against a hand count (`tests/test_outages.py`).
- **Cross-view consistency:** we checked that the header total equals the sum of the full table
  (103,063 in the default view), and that Evidence, Compare and map figures match their table rows.

## 4. Tests and hardening: failures found and repairs

108 tests in `tests/` run automatically in two places: whenever Claude Code changes Python code (a
Stop hook in `.claude/hooks/test_on_stop.py` blocks until they pass), and in the monthly refresh
workflow before any data update goes live. Failures we found and fixed:

| Failure | Repair | Test that guards it |
| --- | --- | --- |
| Live app crashed on Streamlit Cloud: the dashboard imported `scipy`, which Cloud did not install | The scipy import moved into the offline pipeline only (commit `7dec846`) | App load tests; `check_load` |
| LAPD changed its date format in the Dec 1 file. Cleaning passed, but the app's startup check failed: dates were stored at a different time precision, so the live app would have refused to load | `parse_dates` pins the original precision; the refresh runs the app's own startup check before anything goes live | `tests/test_refresh.py::test_both_portal_date_formats_parse_to_the_same_timestamp`, `test_new_export_format_cleans_like_the_original` |
| An empty filter (untick "All", choose nothing) must mean zero records, not silently everything | Kept as a rule; the empty case shows 0 and clear messages | `test_all_and_none_stay_distinct_with_hidden_value_box` |
| A false "spot 1" near Santa Monica for Downtown district 0182 (two LAPD records geocoded ~12 miles away) | Spots skip records far outside their district (about 0.7% citywide); counts and scores keep them | `test_far_away_records_are_left_out_of_spots...` |
| Coverage of 99.97% displayed as "100.0%" | Two decimals near 0% and 100% | `test_percent_never_rounds_to_a_false_100...` |
| The Evidence map kept the previous district's zoom | The map view resets per district | `test_evidence_map_layers...` |
| LAX's "No listed light" count read as a dark area | Labelled "LAX and surroundings", with a note on airport lighting | `tests/test_district_labels.py` |
| The view ended Oct 31 while the data ran to Nov 14, with no explanation | The header now says why (the partial month is left out by default) | `test_header_says_why_the_view_ends...` |

We also ran 22 invalid and edge-case selections on the app (reversed dates, a single day, no areas or
districts selected, one district, minimum months 12, every sort, Compare with one district, Reset):
none crashed, and each shows a clear message. Streetlight and 311 data are optional: if either file is
missing, its columns show blanks, and a test confirms that scores and ranks are identical either way.

## 5. Individual contributions

| Teammate | Verifiable contribution | Where to verify |
| --- | --- | --- |
| **Zayra Martinez** | Monthly data refresh workflow, streetlight and MyLA311 outage context (columns, map layers, spots to check), and the `refresh-reviewer` agent | `.github/workflows/monthly-data-refresh.yml`, `src/refresh.py`, `src/streetlights.py`, `src/outages.py`, `.claude/agents/refresh-reviewer.md` |
| **Jiatong (Thomas) Yin** | Ported the `hallmark-streamlit` skill; built the Midnight design with the city map (2D/3D) and the table's trend column; recorded the demo video | `.claude/skills/hallmark-streamlit/`, `src/dashboard/city3d.py`, `src/dashboard/style.py`, PR #4, demo video (link at top) |
| **Olga Tovstogan** | Phase 2 backend (cleaning, metrics, priority score), the build specification, and the district selector labels | `src/analysis.py`, `BUILD_SPEC.md`, commits `9e170fc`, `2b47298` |
| **Yu (Ansel) Lin** | Streamlit Community Cloud deployment, and the independent audit of the recent-period metric | commit `2018a52`, `audits/anselyulin/` |
| **Caroline Romero** | Module 6 cleaning script and notebook, and the independent persistence-rate audit | commits `9e887e8`, `f66bb19`, `audits/caroline/check_persistence.py` |

## 6. Limits we state in the app

Reported offenses are not all actual offenses; the score separates the busiest districts mainly by
volume (scores a point or less apart are close to tied); listed streetlights say where lights are, not
whether they work; 311 outage reports cover 2026 only (late-March to December 2025 requests are
published without a location) and show where people reported a problem; and nothing here shows that
lighting causes or would prevent offenses. The app's Methods tab lists all limitations.
