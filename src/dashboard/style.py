"""Visual layer: tokens, fonts, the page header and the shared chart theme.

Presentation only. Nothing here reads data or calculates metrics, so styling
changes never require touching analysis or adapters.

Theme: Hallmark "Almanac" (a printed reference register: slate stock, pale sheet,
blue-black ink, two rule weights, square corners, mono figures), restyled with the
hallmark-streamlit skill by Jiatong (Thomas) Yin. The team swapped the theme's
magenta accent for a civic navy. ``T`` is the one source for this stylesheet,
``.streamlit/config.toml`` and the Plotly theme; keep them in step.
"""
from html import escape

import streamlit as st

T = {
    'paper': '#c4cbd2', 'paper-2': '#bbc2c8', 'paper-3': '#aeb5bb',
    'sheet': '#e5eaef',
    'ink': '#060e15', 'ink-2': '#182027', 'muted': '#3b434b',
    'rule': '#a1a9af', 'rule-2': '#2b343b',
    'accent': '#1d3f72', 'accent-2': '#14305a', 'accent-ink': '#f2f6f9', 'focus': '#1d3f72',
    'caution': '#7a4a00',
}

FONT_DISPLAY = '"Hanken Grotesk", ui-sans-serif, system-ui, sans-serif'
FONT_BODY = '"Newsreader", ui-serif, Georgia, serif'
FONT_FIGURES = '"IBM Plex Mono", ui-monospace, monospace'
# Names other modules import (mapping.py): the chart and map chrome use the same faces and ink.
FONT_STACK = FONT_BODY
HEADING_STACK = FONT_DISPLAY
NAVY = T['ink']

_ROOT = '\n'.join(f'  --{name}: {value};' for name, value in T.items())

