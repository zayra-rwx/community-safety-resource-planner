# Agent decision log (Phase 5, Step 2)

- **Agent / skill:** `hallmark-streamlit` by Jiatong (Thomas) Yin:
  [github.com/jiatongy-svg/hallmark-streamlit](https://github.com/jiatongy-svg/hallmark-streamlit),
  a Streamlit port of [Hallmark](https://github.com/Nutlope/hallmark) (Together AI, MIT).
- **Location in this repo:** `.claude/skills/hallmark-streamlit/` (with its dependency
  `.claude/skills/hallmark/`).
- **Instructions used:** [`PORTS.md`](../../.claude/skills/hallmark-streamlit/PORTS.md)
- **Audit output:** [`hallmark-audit.md`](hallmark-audit.md)

Each row records what the team did with one of the skill's suggestions.

| # | Suggestion | Decision | Why | Evidence |
| --- | --- | --- | --- | --- |
| 1 | Replace middle-dot meta strings (gate 63), e.g. district labels `0182 · Central · near S Flower St` | **Rejected** | The label format is how a manager finds a district in every selector. It is covered by `tests/test_district_labels.py` and `tests/test_app_labels.py`, and the middle dot is what separates code, area and street. Our PORTS rules keep it. | Unchanged in app.py |
| 2 | Score detail as weighted parts (A1) | **Accepted, changed** | Directly answers feedback item 2. We changed the skill's proposed wording "more than X% of districts" to "percentile X%; 100% is the busiest", because the top district cannot be busier than 100% of districts, itself included. We added a sentence explaining shared top persistence ranks (0182: 21 of 21 months but percentile 69%). | `adapters.score_parts`, `score_sentence`, `charts.score_bar`; Evidence "Why this score"; Overview "How the priority score works"; `tests/test_score_display.py` (parts add up to every committed score) |
| 3 | Evidence stat row of four (A2) | **Accepted** | Nine boxes became four (rank, score, offenses, active months) plus two streetlight boxes. Area, recent offenses and persistence rate moved into hover help, and mapped coverage moved into the map caption, so no figure was removed. | app.py District Evidence; test asserts the four labels |
| 4 | Overview table default columns (A3) | **Accepted** | 11 → 6 default columns with a "Show all columns" toggle (reset by "Reset all"). The CSV export keeps all 15 columns as BUILD_SPEC requires. | `settings.COMPACT_COLUMNS`; test toggles between both sets |
| 5 | Fewer Overview captions (A4) | **Accepted** | Three long captions became two one-line captions; eligibility, recent period, district-code and zero-district notes moved into `help=` tooltips. | app.py Priority Overview |
| 6 | Remove replaying fade and emoji icon (F2, 30a) | **Accepted** | The fade replayed on every filter change. The page icon is now a Material icon. Lint: 20 FAIL → 17 FAIL. | `style.py`, `app.py:23` |
| 7 | Hero eyebrow and glow, colour tokens, stamp (54, 67, 29, 48, 20) | **Deferred** | Styling only, not density. PORTS rules say polish only before the deadline, and changing the look would mean re-recording against a new design. | Remaining 17 FAIL in `hallmark-audit.md` |

**Result:** after applying 2 to 6, all 82 tests pass (77 before plus 5 new), and the app loads with no errors.

## Restyle run (2026-12-01)

Run: `/hallmark-streamlit restyle app.py`, tone "clean and official, like a city tool". The team changed its
PORTS rule "no full re-theme" to allow a restyle: config, stylesheet and chart theme only; layout, figures,
widget keys and tests unchanged.

| # | Suggestion | Decision | Why | Evidence |
| --- | --- | --- | --- | --- |
| 8 | Theme dealt: Almanac (1 of 3; Coral, Cobalt) | **Accepted, changed** | Almanac's printed-register look (ruled tables, square corners, mono figures) fits a city tool. We swapped its magenta accent for a civic navy, since magenta reads oddly for a city agency. | `src/dashboard/style.py` tokens `T`, `.streamlit/config.toml` |
| 9 | Remove the eyebrow, glow and gradient header; no card shadows or hover lifts | **Accepted** | Floor gates 54, 29, 2b, 11. The program name now follows the purpose as a plain line. | Lint: 17 FAIL → **0 FAIL**, 1 REFLEX (gate 63, waived per row 1) |
| 10 | Fresh-eyes review: cap prose line length, align stat tiles, buttons distinct from fields, spacing under heads, mono date inputs | **Accepted** | Visible in screenshots; all styling-only. | screenshots before/after in the PR |
| 11 | Review: mono set on words ("midnight included") | **Changed** | Kept mono on the fact line but sized it to match the body; splitting words from figures would change app copy, which is outside a restyle. | `.chip b` |
| 12 | Review: amber rule on "Not a causal finding" is a stray hue | **Rejected** | It is a deliberate `--caution` token marking the one required warning, not decoration. | `T['caution']` |
| 13 | Review: navy border on the district selectbox differs from other selects | **Rejected** | It was the focus state from the screenshot click, not a style difference. | n/a |
| 14 | Review: "1,164 eligible" vs "1,172 districts" counts disagree | **Rejected (not a bug)** | 1,172 is the ranking universe; 1,164 are eligible (active in at least one month). The caption tooltip explains it. | Overview caption help |

**Result:** all 90 tests pass, no horizontal scroll at 390 or 1440 wide, and the app loads without errors.

## Product redesign run (2026-12-01)

Run: `/hallmark-streamlit` with the team's full redesign brief (bright municipal analytics product,
team-specified tokens: #F8FAFC canvas, white surfaces, slate text, #2563EB accent, amber for streetlights,
Inter, 6-8px radius; no sidebar; top navigation; horizontal filter toolbar). Replaces the Almanac restyle.

| # | Suggestion | Decision | Why | Evidence |
| --- | --- | --- | --- | --- |
| 15 | Remove the sidebar; top navigation; filter toolbar; table and map side by side | **Accepted** | The team's brief. Tabs could not sit above a shared filter bar, so a segmented control now selects one section at a time; selections are kept across sections. | `app.py`; `tests/test_layout.py` (no sidebar, state kept across sections) |
| 16 | Advanced filters in a pop-over panel | **Changed** | The pop-over drew its "All ..." checkboxes unticked after reruns while they were ticked, which contradicted the "No filters applied" line. Moved to a collapsed expander under the toolbar, which draws correctly and keeps its values. | screenshots r3 vs r4; `test_advanced_filters_keep_their_values...` |
| 17 | Review: "Not a causal finding" in a bordered amber panel, capped width | **Changed** | Streamlit fixed the panel height before the text wrapped, so the second line spilled outside the border. Kept the required sentence verbatim as plain text with a darker amber label. | screenshots r4 vs r6 |
| 18 | Review: persistence segment was amber (reserved for streetlights); odd axis ticks | **Accepted** | Light blue segment, ticks 0 / 60 / 100. | `charts.score_bar` |
| 19 | Review: low-contrast captions, ~20 help icons, empty Compare screen, cut-off map switch labels, empty extra table row | **Accepted** | Caption colour forced to #64748B; help icons removed from date inputs and map switches (legend explains layers); "Compare top 3" button; shorter switch labels; table height fits its rows. | screenshots r6 |
| 20 | Review: internal audit IDs (with a teammate's name) shown in Limitations | **Accepted** | Now "known issue, documented in the team audit". | `settings.LIMITATIONS` |
| 21 | Review: rename "NIBR" to "NIBRS" | **Rejected** | "NIBR Code" is the actual field name in LAPD's dataset. | n/a |
| 22 | Lint REFLEX 1: Inter is the stock face | **Waived** | The team's brief names Inter; one family across UI, tables and charts. | stylesheet stamp |

**Bug the tests caught during the build:** the score explainer crashed when a filter left no districts
(it had moved outside the empty-selection guard). Fixed; `test_all_and_none_stay_distinct...` covers it.

**Result:** 95 tests pass (90 earlier plus 5 layout tests). Lint 0 FAIL. No sidebar, no horizontal scroll
and no exceptions at 1440x900 and 1920x1080 in all four sections. Data load check passes.

## Original layout restored (2026-12-01, later changed: see row 29)

| # | Suggestion | Decision | Why | Evidence |
| --- | --- | --- | --- | --- |
| 23 | Keep the Almanac restyle (rows 8-14) or the product redesign (rows 15-22) | **Rejected (reverted)** | After seeing both live, the team preferred the original sidebar-and-tabs layout and look. Both were reverted with `git revert` (history kept). Everything that was not about the look stays: streetlight data, spots to check, map layer switches, powered/unknown labels, the score breakdown, the density fixes (rows 2-6), the monthly refresh, and the "known issue" wording that replaced internal audit IDs in Limitations. | commits `e3c3b3e`, `83afc71`; app code identical to `d6848f2` apart from that wording |

The skill's useful output kept in the app is the audit-driven density and score work (rows 2-6). The two
whole-look passes are documented here as tried and declined.

## Refresh-reviewer agent, first run (2026-12-01)

Agent: [`.claude/agents/refresh-reviewer.md`](../../.claude/agents/refresh-reviewer.md) (a subagent, not a
skill), run on a local trial refresh of the December 1 LAPD file in a separate git worktree. Its review:
[`docs/refresh-reviews/2026-12-01-trial.md`](../refresh-reviews/2026-12-01-trial.md). We verified that it
wrote only its review file and re-ran the facts script: its numbers match.

| # | Agent finding | Decision | Why | Evidence |
| --- | --- | --- | --- | --- |
| 24 | `reports/refresh/latest.md` says the refresh "was merged" even on a local run | **Accepted** | The summary runs before the merge, so the claim could be false. It now says the workflow merges only if the tests also pass. | `src/refresh.py` summary text |
| 25 | `backend_validation.json` still says streetlight input is "Unavailable" | **Accepted** | Stale since streetlights were added. Wording updated in the generator and the committed report. | `src/validate_phase2.py`, `reports/phase2/backend_validation.json` |
| 26 | Source file 10.5% smaller with 7.2% more rows | **Accepted as explained, no change** | The new portal date format is shorter; dates parse 100% and columns match. | technical notes, refresh step 3 |
| 27 | 27 blank `LOCATION` values appeared | **Noted, no change** | Coordinates unaffected; worth watching next month. Spots and district labels already skip blank locations. | `data_quality.json` |
| 28 | Verdict "Trustworthy with notes"; top 10 unchanged | **Accepted** | Matches our independent rerun of `src.review_refresh`. | review file |

## Final decision: Midnight redesign merged (2026-12-04)

| # | Suggestion | Decision | Why | Evidence |
| --- | --- | --- | --- | --- |
| 29 | Adopt Jiatong's Midnight redesign, built with the same skill | **Accepted (changed our mind on row 23)** | After the density fixes were in, the team reviewed the Midnight redesign and merged it because it puts the city map and the conclusions first. Scores and ranks are unchanged, and all tests pass. This is the layout the live app shows. | PR #4, merged 2026-12-04 (merge commit `b6635f1`; UI commit `9879209`) |
