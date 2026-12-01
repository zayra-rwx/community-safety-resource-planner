# hallmark-streamlit audit of app.py

- **Skill:** `hallmark-streamlit` v0.1 by Jiatong (Thomas) Yin,
  [github.com/jiatongy-svg/hallmark-streamlit](https://github.com/jiatongy-svg/hallmark-streamlit)
  (commit `a794afe`). It is a Streamlit port of [Hallmark](https://github.com/Nutlope/hallmark)
  by Together AI; both are MIT licensed. Installed in this repo at `.claude/skills/`.
- **Run:** `/hallmark-streamlit audit app.py` in Claude Code, following
  [`.claude/skills/hallmark-streamlit/PORTS.md`](../../.claude/skills/hallmark-streamlit/PORTS.md).
  Report only; nothing was changed.
- **Date / version:** 2026-12-01, app at commit `5db519e` (streetlights included), Streamlit 1.66.1.
- **Focus (from PORTS):** Phase 3 feedback items 1 (too dense) and 2 (score detail not
  shown nicely), for a first-time Bureau of Street Lighting planning manager.

Each finding is marked **fact** (observed in code or by the lint script) or
**judgment** (a design opinion from the skill's rules). Format: `gate · file:line · what the user sees · fix`.

## A. Density and score detail (the feedback items)

These come from reading the layout against the skill's app-screen rules
("density is the design", "one stat row, not a KPI wall", "lead each tab with its
question and its one figure", copy budget).

1. **Score detail · app.py:390-393 · fact.** The score detail is a collapsed expander
   holding a second table that repeats Rank and District next to two raw percentiles
   shown to 4 decimals (`'%.4f'`, app.py:132). Above it is the formula and
   `pandas rank(method='average', pct=True)` (settings.py:75). A manager can't tell
   *why* a district scored what it did without doing arithmetic.
   **Fix (judgment):** for the selected district, show the score as its two weighted
   parts, as a sentence plus a two-part bar. Real values for 0182 (rank 1), from
   `reports/phase2/district_ranking.csv`: "Score 87.7 = 60.0 from nighttime volume
   (the highest of all districts) + 27.7 from persistence (active 21 of 21 months)".
   Show percentiles as whole percentages, and move the pandas method to Methods.
   **Worth explaining on screen (fact):** 0182's persistence percentile is only 69%
   despite 21 of 21 active months, because many districts tie at 21/21 and tied
   districts share an average rank. Today's table shows `0.6920` with no explanation.
2. **Gate 3 (KPI wall) · app.py:432-439 · fact.** District Evidence opens with six
   metric boxes in two rows, then a sentence (app.py:441) and a caption (app.py:442)
   that repeat persistence and add recent offenses. The streetlight section adds
   three more boxes (app.py:472-476), so a district shows nine boxes in all.
   **Fix (judgment):** one stat row of four (Rank, Priority score, Nighttime offenses,
   Active months); fold Area into the selector label (it is already there) and Mapped
   coverage into the map caption. Keep the sentence as the lead.
3. **Ranked table width · settings.py:29-32, app.py:373 · fact.** The overview table
   shows 11 columns by default, including Eligible months (the same value on every
   row), Average monthly offenses and Valid mapped offenses.
   **Fix (judgment):** default to 6 columns (Rank, District, Score, Nighttime offenses,
   Persistence, Recent) with a "Show all columns" toggle. Export stays at all 15
   columns (BUILD_SPEC requires it).
4. **Copy budget (gate 58 adapted) · app.py:339-341, 353-357 · fact.** Before the
   table, the Overview shows three captions of 25 to 40 words (eligibility, rank
   universe, district-code help, zero districts), on top of two callouts and three
   chips. **Fix (judgment):** keep one caption line (period plus "rank compares N
   districts"); move the rest into `help=` tooltips or Methods.
5. **Tabs lead with a question · app.py:337, 418, 486, 523 · fact, passes.** Each tab
   already leads with its question as a heading (gate 9 adapted). Keep.
6. **States · app.py:362-365, 422-425, 489-496 · fact, passes.** Empty and error
   states say what is empty and the one action to take. Keep.

## B. Floor findings from the lint script (styling)

`python .claude/skills/hallmark-streamlit/scripts/hs_lint.py src/dashboard/style.py --app app.py --config .streamlit/config.toml --contrast`
→ **20 FAIL · 8 REFLEX** (fact). Grouped:

| Gate | Where | Finding |
| --- | --- | --- |
| 30a / 76 | app.py:23 | Emoji `💡` as `page_icon` |
| 48, 7a | style.py:62-99, 120 | 13 colour literals outside the `:root` token block |
| 20 | style.py:25 | No hallmark stamp at the top of the stylesheet |
| F2 | style.py:54-55 | Fade-up animation on every element container and tab panel replays on every rerun |
| 29, 2b | style.py:62-63 | Radial glow and gradient behind the header |
| 54, 67 | style.py:66 | Uppercase tracked eyebrow above the title |
| 63 (REFLEX) | app.py:307 | Middle-dot meta strings in district labels |
| 3 (REFLEX) | style.py:73 | Thick coloured side stripe on the callouts |
| 11, F24 (REFLEX) | style.py:64, 87 | Hover lift on cards; three different shadows |
| 34 (REFLEX) | style.py:25 | No `overflow-x: clip` on html and body |
| 1 (REFLEX) | style.py:26 | Inter as the face |

Contrast: no failures reported.

## C. Proposed changes, ranked by effect on the feedback

1. Score breakdown for the selected district (A1), the core of feedback item 2.
2. Evidence: nine boxes → one row of four plus the lead sentence (A2).
3. Overview table: 6 default columns with "Show all columns" (A3).
4. Overview captions: three → one, the rest as tooltips (A4).
5. Remove the replaying fade animation (F2) and the emoji icon (30a). Both are cheap,
   and the fade makes every filter change flicker.
6. Hero: drop the eyebrow and glow (54, 67, 29) so the first screen reaches the
   table sooner.

Not proposed: a full re-theme (PORTS rule: polish only), and replacing the middle
dots in district labels (see the decision log).