_CSS = f"""
<style>
/* hallmark-streamlit v0.1 · theme: almanac (dealt 1/3, accent changed to civic navy by the team) · shape: app screen · posture: restrained · genre: editorial */
/* critique: the slate page with ruled sheets reads as a city register; the remaining tell is Streamlit's own widget chrome, which stays because config, not CSS, owns it */
/* waive 63: district labels keep the middle dot (code, area, street); tested and how managers find districts (docs/agent/agent-log.md #1) */
@import url('https://fonts.googleapis.com/css2?family=Hanken+Grotesk:wght@500;600;700&family=Newsreader:opsz,wght@6..72,400;6..72,500;6..72,600&family=IBM+Plex+Mono:wght@400;500&display=swap');

:root {{
{_ROOT}
  --rule-hair: 1px; --rule-bar: 2px; --radius: 0; --radius-control: 2px;
  --space-1: 4px; --space-2: 8px; --space-3: 12px; --space-4: 16px; --space-5: 24px; --space-6: 32px;
  --dur-micro: 120ms;
}}

html, body {{ overflow-x: clip; }}
html, body, .stApp, .stMarkdown, p, li, label, input, textarea, select,
[data-testid="stCaptionContainer"] {{ font-family: {FONT_BODY}; }}
.stApp {{ color: var(--ink); }}
.block-container {{ padding-top: 3.4rem; max-width: 1440px; margin: 0 auto; }}

/* Heads: Hanken Grotesk, sentence case, one firm rule under section heads */
h1, h2, h3, h4, h5, h6 {{ font-family: {FONT_DISPLAY} !important; font-weight: 600 !important;
  letter-spacing: -0.02em; color: var(--ink) !important; }}
[data-testid="stMainBlockContainer"] h3 {{ border-bottom: var(--rule-bar) solid var(--rule-2);
  padding-bottom: var(--space-2); margin-top: var(--space-5); }}
[data-testid="stCaptionContainer"] {{ color: var(--muted); opacity: 1 !important; }}
[data-testid="stMainBlockContainer"] h3 + div [data-testid="stCaptionContainer"],
[data-testid="stHeading"] + [data-testid="stElementContainer"] [data-testid="stCaptionContainer"] {{ margin-top: var(--space-2); }}
.stMarkdown p, .stMarkdown li {{ line-height: 1.55; }}
/* Prose holds a reading measure; tables, tiles and charts keep the full width */
[data-testid="stMarkdownContainer"] > p, [data-testid="stMarkdownContainer"] > ul {{ max-width: 72ch; }}
/* Small run-in heads ("Why this score") in the display face, more air above than below */
[data-testid="stMarkdownContainer"] > p:only-child > strong:only-child {{ font-family: {FONT_DISPLAY}; font-weight: 600;
  font-size: 1.05rem; display: block; margin-top: var(--space-4); }}
code {{ font-family: {FONT_FIGURES}; font-size: .92em; }}
/* Figures typed into controls match the rest of the page's numerals */
[data-testid="stDateInput"] input, [data-testid="stNumberInput"] input {{ font-family: {FONT_FIGURES};
  font-variant-numeric: tabular-nums; font-size: .95em; }}

/* Motion: state only. No entrance animation (Streamlit reruns on every input). */
[data-stale="true"] {{ transition: opacity var(--dur-micro) linear; }}
@media (prefers-reduced-motion: reduce) {{
  *, *::before, *::after {{ animation: none !important; transition: none !important; }} }}

/* Focus stays visible on every control */
:focus-visible {{ outline: 2px solid var(--focus) !important; outline-offset: 2px; }}

/* Header: one ink band, sheet-coloured type, no glow, no eyebrow */
.hero {{ background: var(--ink); color: var(--sheet); padding: var(--space-5) var(--space-6);
  border-radius: var(--radius); margin-bottom: var(--space-4); }}
.hero [data-testid="stHeaderActionElements"], .hero h1 a {{ display: none !important; }}
.hero h1 {{ color: var(--sheet) !important; font-size: 2rem; line-height: 1.1; margin: 0 0 var(--space-2);
  padding: 0; letter-spacing: -0.03em; }}
.hero p {{ color: var(--sheet); font-size: 1.05rem; max-width: 70ch; margin: 0; }}
.hero .program {{ color: var(--paper); font-size: .92rem; margin-top: var(--space-2); }}

/* The two required notices: ruled sheets, heads in ink, no icon tiles or side stripes */
.callouts {{ display: grid; grid-template-columns: 1fr 1fr; gap: var(--space-3); margin: 0 0 var(--space-3); }}
@media (max-width: 900px) {{ .callouts {{ grid-template-columns: 1fr; }} }}
.callout {{ background: var(--sheet); border-top: var(--rule-bar) solid var(--rule-2);
  padding: var(--space-3) var(--space-4); font-size: .95rem; line-height: 1.5; color: var(--ink); }}
.callout.caution {{ border-top-color: var(--caution); }}
.callout b {{ display: block; font-family: {FONT_DISPLAY}; font-weight: 600; margin-bottom: var(--space-1); }}

/* Facts under the header */
.chips {{ display: flex; flex-wrap: wrap; gap: var(--space-2) var(--space-5); margin: var(--space-1) 0 var(--space-2);
  padding: var(--space-2) 0; border-top: var(--rule-hair) solid var(--rule); border-bottom: var(--rule-hair) solid var(--rule); }}
.chip {{ font-size: .92rem; color: var(--muted); }}
.chip b {{ color: var(--ink); font-family: {FONT_FIGURES}; font-weight: 500; font-size: .92em; }}

/* Stat row: figures in mono on the sheet, divided by hairlines, no cards */
[data-testid="stMetric"] {{ background: var(--sheet); border-top: var(--rule-bar) solid var(--rule-2);
  padding: var(--space-3) var(--space-4); border-radius: var(--radius); }}
[data-testid="stMetricValue"], [data-testid="stMetricValue"] * {{ font-family: {FONT_FIGURES} !important; font-weight: 500 !important;
  font-variant-numeric: tabular-nums; font-size: 1.7rem !important; color: var(--ink) !important;
  letter-spacing: -0.02em; }}
[data-testid="stMetricLabel"] {{ min-height: 2.7em; align-items: flex-start; justify-content: flex-start; }}
[data-testid="stMetricLabel"] p {{ font-family: {FONT_BODY}; font-weight: 500; color: var(--muted); line-height: 1.35; }}
[data-testid="stMetricLabel"] * {{ white-space: normal !important; overflow: visible !important;
  text-overflow: clip !important; }}

/* Tabs: grotesk labels, the selected one underlined in the accent */
[data-testid="stTabs"] [role="tablist"] {{ gap: var(--space-1); border-bottom: var(--rule-hair) solid var(--rule-2); }}
[data-testid="stTab"] {{ border-radius: var(--radius); padding: var(--space-2) var(--space-4) !important; }}
[data-testid="stTab"] p {{ font-family: {FONT_DISPLAY}; font-weight: 600; font-size: 1rem; color: var(--muted); }}
[data-testid="stTab"]:hover {{ background: var(--paper-2); }}
[data-testid="stTab"][aria-selected="true"] p {{ color: var(--ink); }}
.react-aria-SelectionIndicator {{ background: var(--accent) !important; height: var(--rule-bar) !important; }}

/* Controls: 2px corners, no lift */
.stButton button, .stDownloadButton button, .stLinkButton a {{ border-radius: var(--radius-control);
  font-family: {FONT_DISPLAY}; font-weight: 500; background: transparent; border: var(--rule-hair) solid var(--ink);
  color: var(--ink); }}
.stButton button:hover, .stDownloadButton button:hover, .stLinkButton a:hover {{ background: var(--sheet);
  border-color: var(--ink); color: var(--ink); }}
.stButton button:disabled {{ border-color: var(--rule); color: var(--muted); }}
[data-baseweb="select"] > div, [data-baseweb="input"] {{ border-radius: var(--radius-control) !important; }}

/* Surfaces: sheets laid on the slate, hairlines, no shadows */
[data-testid="stExpander"] details {{ border-radius: var(--radius); border: var(--rule-hair) solid var(--rule);
  background: var(--sheet); }}
[data-testid="stExpander"] summary p {{ font-family: {FONT_DISPLAY}; font-weight: 600; }}
[data-testid="stDataFrame"], [data-testid="stTable"] {{ border-top: var(--rule-bar) solid var(--rule-2); }}
[data-testid="stPlotlyChart"] {{ background: var(--sheet); border-top: var(--rule-bar) solid var(--rule-2);
  padding: var(--space-2) var(--space-3); }}
[data-testid="stAlert"] {{ border-radius: var(--radius); }}

/* Sidebar: one paper step */
[data-testid="stSidebar"] {{ background: var(--paper-2); border-right: var(--rule-hair) solid var(--rule); }}
[data-testid="stSidebar"] h2 {{ font-size: 1.25rem; }}
[data-testid="stSidebar"] h3 {{ font-size: 1.02rem; margin-top: var(--space-3); }}
</style>
"""


