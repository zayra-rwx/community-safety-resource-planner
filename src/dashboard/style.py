"""Visual layer: tokens, the injected stylesheet, the page header and the chart theme.

Presentation only. Nothing here reads data or calculates metrics, so styling
changes never require touching analysis or adapters. The theme is Hallmark's
Midnight: midnight blue to every edge, cool white ink, Mona Sans expanded for
heads and figures, one azure signal. ``.streamlit/config.toml`` repeats the same
colours and face; keep them in step.
"""
from html import escape

import streamlit as st

# One source for colours: the stylesheet, the Plotly theme and the maps read these.
T = {
    'paper': '#02071d',      # the ground, to every edge
    'paper-2': '#071129',    # one step up: the city band, inputs
    'paper-3': '#0f1c37',    # two steps up: the register, the notes band
    'ink': '#e7f0f9',
    'ink-2': '#bddcf7',
    'muted': '#98a9c1',      # labels, captions, input edges
    'rule': '#1c2a48',       # hairlines between rows
    'rule-2': '#364868',     # a firmer rule, tracks
    'accent': '#6bcbf7',     # azure: the one signal
    'accent-2': '#3483ad',
    'accent-ink': '#040c22',
    'focus': '#6bdaff',
    'accent-wash': '#002a44',  # the selected row in the register
}

FONT = '"Mona Sans", ui-sans-serif, system-ui, sans-serif'   # one family at two widths
FONT_DISPLAY = FONT
FONT_BODY = FONT

# Chart colours: the argued series in azure, the rest cool steps; dashes carry identity too.
SERIES = [T['accent'], T['ink'], T['accent-2'], T['muted'], '#a1cae8']
SINGLE = T['accent']
SECONDARY = T['muted']                                # the bars a chart does not argue from
CONTEXT = T['rule-2']                                 # remainder and reference marks
SEQUENTIAL = ['#225984', '#2c83b3', '#3fabdc', '#6fd2fc', '#c4f0ff']   # map ramp: dim blue to cold white

_TOKENS = '\n'.join(f'  --color-{k}: {v};' for k, v in T.items())

