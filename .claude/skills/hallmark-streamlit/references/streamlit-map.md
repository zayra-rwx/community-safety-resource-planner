# Streamlit map

How each Hallmark mechanism becomes a Streamlit one. Checked against Streamlit 1.66.1; on another version, confirm a selector in the browser's inspector before relying on it.

## 1. config.toml `[theme]` keys

Set these from the theme's tokens (`hs_theme.py tokens <slug>` prints them). Colours as hex.

| Key | Token | Note |
| --- | --- | --- |
| `base` | `"light"` or `"dark"` by the theme's paper band | |
| `primaryColor` | `--color-accent` | buttons, selected tab, slider, focus |
| `backgroundColor` | `--color-paper` | never `#ffffff` unless the genre is modern-minimal (7b) |
| `secondaryBackgroundColor` | `--color-paper-2` | sidebar, inputs, code |
| `textColor` | `--color-ink` | |
| `linkColor` | `--color-ink` (the underline carries the accent via CSS) | |
| `borderColor` | `--color-rule` | widget borders, dividers |
| `showWidgetBorder` | `true` | inputs read as fields (39a) |
| `font` | body face, `"Face:https://fonts.googleapis.com/css2?family=Face:wght@400;500;600&display=swap, sans-serif"` | |
| `headingFont` | display face, same format | |
| `codeFont` | the theme's outlier mono, if any | also used for `st.code` |
| `baseFontSize` | `16` | never under 16 (75) |
| `headingFontSizes` | a 1.2 ratio from 16: `["2.07rem","1.73rem","1.44rem","1.2rem","1rem","0.875rem"]` | app-screen scale (`flow.md` § App screens) |
| `headingFontWeights` | the theme's display weight for h1 to h3 | one weight across heads (38iii) |
| `metricValueFontSize` / `metricValueFontWeight` | about `1.75rem` and the display weight | |
| `baseRadius` / `buttonRadius` | `--radius-card` / `--radius-pill` | square themes: `"0px"` and `"2px"` |
| `dataframeHeaderBackgroundColor` | `--color-paper-2` | |
| `dataframeHeaderTextColor` | `--color-muted` | |
| `dataframeBorderColor` | `--color-rule` | |
| `chartCategoricalColors` | accent, then a lightness ramp on the accent hue, then `--color-muted` | Plotly, Altair, Vega |
| `chartSequentialColors` | a 10-step ramp paper to accent | maps, heatmaps |
| `redColor` … `grayColor` | tinted toward the paper hue | `st.error`, `st.warning`, badges |

`[theme.sidebar]` takes the same keys; give the sidebar `backgroundColor = paper-2` there instead of a CSS gradient.

## 2. Selectors (data-testid only)

| Element | Selector |
| --- | --- |
| page container | `.block-container` or `[data-testid="stMainBlockContainer"]` |
| top header bar | `[data-testid="stHeader"]`, toolbar `[data-testid="stToolbar"]` |
| sidebar | `[data-testid="stSidebar"]`, content `[data-testid="stSidebarContent"]` |
| heading | `[data-testid="stHeading"]`, its anchor icons `[data-testid="stHeaderActionElements"]` |
| markdown | `[data-testid="stMarkdownContainer"]` |
| caption | `[data-testid="stCaptionContainer"]` |
| metric | `[data-testid="stMetric"]`, `stMetricLabel`, `stMetricValue`, `stMetricDelta` |
| tabs | `[data-testid="stTabs"]`, `[data-testid="stTab"]`, selected `[data-testid="stTab"][aria-selected="true"]`, panel `stTabPanel` |
| columns | `[data-testid="stHorizontalBlock"]`, `[data-testid="stColumn"]` |
| vertical block / bordered container | `[data-testid="stVerticalBlock"]`, wrapper `[data-testid="stLayoutWrapper"]` |
| expander | `[data-testid="stExpander"] details`, `summary` |
| dataframe | `[data-testid="stDataFrame"]` (cells are a canvas: style through config and `column_config`, never CSS) |
| static table | `[data-testid="stTable"]`, `stTableStyledTable` |
| plotly | `[data-testid="stPlotlyChart"]` |
| alert | `[data-testid="stAlert"]`, `stAlertContainer` |
| buttons | `[data-testid="stButton"] button`, `stDownloadButton`, `stLinkButton` |
| inputs | `stSelectbox`, `stMultiSelect`, `stDateInput`, `stSlider`, `stCheckbox`, `stRadio`, `stTextInput` |
| toast, spinner | `stToast`, `stSpinner` |

Never target `st-emotion-cache-*`, `css-*` or `e1xxxx` classes. When a rule needs `!important` to beat Streamlit's emotion styles, add it only on that property.

## 3. Injection

- One function in the style module, called once right after `st.set_page_config`. `st.markdown("<style>…</style>", unsafe_allow_html=True)` or `st.html("<style>…</style>")`; both re-render in place on each rerun.
- Fonts load through `config.toml` (`font`, `headingFont`), not an `@import` in the stylesheet: config fonts reach widgets and the dataframe canvas, `@import` does not.
- Custom HTML blocks (a header, a note) are allowed and are where Hallmark's HTML rules apply in full: escape every value (`html.escape`), tokens only, no inline `style="--c:#..."` colour literals.
- Python owns the tokens: one dict of hex values, rendered into the CSS `:root` and into `chart_theme`. `config.toml` repeats the same values (copy them from `hs_theme.py tokens`); `hs_lint.py --config --contrast` checks the config's contrast, not that the two agree.

