"""Design system: tokens, the one stylesheet, and the shared chart theme.

Presentation only. Nothing here reads data or calculates metrics, so styling
changes never require touching analysis or adapters.

Product redesign (hallmark-streamlit redesign, team brief 2026-12-01): a bright
analytics workspace. White surfaces on an off-white canvas, one sans-serif
family (Inter) with tabular figures, slate text, one blue accent for selection
and action, amber reserved for streetlights. ``T`` is the single source for this
stylesheet, ``.streamlit/config.toml``, the Plotly theme and the map colours.
Layout regions are styled through ``st.container(key=...)`` classes
(``.st-key-<key>``), which Streamlit documents as stable, never through its
generated ``st-emotion-cache-*`` classes.
"""
import streamlit as st

T = {
    'canvas': '#f8fafc',     # application background
    'surface': '#ffffff',    # panels, tables, charts
    'ink': '#0f172a',        # primary text
    'ink-2': '#334155',      # strong secondary text
    'muted': '#64748b',      # secondary text, captions
    'border': '#e2e8f0',     # hairlines
    'border-2': '#cbd5e1',   # control edges
    'accent': '#2563eb',     # selection, primary action, the one chart series
    'accent-2': '#93c5fd',   # second part of a split bar (persistence points)
    'accent-ink': '#ffffff',
    'accent-soft': '#eff6ff',  # selected and hover states
    'focus': '#2563eb',
    'light': '#eab308',      # streetlights, powered (city record)
    'light-unknown': '#64748b',  # streetlights, power not recorded
    'spot': '#c2410c',       # spots to check
    'caution': '#b45309',    # the required non-causal note
}

FONT = '"Inter", ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif'
# Names other modules import (mapping.py).
FONT_STACK = FONT
HEADING_STACK = FONT
NAVY = T['ink']

_ROOT = '\n'.join(f'  --{name}: {value};' for name, value in T.items())