_CSS = f"""
<style>
/* hallmark-streamlit v0.1 · theme: midnight (by request) · shape: app screen · posture: committed · genre: atmospheric */
/* critique: the dataframe grid and widget chrome are Streamlit's and only take colours and the face; the city map is the page's picture, so it leads instead of a photograph. */
/* waive 63: "0182 · Central · near S Flower St" is the district's data label, shared with exports and locked by tests, not template meta. */
/* waive F24: the box-shadows paint the city and notes bands full-bleed; neither is an elevation shadow. */
:root {{
{_TOKENS}
  --font: {FONT};
  --space-2xs: 4px; --space-xs: 8px; --space-sm: 12px; --space-md: 16px; --space-lg: 24px; --space-xl: 40px;
  --space-2xl: 64px;
  --rule-hair: 1px; --rule-bar: 2px;
  --dur-micro: 120ms; --ease-out: cubic-bezier(.16, 1, .3, 1);
}}

html, body {{ overflow-x: clip; }}
.block-container {{ max-width: 1440px; margin-inline: auto; padding-top: var(--space-lg); }}

/* Type: one family; heads and the figures that are the point in the expanded light cut */
[data-testid="stHeading"] h1, [data-testid="stHeading"] h2 {{
  font-family: var(--font); font-weight: 300; font-stretch: 125%; color: var(--color-ink);
  letter-spacing: -0.015em; line-height: 1.04; text-wrap: balance; }}
[data-testid="stHeading"] h3, [data-testid="stMarkdownContainer"] h4 {{
  font-family: var(--font); font-weight: 500; color: var(--color-ink); letter-spacing: -0.01em;
  line-height: 1.15; text-wrap: balance; }}
[data-testid="stHeaderActionElements"] {{ display: none; }}
[data-testid="stMarkdownContainer"] p, [data-testid="stMarkdownContainer"] li {{
  color: var(--color-ink-2); line-height: 1.6; text-wrap: pretty; }}
[data-testid="stMain"] [data-testid="stMarkdownContainer"] :is(p, ul, ol) {{ max-width: 75ch; }}
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {{
  color: var(--color-muted); opacity: 1 !important; max-width: 75ch; }}
[data-testid="stMarkdownContainer"] strong {{ color: var(--color-ink); font-weight: 600; }}

/* Labels and controls: 500, a step smaller, sentence case, untracked */
[data-testid="stWidgetLabel"] p, [data-testid="stTab"] p, .stButton button p, .stDownloadButton button p,
[data-testid="stExpander"] summary p, [data-testid="stMetricLabel"] p {{
  font-family: var(--font); font-weight: 500; letter-spacing: 0; text-transform: none; }}

/* Bands: full-bleed surfaces behind a centred container, painted outward and clipped to their own height */
[data-testid="stHeader"] {{ background: var(--color-paper); }}
.st-key-city, .st-key-notes {{ clip-path: inset(0 -100vmax); }}
.st-key-hero {{ padding-block: var(--space-xl) var(--space-2xl); }}
.st-key-city {{ background: var(--color-paper-2); box-shadow: 0 0 0 100vmax var(--color-paper-2);
  padding-block: var(--space-xl); }}
.st-key-notes {{ background: var(--color-paper-3); box-shadow: 0 0 0 100vmax var(--color-paper-3);
  padding-block: var(--space-lg); margin-top: calc(-1 * var(--space-md)); margin-bottom: var(--space-lg); }}

/* Hero: the question as a title card, its four figures beneath at display size */
.st-key-hero [data-testid="stHeading"] h1 {{ font-size: clamp(2.75rem, 5.2vw, 5.25rem); max-width: 17ch;
  padding-bottom: var(--space-md); }}
.lede {{ font-family: var(--font); font-size: 1.2rem; line-height: 1.55; color: var(--color-ink-2);
  max-width: 52ch; margin: 0 0 var(--space-xl); }}
.st-key-hero [data-testid="stMetric"] {{ padding-top: var(--space-md); }}
.st-key-hero [data-testid="stMetricValue"] {{ font-size: clamp(2rem, 3.2vw, 3.25rem); letter-spacing: -0.03em;
  line-height: 0.95; white-space: nowrap; }}
.st-key-hero [data-testid="stMetricLabel"] {{ min-height: 2.8em; align-items: flex-start; }}

/* The city band: every eligible district's nighttime offenses as light, the worklist beside it */
.city-head {{ display: flex; justify-content: space-between; align-items: baseline; gap: var(--space-lg);
  margin: 0 0 var(--space-sm); }}
.city-head b {{ font-weight: 300; font-stretch: 125%; font-size: 1.9rem; letter-spacing: -0.015em;
  color: var(--color-ink); line-height: 1.1; }}
.city-head span {{ color: var(--color-muted); font-size: 0.95rem; max-width: 46ch; text-align: right; }}
.st-key-city [data-testid="stIFrame"], .st-key-city iframe {{ display: block; border: 0; }}

/* The register: the top of the worklist, figures tabular, the selected row in azure */
.register {{ background: var(--color-paper-3); padding: var(--space-md) var(--space-lg); margin-top: var(--space-md); }}
.register .spark {{ display: block; overflow: visible; }}
.register .spark polyline {{ fill: none; stroke: var(--color-ink-2); stroke-width: 1.5; stroke-linejoin: round; }}
.register tr.is-active .spark polyline {{ stroke: var(--color-accent); }}
.register .bar {{ display: inline-block; vertical-align: middle; width: 72px; height: 4px; margin-right: var(--space-xs);
  background: var(--color-rule-2); }}
.register .bar::before {{ content: ""; display: block; height: 100%; width: calc(var(--share) * 100%);
  background: var(--color-ink-2); }}
.register .bar-num {{ font-size: 0.85rem; color: var(--color-muted); }}
.register-head {{ display: flex; justify-content: space-between; align-items: baseline; gap: var(--space-md);
  margin-bottom: var(--space-sm); }}
.register-head b {{ font-weight: 500; font-size: 1.15rem; color: var(--color-ink); }}
.register-head span {{ font-size: 0.9rem; color: var(--color-muted); font-variant-numeric: tabular-nums; }}
.register table {{ width: 100%; border-collapse: collapse; border: 0; font-variant-numeric: tabular-nums; }}
.register th, .register td {{ border-left: 0; border-right: 0; background: transparent; vertical-align: baseline; }}
.register th {{ font-weight: 500; font-size: 0.8rem; color: var(--color-muted); text-align: left;
  padding: var(--space-xs) var(--space-xs) var(--space-xs) 0; border-top: 0;
  border-bottom: var(--rule-hair) solid var(--color-rule-2); }}
.register th.num {{ text-align: right; }}
.register td {{ font-size: 0.95rem; color: var(--color-ink-2); vertical-align: middle;
  padding: var(--space-xs) var(--space-xs) var(--space-xs) 0; border-top: var(--rule-hair) solid var(--color-rule);
  border-bottom: 0; }}
.register td.num {{ text-align: right; color: var(--color-ink); white-space: nowrap; }}
.register tr.is-active td {{ color: var(--color-accent); background: var(--color-accent-wash); }}
.register-foot {{ display: flex; justify-content: space-between; gap: var(--space-md); margin-top: var(--space-sm);
  padding-top: var(--space-xs); border-top: var(--rule-hair) solid var(--color-rule-2);
  font-size: 0.85rem; color: var(--color-muted); }}
.register-empty {{ color: var(--color-muted); padding: var(--space-lg) 0; }}

/* The two required notes */
.notes {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: var(--space-xl); }}
@media (max-width: 900px) {{ .notes {{ grid-template-columns: minmax(0, 1fr); gap: var(--space-md); }} }}
.note {{ font-family: var(--font); font-size: 1rem; line-height: 1.55; color: var(--color-ink-2); }}
.note b {{ display: block; font-weight: 500; font-size: 1.05rem; color: var(--color-ink);
  margin-bottom: var(--space-2xs); }}
.facts {{ font-family: var(--font); color: var(--color-muted); font-size: 0.95rem; margin: 0; }}
.facts b {{ font-weight: 500; color: var(--color-ink); font-variant-numeric: tabular-nums; }}
.wordmark {{ font-family: var(--font); font-weight: 400; font-stretch: 125%; font-size: 1.05rem; line-height: 1.3;
  color: var(--color-ink); border-bottom: var(--rule-hair) solid var(--color-rule-2);
  padding-bottom: var(--space-sm); margin: 0; }}
.wordmark span {{ display: block; font-stretch: 100%; font-weight: 500; font-size: 0.9rem; color: var(--color-muted); }}

/* Section heads inside the tabs: the expanded cut, a hairline above */
[data-testid="stMain"] [data-testid="stHeading"]:has(h3) {{ border-top: var(--rule-hair) solid var(--color-rule-2);
  padding-top: var(--space-md); margin-top: var(--space-xl); }}
[data-testid="stMain"] [data-testid="stHeading"] h3 {{ font-weight: 300; font-stretch: 125%; font-size: 1.9rem;
  letter-spacing: -0.015em; }}

/* Stat rows: a hairline over each figure, no card */
[data-testid="stMetric"] {{ border-top: var(--rule-hair) solid var(--color-rule-2); padding-top: var(--space-sm); }}
[data-testid="stMetricValue"] {{ font-family: var(--font); font-weight: 300; font-stretch: 125%; letter-spacing: -0.02em;
  font-variant-numeric: tabular-nums; color: var(--color-ink); }}
[data-testid="stMetricLabel"] p {{ color: var(--color-muted); }}
[data-testid="stMetricLabel"] * {{ white-space: normal !important; overflow: visible !important;
  text-overflow: clip !important; }}

/* Tabs: state by ink and the azure rule Streamlit draws */
[data-testid="stTabs"] [role="tablist"] {{ border-bottom: var(--rule-hair) solid var(--color-rule-2); }}
[data-testid="stTab"] p {{ color: var(--color-muted); white-space: nowrap; font-size: 1.05rem; }}
[data-testid="stTab"][aria-selected="true"] p {{ color: var(--color-ink); }}

/* Surfaces: lightness steps, square, hairlines only between rows */
[data-testid="stPlotlyChart"] {{ border-top: var(--rule-hair) solid var(--color-rule); padding-top: var(--space-xs); }}
[data-testid="stExpander"] details {{ border: 0; border-radius: 0; box-shadow: none; background: var(--color-paper-2); }}
[data-testid="stTable"] table {{ font-variant-numeric: tabular-nums; }}
[data-testid="stTable"] th {{ font-weight: 500; color: var(--color-muted); text-transform: none; letter-spacing: 0; }}
[data-testid="stAlert"] {{ border-radius: 0; }}

/* Sidebar: one step up from the ground */
[data-testid="stSidebar"] {{ border-right: var(--rule-hair) solid var(--color-rule); }}
[data-testid="stSidebar"] [data-testid="stHeading"] h2 {{ font-size: 1.2rem; font-weight: 500; font-stretch: 100%; }}
[data-testid="stSidebar"] [data-testid="stHeading"] h3 {{ font-size: 1rem; margin-top: var(--space-xs); }}

/* Focus: instant, on the azure */
:is(button, [role="tab"], input, summary, a):focus-visible {{
  outline: var(--rule-bar) solid var(--color-focus); outline-offset: 2px; }}

/* Motion: one settle when the page opens (Streamlit keeps these nodes across reruns, so it never replays on a
   filter change), the worklist rows arriving in order, and hover as a lightness step. Content is visible without it. */
@keyframes settle {{ from {{ opacity: 0; transform: translateY(14px); }} to {{ opacity: 1; transform: none; }} }}
@keyframes arrive {{ from {{ opacity: 0; transform: translateX(-8px); }} to {{ opacity: 1; transform: none; }} }}
.st-key-hero [data-testid="stHeading"] {{ animation: settle 900ms var(--ease-out) both; }}
.st-key-hero .lede {{ animation: settle 900ms var(--ease-out) 150ms both; }}
.st-key-hero [data-testid="stColumn"] [data-testid="stMetric"] {{ animation: settle 900ms var(--ease-out) 300ms both; }}
.st-key-hero [data-testid="stColumn"]:nth-child(2) [data-testid="stMetric"] {{ animation-delay: 380ms; }}
.st-key-hero [data-testid="stColumn"]:nth-child(3) [data-testid="stMetric"] {{ animation-delay: 460ms; }}
.st-key-hero [data-testid="stColumn"]:nth-child(4) [data-testid="stMetric"] {{ animation-delay: 540ms; }}
.st-key-city .city-head {{ animation: settle 900ms var(--ease-out) 500ms both; }}
.register tbody tr {{ animation: arrive 500ms var(--ease-out) both; animation-delay: calc(600ms + var(--i) * 45ms); }}
.register tbody tr td {{ transition: background-color var(--dur-micro) var(--ease-out); }}
.register tbody tr:hover td {{ background: var(--color-paper-2); }}
.register tbody tr.is-active:hover td {{ background: var(--color-accent-wash); }}

/* Controls: state motion only */
.stButton button, .stDownloadButton button {{
  transition: background-color var(--dur-micro) var(--ease-out), border-color var(--dur-micro) var(--ease-out),
              color var(--dur-micro) var(--ease-out); }}
@media (prefers-reduced-motion: reduce) {{
  *, *::before, *::after {{ animation: none !important; transition: none !important; }} }}
</style>
"""


