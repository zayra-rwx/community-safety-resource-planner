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