_CSS = f"""
<style>
/* hallmark-streamlit v0.1 · theme: custom (team brief: light canvas, slate ink, blue accent) · shape: app screen · posture: restrained · genre: modern-minimal */
/* critique: Streamlit still draws its own widget internals (date picker, multiselect tags); they are themed through config, not restyled, to stay stable across releases */
/* waive 63: district labels keep the middle dot (code, area, street); tested and how managers find districts (docs/agent/agent-log.md #1) */
/* waive 1: Inter is the team's requested face (redesign brief, 2026-12-01); one family across UI, tables and charts */
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

:root {{
{_ROOT}
  --radius: 6px; --radius-lg: 8px;
  --space-1: 4px; --space-2: 8px; --space-3: 12px; --space-4: 16px; --space-5: 24px; --space-6: 32px;
  --dur-micro: 120ms;
}}

html, body {{ overflow-x: clip; }}
html, body, .stApp, p, li, label, input, textarea, select, button, [data-testid="stCaptionContainer"] {{
  font-family: {FONT}; }}
.stApp {{ background: var(--canvas); color: var(--ink); }}
[data-testid="stHeader"] {{ background: transparent; height: 0; }}
.block-container {{ padding: var(--space-3) var(--space-6) var(--space-6); max-width: 1880px; margin: 0 auto; }}

/* Type: one family, compact scale, tabular figures */
h1, h2, h3, h4, h5, h6 {{ font-family: {FONT} !important; color: var(--ink) !important; letter-spacing: -0.01em; }}
h1 {{ font-size: 1.5rem !important; font-weight: 600 !important; padding: 0 !important; }}
h2 {{ font-size: 1.15rem !important; font-weight: 600 !important; }}
h3 {{ font-size: 1.05rem !important; font-weight: 600 !important; padding: var(--space-3) 0 var(--space-1) !important; }}
h4 {{ font-size: .95rem !important; font-weight: 600 !important; }}
.stMarkdown p, .stMarkdown li {{ line-height: 1.55; font-size: .95rem; }}
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {{ color: var(--muted) !important; opacity: 1 !important;
  font-size: .85rem; }}
[data-testid="stMarkdownContainer"] > p {{ max-width: 90ch; }}
code {{ font-size: .85em; }}

/* Motion: state only */
@media (prefers-reduced-motion: reduce) {{
  *, *::before, *::after {{ animation: none !important; transition: none !important; }} }}
:focus-visible {{ outline: 2px solid var(--focus) !important; outline-offset: 2px; }}

/* Top bar: name, section navigation, data freshness in one row */
.st-key-topbar {{ border-bottom: 1px solid var(--border); padding: 0 0 var(--space-2); margin-bottom: var(--space-4); }}
.st-key-topbar p {{ margin: 0; }}
.st-key-brand p {{ font-weight: 600; font-size: .95rem; color: var(--ink); white-space: nowrap; }}
.st-key-brand [data-testid="stCaptionContainer"] p {{ font-weight: 400; font-size: .8rem; }}
.st-key-freshness p {{ font-size: .85rem; color: var(--muted); text-align: right; white-space: nowrap; margin: 0; }}
.st-key-freshness [data-testid="stMarkdownContainer"] {{ display: flex; justify-content: flex-end; }}
.st-key-freshness strong {{ color: var(--ink); font-weight: 600; font-variant-numeric: tabular-nums; }}
.st-key-nav [data-testid="stButtonGroup"] button {{ border: 0; background: transparent; color: var(--muted);
  font-weight: 500; border-radius: var(--radius); padding: var(--space-1) var(--space-3); }}
.st-key-nav [data-testid="stButtonGroup"] button:hover {{ color: var(--ink); background: var(--accent-soft); }}
.st-key-nav [data-testid="stButtonGroup"] button[aria-checked="true"],
.st-key-nav [data-testid="stButtonGroup"] button[kind="segmented_controlActive"] {{
  color: var(--accent); background: var(--accent-soft); }}

/* Page head and the required note */
.st-key-pagehead h1 {{ margin-bottom: 0; }}
/* Plain text, no box: a bordered container clipped its own second line (Streamlit fixes the
   element height before the text wraps). */
.st-key-notice {{ margin-bottom: var(--space-2); }}
.st-key-notice [data-testid="stCaptionContainer"] p {{ color: var(--ink-2) !important; margin: 0; }}
.st-key-notice strong {{ color: var(--caution); font-weight: 600; }}

/* Filter toolbar: one surface strip, controls aligned on one baseline */
.st-key-filters {{ background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius-lg);
  padding: var(--space-3) var(--space-4) var(--space-2); margin-bottom: var(--space-4); }}
.st-key-filters [data-testid="stCheckbox"] label p {{ font-size: .85rem; }}
.st-key-activefilters [data-testid="stCaptionContainer"] p {{ color: var(--ink-2); }}

/* KPI strip: one row, figures left-aligned, hairline dividers, no cards */
.st-key-kpis {{ background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius-lg);
  padding: var(--space-3) var(--space-4); margin-bottom: var(--space-4); }}
.st-key-kpis [data-testid="stColumn"] + [data-testid="stColumn"] {{ border-left: 1px solid var(--border);
  padding-left: var(--space-4); }}
[data-testid="stMetric"] {{ padding: 0; background: transparent; }}
[data-testid="stMetricValue"], [data-testid="stMetricValue"] * {{ font-size: 1.45rem !important; font-weight: 600 !important;
  font-variant-numeric: tabular-nums; color: var(--ink) !important; }}
[data-testid="stMetricLabel"] p {{ font-size: .8rem; font-weight: 500; color: var(--muted); }}
[data-testid="stMetricLabel"] * {{ white-space: normal !important; overflow: visible !important; text-overflow: clip !important; }}

/* Panels: surfaces with one hairline; the map and table are the workspace */
.st-key-panel_table, .st-key-panel_map, .st-key-panel_left, .st-key-panel_right {{ background: var(--surface);
  border: 1px solid var(--border); border-radius: var(--radius-lg); padding: var(--space-3) var(--space-4); }}
[data-testid="stPlotlyChart"] {{ background: var(--surface); border-radius: var(--radius); }}
[data-testid="stDataFrame"] {{ border: 1px solid var(--border); border-radius: var(--radius); }}
[data-testid="stExpander"] details {{ background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius-lg); }}
[data-testid="stExpander"] summary p {{ font-weight: 500; font-size: .92rem; }}
[data-testid="stAlert"] {{ border-radius: var(--radius); }}

/* Controls */
.stButton button, .stDownloadButton button {{ border-radius: var(--radius); font-weight: 500; font-size: .88rem; }}
[data-baseweb="select"] > div, [data-baseweb="input"], [data-testid="stDateInput"] input {{ border-radius: var(--radius) !important; }}
[data-testid="stDateInput"] input, [data-testid="stNumberInput"] input {{ font-variant-numeric: tabular-nums; }}
[data-testid="stPopoverBody"] {{ min-width: 360px; }}
</style>
"""


def inject():
    """Add the stylesheet once per rerun (Streamlit replaces it in place)."""
    st.markdown(_CSS, unsafe_allow_html=True)


def chart_theme(fig):
    """Shared Plotly theme from the same tokens: one family, slate text, hairline grid, no motion."""
    fig.update_layout(font=dict(family=FONT, color=T['ink-2'], size=12),
                      title_font=dict(family=FONT, color=T['ink'], size=14),
                      paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)',
                      legend=dict(font=dict(size=12, color=T['ink-2'])),
                      hoverlabel=dict(font=dict(family=FONT, size=12, color=T['ink']), bgcolor=T['surface'],
                                      bordercolor=T['border-2']))
    fig.update_xaxes(gridcolor=T['border'], linecolor=T['border-2'], zerolinecolor=T['border-2'],
                     tickfont=dict(color=T['muted']), title_font=dict(color=T['muted'], size=12))
    fig.update_yaxes(gridcolor=T['border'], linecolor=T['border-2'], zerolinecolor=T['border-2'],
                     tickfont=dict(color=T['muted']), title_font=dict(color=T['muted'], size=12))
    return fig