def inject():
    """Add the stylesheet once per rerun (Streamlit replaces it in place)."""
    st.markdown(_CSS, unsafe_allow_html=True)


def wordmark(name, tool):
    """The product name and the tool at the head of the sidebar, where an app shell keeps them."""
    st.sidebar.markdown(f'<p class="wordmark">{escape(name)}<span>{escape(tool)}</span></p>',
                        unsafe_allow_html=True)


def header(title, purpose):
    st.title(title, anchor=False)
    st.markdown(f'<p class="lede">{escape(purpose)}</p>', unsafe_allow_html=True)


def city_head(title, note):
    """The city band's head: a title card on the left, what the dots mean on the right."""
    st.markdown(f'<div class="city-head"><b>{escape(title)}</b><span>{escape(note)}</span></div>',
                unsafe_allow_html=True)


def _spark(values, top, label):
    """Inline SVG sparkline on a scale shared across rows, so heights compare between districts."""
    if not values:
        return ''
    w, h = 120, 24
    step = w / max(len(values) - 1, 1)
    pts = ' '.join(f'{i * step:.1f},{h - 2 - (v / top) * (h - 4):.1f}' for i, v in enumerate(values))
    return (f'<svg class="spark" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" '
            f'aria-label="{escape(label)}"><polyline points="{pts}"/></svg>')