## 4. Recipes

```css
/* stamp and critique lines first (SKILL.md § The stamp) */
:root { --color-paper: …; --color-paper-2: …; --color-ink: …; --color-ink-2: …; --color-muted: …;
        --color-rule: …; --color-accent: …; --color-accent-ink: …; --color-focus: …;
        --space-xs: 8px; --space-sm: 12px; --space-md: 16px; --space-lg: 24px; --space-xl: 40px;
        --dur-micro: 120ms; --dur-short: 220ms; --ease-out: cubic-bezier(.16,1,.3,1); }

html, body { overflow-x: clip; }
.block-container { max-width: 1440px; margin-inline: auto; padding-top: var(--space-xl); }

/* heads: one weight, one colour, tracked tight, measured */
[data-testid="stHeading"] h1, [data-testid="stHeading"] h2, [data-testid="stHeading"] h3 {
  letter-spacing: -0.02em; text-wrap: balance; max-width: 40ch; }
[data-testid="stHeaderActionElements"] { display: none; }   /* anchor-link icons read as chrome */

/* captions and labels: body face a step smaller, sentence case, muted, untracked (67) */
[data-testid="stCaptionContainer"] { color: var(--color-muted); max-width: 75ch; }

/* stat row: hairlines between siblings, no card, no shadow, no hover lift (3, 11) */
[data-testid="stMetric"] { border-top: 1px solid var(--color-rule); padding-top: var(--space-sm); }
[data-testid="stMetricValue"] { font-variant-numeric: tabular-nums; }
[data-testid="stMetricLabel"] p { color: var(--color-muted); text-transform: none; letter-spacing: 0; }

/* tabs: state by colour and a 2px rule, not a pill fill */
[data-testid="stTab"] p { color: var(--color-muted); }
[data-testid="stTab"][aria-selected="true"] p { color: var(--color-ink); }

/* surfaces: one rung each; a chart is not a card */
[data-testid="stPlotlyChart"] { border-top: 1px solid var(--color-rule); padding-top: var(--space-xs); }
[data-testid="stExpander"] details { border: 1px solid var(--color-rule); box-shadow: none; }

/* focus: instant, on the accent hue */
:is(button, [role="tab"], input, summary, a):focus-visible {
  outline: 2px solid var(--color-focus); outline-offset: 2px; }

/* state motion only */
.stButton button { transition: background-color var(--dur-micro) var(--ease-out),
                                border-color var(--dur-micro) var(--ease-out); }
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { animation: none !important; transition: none !important; } }
```

**Layout patterns, in Python:**

- *Stat row*: `cols = st.columns(n)` and one `st.metric` each, label in sentence case, `help=` for the definition instead of a second line. Three to five figures; a sixth is a table.
- *A note the page must carry* (a required warning): `st.info`/`st.warning` with a Material icon (`icon=":material/info:"`), or one custom block with a 1px rule; never a thick coloured side stripe (3) or a circle with "!" drawn in CSS.
- *Facts under the title*: a sentence, or a `st.caption`; never pills joined by dots (63).
- *Lead each tab*: the question as `st.subheader`, one caption sentence, the figure or table. Nothing above the question.
- *Bordered container*: `st.container(border=True)` once per region that acts on its own (a filter group, a selected-district panel); never inside another bordered container or an expander (4).

## 5. Gate map

**Kept as written** (enforce with CSS, config or copy): 2a, 2b, 7a, 7b, 10a, 10b, 11, 12, 15, 16, 17, 19, 22, 23, 25 (captions and markdown), 26a, 27, 29, 30a, 30b, 33 (custom HTML), 37, 38i to iii, 40, 41, 46a, 47a, 47c, 48, 49a, 54, 55a, 62, 63, 64, 65, 67, 69, 70, 73, 74, 75.

**Adapted:**

| Gate | Streamlit form |
| --- | --- |
| 1 | the display face comes from the theme; a system or Inter display is allowed on app screens only when the theme itself names it |
| 3 | no KPI cards with icon tiles, no coloured side stripes on callouts; a stat row with hairlines |
| 4 | no `st.container(border=True)` inside another, inside an expander, or around a chart that already has a rule |
| 9 | tabs differ by what leads them, not only by heading text |
| 20 | the stamp is the first line inside the injected `<style>` |
| 24a | spacing in injected CSS uses `--space-*`; `st.columns(gap=…)` uses `"small"`/`"medium"`/`"large"` consistently |
| 26b, 39a, 39b | Streamlit draws widget states; check them in the browser, theme them through `primaryColor`, `borderColor`, `showWidgetBorder`; app control height 32 to 40px |
| 34, 44d | `overflow-x: clip` on html and body; `.block-container` capped and centred |
| 50 | column ratios in `st.columns` are positive and add to the layout; no fixed pixel widths on markdown blocks |
| 56 | one sticky element at most; Streamlit's header is it |
| 71, 72 | heading spacing via `[data-testid="stHeading"]` margin; boxes keep at least 8px inner padding |
| 76 | `page_icon` is a Material icon or an image file that exists, never an emoji |
| F-checks | `hallmark/references/gates.md` § 5, tables and controls rows; the dataframe's head and number formats come from `column_config` |

**Dropped** (no landing page in a Streamlit app): 1 (as a display rule), 6a, 6b, 8, 18, 28a, 28b, 32, 42, 44a to 44c, 46b, 47b, 53, 58, 59, 66, 68, 77 to 85.
