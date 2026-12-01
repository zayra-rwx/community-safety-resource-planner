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