def register(rows, names, active, period, eligible, dates_ok, trend=None):
    """The top of the worklist under the city map: monthly trend and persistence beside each figure."""
    head = (f'<div class="register-head"><b>Assessment worklist</b><span>{escape(period)}</span></div>')
    if not dates_ok or rows.empty:
        body = ('<p class="register-empty">No districts match the current filters. '
                'Adjust or reset the filters in the sidebar.</p>')
    else:
        series = ({k: list(g.sort_values('offense_month')['nighttime_offenses'])
                   for k, g in trend.groupby('RPT Dist No')} if trend is not None and not trend.empty else {})
        top = max((max(v) for v in series.values() if v), default=1) or 1
        cells = []
        for _, r in rows.iterrows():
            code = r['RPT Dist No']
            active_m, eligible_m = int(r['Active months']), int(r['Eligible months'])
            values = series.get(code, [])
            spark = _spark(values, top, f'Monthly nighttime offenses, peak {max(values, default=0):,}')
            share = active_m / eligible_m if eligible_m else 0
            cls = ' class="is-active"' if code == active else ''
            cells.append(
                f'<tr{cls} style="--i: {len(cells)}"><td class="num">{int(r["Rank"])}</td>'
                f'<td>{escape(names.get(code, code))}</td>'
                f'<td class="num">{int(r["Nighttime reported offenses"]):,}</td><td>{spark}</td>'
                f'<td><span class="bar" style="--share: {share:.3f}"></span>'
                f'<span class="bar-num">{active_m}/{eligible_m}</span></td>'
                f'<td class="num">{r["Priority score"]:.2f}</td></tr>')
        body = ('<table><thead><tr><th class="num">Rank</th><th>Reporting district</th>'
                '<th class="num">Nighttime</th><th>Monthly trend</th><th>Active months</th>'
                '<th class="num">Score</th></tr></thead>'
                f'<tbody>{"".join(cells)}</tbody></table>')
    foot = (f'<div class="register-foot"><span>{len(rows)} of {eligible:,} eligible districts. Trend lines share '
            'one scale; the last month may be partial.</span><span>Selected district in azure</span></div>')
    st.markdown(f'<div class="register">{head}{body}{foot}</div>', unsafe_allow_html=True)


