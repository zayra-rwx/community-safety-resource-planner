---
name: hallmark-streamlit
description: "Hallmark's anti-AI-slop design discipline ported to Streamlit apps and dashboards. Use when the user names Hallmark (or hallmark-streamlit) for a Streamlit app: `/hallmark-streamlit redesign <app.py>`, `/hallmark-streamlit audit <app.py>`, or a new Streamlit screen. Never use it on an existing design unless the user names it."
argument-hint: "redesign <app.py> | audit <app.py> | <prompt>"
version: 0.1.0
---

# Hallmark for Streamlit

A port of [Hallmark](https://github.com/Nutlope/hallmark) (MIT) to Streamlit. Hallmark's own rules target hand-written HTML and CSS; a Streamlit app owns neither its DOM nor its widgets, so this file keeps the rules that still bind, rewrites the ones that need a Streamlit mechanism, and drops the landing-page ones.

**Depends on the sibling `hallmark` skill** (installed at `../hallmark`). Its themes, `craft.md`, `data-viz.md` and `gates.md` are read from there; this skill never copies them. Paths below starting `hallmark/` mean `<skills-dir>/hallmark/`.

**Needs only Python.** The three scripts here are standard-library Python and replace Hallmark's Node scripts (`theme.mjs deal`, `scaffold`, `sloplint`). Run them with the project's interpreter.

## Scope: every Streamlit app is an app screen

Hallmark already has an **app screen** mode (`hallmark/references/flow.md` § App screens). Read that section first: it is the base contract. A Streamlit app is always in that scope, so:

- **Dropped (landing-page only):** hero and fold rules, the 80-word screen budget, section rhythm and gaps, macrostructure shapes, nav and footer templates, photographs and photo walls, email sign-up close, video, scroll choreography, the reveal. Gates 1, 6, 8, 9, 28, 32, 42, 44, 46b, 58, 59, 66, 68, 77 to 79, 81 to 83, 85.
- **Kept as written:** everything in the Floor below, colour discipline, type discipline, copy rules, honesty about figures, chart rules, the four data states.
- **Rewritten for Streamlit:** how a rule is enforced. See [`references/streamlit-map.md`](references/streamlit-map.md).

## The three levers (in this order)

1. **`.streamlit/config.toml` `[theme]`**: paper, ink, accent, fonts, radius, borders, dataframe colours, chart colours. Prefer it to CSS for everything it covers: it reaches widgets, the dataframe canvas and Plotly where CSS cannot.
2. **One injected stylesheet** in one presentation module (in this repo `src/dashboard/style.py`), tokens on `:root`, selectors on `data-testid` only. Never on `st-emotion-cache-*` or `css-*` classes: they change every release.
3. **The Python layout**: what leads each tab, `st.columns`, `st.container(border=True)`, `st.metric`, `st.tabs`, `st.expander`, captions and copy. This is where most of the composition lives, and it is plain Streamlit, no HTML.

Plus the chart layer: one shared Plotly theme function (`references/plotly.md`).

## The Floor (Streamlit edition)

None waivable. Numbers are the original Hallmark gates.

1. Every colour and font in injected CSS is a token on `:root`; the same values feed `config.toml` and the Plotly theme from one Python source. No literal colour past the token block (48, 7a).
2. Never `transition: all`; animate only `transform` and `opacity` (10a). No entrance animation on `stElementContainer` or tab panels: Streamlit reruns on every input and a fade on every rerun is noise.
3. A `prefers-reduced-motion: reduce` block that stops every animation and transition (27).
4. Never one italic or one coloured word inside a heading (38i, 38iii).
5. Never an eyebrow above a heading, and never a label, caption, tab, table head, chip or metric label in tracked capitals or small caps (54, 67).
6. Never middle-dot meta strings, arrows glued to link or button text, or decorative status dots (63).
7. Never a purple-to-blue gradient, a radial glow or halo behind text, a card inside a card, an emoji as an icon (including `page_icon` and `icon=` on widgets: use a Material icon `:material/...:` or nothing) (2a, 29, 4, 30a).
8. Never an invented number. Every figure on screen comes from the analysis layer; a redesign keeps every figure, warning and caption it found (46a).
9. Contrast: body text 4.5:1, large text, focus rings and field edges 3:1, checked with `scripts/hs_lint.py --contrast` (40, 41).
10. Focus stays visible: never `outline: none` without a replacement; a custom ring is an instant `outline` on `:focus-visible` (26a, 15).
11. No horizontal page scroll at 320 to 1920 wide; `.block-container` gets a `max-width` and the page is centred (34, 44d).
12. Every chart follows `references/plotly.md`: one y-axis, bars from zero, one accent series, text never in data colour.
13. The first line of the stylesheet is the stamp (below).
14. Before handing back, run `python .claude/skills/hallmark-streamlit/scripts/hs_lint.py <style module> --config .streamlit/config.toml --contrast` and fix every `FAIL`; fix or waive every `REFLEX`.

## The stamp

The first lines inside the injected `<style>`:

```css
/* hallmark-streamlit v0.1 · theme: <slug> (<how chosen>) · shape: app screen · posture: restrained · genre: <genre> */
/* critique: <one sentence: what would still read as generated, and why it stays or goes> */
/* waive <gate>: <real reason> */
```

## Flow

### 0. Pre-flight (read before asking anything)

Read, and output one block with file:line citations of what is kept and what changes:

- `.streamlit/config.toml`, the style module, `st.set_page_config`, every `st.markdown(..., unsafe_allow_html=True)` and `st.html` call.
- The chart module (Plotly `update_layout`, colour constants).
- The app's structure: sidebar, tabs, the figures each tab leads with, required warning text, tests that assert on copy or keys (`tests/`).
- The installed Streamlit version (`pip show streamlit`): selectors and config keys in `streamlit-map.md` are checked against 1.66.

### 1. Ask once

One message: **audience** (who uses the screen and what they decide with it), **the one object** the tool is known by (the ranked table, the map, the timeline), **tone** (an extreme: editorial, utilitarian, austere, technical, civic, warm), an anchor colour if any. Or *go ahead*: infer, say what you picked in one line, never ask again.

### 2. Deal a theme

```
python .claude/skills/hallmark-streamlit/scripts/hs_theme.py deal --prompt "<what the app is, audience, tone>"
```

It scores Hallmark's 50 themes for a data tool and prints three with their material and picture path. Look at the three pictures (`hallmark/references/themes/<slug>.jpg`), pick the one whose material carries a dashboard (rules, tables, one chart colour), say why, and read only that theme's `.md`. From the theme take its **palette, faces, radius, surfaces, controls, voice and do-nots**, never its layout, hero or photographs. A user-named theme wins; *custom* means design the tokens yourself under the same Floor.

### 3. The Picks block (once, the user's redirect window)

```markdown
**Hallmark for Streamlit · v0.1**

- **Theme** · Almanac, dealt 1/3 (slate stock, blue-black ink, one chart magenta, square corners)
- **Screen** · sidebar filters → tabs; each tab leads with its one question as h2, then its figure
- **Signature** · the ranked district table, set as a printed register on the sheet colour
- **Figures** · 4 metrics on Priority Overview kept as found, regrouped as one stat row with hairline dividers
- **Charts** · one accent series, neutrals for context, Plotly theme from tokens
- **States** · loading (spinner text), empty (filters cleared), error (DataError recovery): all kept
- **Depth** · full | restyle | polish
- **Sweep** · run after build
```

### 4. Build

1. **Tokens.** `python .../hs_theme.py tokens <slug>` prints the theme's tokens converted to hex, a `config.toml` `[theme]` block and a CSS `:root` block. Put the tokens in the style module as Python constants (one source), write `config.toml` from them, generate the CSS `:root` from them.
2. **config.toml first**: `primaryColor` (accent), `backgroundColor` (paper), `secondaryBackgroundColor` (paper-2), `textColor` (ink), `borderColor` (rule), `font` and `headingFont` (theme faces as `"Face:https://fonts.googleapis.com/css2?..."`), `codeFont` (outlier mono, if the theme has one), `baseRadius` and `buttonRadius` (theme radius), `dataframeHeaderBackgroundColor`, `dataframeBorderColor`, `chartCategoricalColors` (accent ramp then muted), `showWidgetBorder = true`. Full key list in `streamlit-map.md`.
3. **Stylesheet second**, only for what config cannot do: the stamp, tokens, heading tracking and measure, metric row, tabs, expanders, sidebar surface, captions, focus, the reduced-motion block. Recipes in `streamlit-map.md` § Recipes.
4. **Layout third**: lead every tab with its question as a heading and its one figure; one stat row, not a KPI wall; tables before cards; `st.container(border=True)` only where content is independently interactive, never nested.
5. **Charts**: one `chart_theme(fig)` built from the same tokens (`references/plotly.md`).
6. **Copy**: `hallmark/references/craft.md` § 6. Headings say what the reader will see or decide; buttons name their action; errors say what happened and what to do; empty states say what is empty and the one action that fills it. Every changed line goes in the handoff, before and after.

**What a redesign never touches** (`hallmark/references/redesign.md` § What a redesign keeps): analysis and adapter code, widget `key=`s, session-state names, figures, the required warning and limitation text, test hooks. No test is edited to make a redesign pass; run the test suite after the build.

### 5. Sweep

1. `hs_lint.py` (Floor 14). Fix every FAIL.
2. Run the app (`streamlit run app.py`) and look at each tab at 1440 and 390 wide (the `run` skill or a browser). Check: nothing scrolls sideways, every heading and metric label fits, focus ring visible on a tab and a select, the empty and error states render.
3. Walk the judged gates in `hallmark/references/gates.md` § 4 that `references/streamlit-map.md` § Gate map marks **kept** or **adapted**, and § 5 Finish checks for tables, controls and stats.
4. A fresh-context review: spawn one subagent with only the screenshots and `hallmark/references/gates.md`; act on what it finds.
5. Close: update the Picks block's last row with the result (`Floor 0 FAIL · Reflex 1 waived (11) · tests pass`). A fabricated pass is itself slop.

## Verbs

- **`redesign <app.py>`**: full depth unless the request says *restyle* (config + CSS only, layout stays) or *polish* (only what a gate names). Read `hallmark/references/redesign.md` first.
- **`audit <app.py>`**: report only. Run `hs_lint.py`, read the style module and layout against the gate map, and list findings as `gate · file:line · the tell · the fix`, Floor first. Change nothing.