def inject():
    """Add the stylesheet once per rerun (Streamlit replaces it in place)."""
    st.markdown(_CSS, unsafe_allow_html=True)


def hero(title, purpose, eyebrow):
    """Ink band with the title and purpose; the program name follows as a plain line, never an eyebrow."""
    st.markdown(f'<div class="hero"><h1>{escape(title)}</h1><p>{escape(purpose)}</p>'
                f'<p class="program">Part of the {escape(eyebrow)}</p></div>', unsafe_allow_html=True)


def callouts(warning, limitation):
    """The required non-causal warning and the streetlight note, as two ruled sheets."""
    st.markdown(
        '<div class="callouts">'
        f'<div class="callout caution"><b>Not a causal finding</b>{escape(warning)}</div>'
        f'<div class="callout"><b>Rankings use reported offenses only</b>{escape(limitation)}</div>'
        '</div>', unsafe_allow_html=True)


def chips(items):
    """Row of (label, value) facts under the header."""
    html = ''.join(f'<span class="chip">{escape(k)} <b>{escape(v)}</b></span>' for k, v in items)
    st.markdown(f'<div class="chips">{html}</div>', unsafe_allow_html=True)


def chart_theme(fig):
    """Shared Plotly theme from the same tokens: ink type, hairline grid, no motion."""
    fig.update_layout(font=dict(family=FONT_BODY, color=T['ink-2'], size=13),
                      title_font=dict(family=FONT_DISPLAY, color=T['ink'], size=17),
                      paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)',
                      hoverlabel=dict(font=dict(family=FONT_BODY, size=13, color=T['ink']), bgcolor=T['sheet'],
                                      bordercolor=T['rule-2']))
    fig.update_xaxes(gridcolor=T['rule'], linecolor=T['rule-2'], zerolinecolor=T['rule-2'],
                     tickfont=dict(color=T['muted'], family=FONT_FIGURES))
    fig.update_yaxes(gridcolor=T['rule'], linecolor=T['rule-2'], zerolinecolor=T['rule-2'],
                     tickfont=dict(color=T['muted'], family=FONT_FIGURES))
    return fig
