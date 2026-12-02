# PORTS instructions for hallmark-streamlit (Phase 5, Step 2)

The team's instructions for running this skill on our dashboard. The skill itself
(`SKILL.md`) was ported to Streamlit by Jiatong (Thomas) Yin from Hallmark
(Together AI, MIT); these instructions narrow it to our feedback items.

Invoke with: `/hallmark-streamlit audit app.py`, then "follow .claude/skills/hallmark-streamlit/PORTS.md".

## Purpose

Phase 3 feedback said parts of the dashboard are too dense for a user to get the
information, and that the score detail does not show the score in a nice way.
Find what makes a first-time LA Bureau of Street Lighting planning manager slow to
answer: "Which districts should get on-site lighting assessments first, and why
does this district rank where it does?"

## Outputs

1. An audit list, one line per finding: `gate · file:line · what a first-time user
   sees · proposed fix`, Floor findings first, each marked **fact** (observed in
   code or on screen) or **judgment** (design opinion).
2. A short list of the 3 to 6 changes with the most effect on density and score
   readability, each with before/after copy or layout.
3. Save the audit to `docs/agent/hallmark-audit.md`. The team records what it
   accepted, changed or rejected in `docs/agent/agent-log.md`.

## Rules

- Audit mode first: report only, change nothing until the team approves.
- Never change analysis or adapter calculations, scores, ranks, figures, widget
  keys, session-state names or tests to make something look better. Every number
  on screen must still come from `src/analysis.py` through `src/dashboard/adapters.py`.
- Keep the required warning text (BUILD_SPEC section 3), the limitations, and the
  streetlight caveats (listed assets, not condition; not part of the score).
- Keep the district label format `0182 · Central · near S Flower St`. It is tested
  and it is how managers find districts.
- No full redesign. Polish (copy, layout order, grouping, what is shown by
  default) and, since 2026-12-01 by team decision, a **restyle** (config,
  stylesheet and chart theme only) are allowed; record the video after any restyle.
- After any approved change: `python -m pytest -q` must pass, and the app must load
  (`python -m src.dashboard.check_load`).

## Tools

- `python .claude/skills/hallmark-streamlit/scripts/hs_lint.py src/dashboard/style.py --app app.py --config .streamlit/config.toml --contrast`
- Reading `app.py`, `src/dashboard/*.py`, `.streamlit/config.toml`
- `streamlit run app.py` or Streamlit `AppTest`, and `pytest`

## Sources

- This repository, mainly `app.py`, `src/dashboard/settings.py`, `src/dashboard/style.py`
- Phase 3 feedback: "parts of your dashboard are too dense for a user to get the
  info. For example the score detail is not showing score in a nice way."
- `BUILD_SPEC.md` sections 3 and 8 (user, decision, required text, views)
- Hallmark references: `../hallmark/references/gates.md`, `craft.md`, `data-viz.md`,
  and this skill's `references/streamlit-map.md`