def notes(warning, limitation):
    """The required non-causal warning and the streetlight note, side by side on a lighter band."""
    st.markdown(
        '<div class="notes">'
        f'<div class="note"><b>Not a causal finding</b>{escape(warning)} Rankings use reported offenses only.</div>'
        f'<div class="note"><b>Streetlights are context only</b>{escape(limitation)}</div>'
        '</div>', unsafe_allow_html=True)


def facts(items):
    """(label, value) facts under the header, as one sentence-like line."""
    text = ' '.join(f'{escape(k)} <b>{escape(v)}</b>.' for k, v in items)
    st.markdown(f'<p class="facts">{text}</p>', unsafe_allow_html=True)


def chart_theme(fig):
    """Shared Plotly type and recessive chrome for every figure, from the same tokens."""
    fig.update_layout(font=dict(family=FONT, color=T['ink-2'], size=13),
                      title_font=dict(family=FONT, color=T['ink'], size=16),
                      paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)',
                      hoverlabel=dict(font=dict(family=FONT, size=13, color=T['ink']), bgcolor=T['paper-3'],
                                      bordercolor=T['rule-2']),
                      colorway=SERIES)
    axis = dict(gridcolor=T['rule'], linecolor=T['rule-2'], zeroline=False, ticks='',
                tickfont=dict(family=FONT, color=T['muted'], size=12),
                title_font=dict(family=FONT, color=T['muted'], size=12))
    fig.update_xaxes(**axis)
    fig.update_yaxes(**axis)
    return fig
