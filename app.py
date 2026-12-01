"""Community Safety Resource Planner: Streetlight Assessment (Phase 3 MVP).

Run from the repository root:
    .venv\\Scripts\\python.exe -m streamlit run app.py

UI and session state only. Metrics come from ``src.analysis`` through the
presentation adapters in ``src.dashboard``.
"""
import logging
from dataclasses import astuple

import pandas as pd
import streamlit as st

from src.analysis import Filters, eligible_months, selected_interval
from src.config import FREQUENCY_WEIGHT, PERSISTENCE_WEIGHT
from src.dashboard import adapters, charts, export, filtering, mapping, settings, style
from src.dashboard import streetlights as lights_view
from src.dashboard.loading import file_signature, launch_signature, load_bundle
from src.streetlights import LIGHTS, PROXIMITY, QUALITY as LIGHTS_QUALITY, RADIUS_FT
from src.dashboard.validation import DataError

log = logging.getLogger('dashboard')
st.set_page_config(page_title='Streetlight Assessment Planner', page_icon=':material/lightbulb:', layout='wide')
style.inject()

NON_DISTRICT = [f for f in settings.CATEGORY_FILTERS if f[0] != 'districts']


# ------------------------------------------------------------------ caching
@st.cache_resource(show_spinner=False, max_entries=2)
def cached_bundle(signature):
    """Canonical frame + metadata, keyed by resolved path/size/mtime signature (read-only, shared)."""
    return load_bundle()


@st.cache_data(show_spinner=False, max_entries=64)
def cached_universe(signature, filter_key):
    """U for an immutable non-district F; shared because it holds no user selection state."""
    return adapters.scoring_universe(cached_bundle(signature).frame, Filters(*filter_key))


@st.cache_data(show_spinner=False, max_entries=4)
def cached_options(signature):
    bundle = cached_bundle(signature)
    return {col: filtering.source_options(bundle.frame, col, bundle.meta['full_max_date'])
            for _, col, _ in NON_DISTRICT}


@st.cache_resource(show_spinner=False, max_entries=2)
def cached_lights(signature):
    """Streetlight points and offense proximity, or None (optional context; never blocks the app)."""
    return lights_view.load()


def lights_signature():
    try:
        return tuple(file_signature(p) for p in (LIGHTS, PROXIMITY, LIGHTS_QUALITY))
    except (DataError, OSError):
        return None


@st.cache_data(show_spinner=False, max_entries=2)
def cached_streets(signature):
    return adapters.district_streets(cached_bundle(signature).frame)


def session_memo(name, key, fn):
    """Per-session memo for user-specific selected results (never a shared global cache)."""
    store = st.session_state.setdefault('_memo', {})
    if (name, key) not in store:
        if len(store) > 48:
            store.clear()
        store[(name, key)] = fn()
    return store[(name, key)]


# ------------------------------------------------------------------ state
def defaults(bounds):
    values = {'start': bounds[0] if bounds else None, 'end': bounds[1] if bounds else None,
              'min_active': settings.DEFAULT_MIN_ACTIVE, 'top_n': settings.DEFAULT_TOP_N,
              'sort': settings.DEFAULT_SORT, 'active_district': None, 'evidence_select': None,
              'compare_select': [], 'show_all_columns': False}
    for attr, _, _ in settings.CATEGORY_FILTERS:
        values[f'all_{attr}'] = True
        values[f'sel_{attr}'] = []
    return values


def init_state(bounds):
    for key, value in defaults(bounds).items():
        st.session_state.setdefault(key, value)
    st.session_state.setdefault('table_nonce', 0)
    st.session_state.setdefault('notices', [])
    if bounds:  # keep stored dates inside the loaded data's range
        for key in ('start', 'end'):
            value = st.session_state[key]
            if value is None or value < bounds[0] or value > bounds[1]:
                st.session_state[key] = bounds[0] if key == 'start' else bounds[1]


def reset_all():
    for key, value in defaults(st.session_state['_bounds']).items():
        st.session_state[key] = value
    st.session_state['table_nonce'] += 1
    st.session_state.pop('_memo', None)


def set_active(district):
    st.session_state['active_district'] = district
    st.session_state['evidence_select'] = district


def clear_active():
    set_active(None)
    st.session_state['table_nonce'] += 1


def on_evidence_change():
    st.session_state['active_district'] = st.session_state['evidence_select']


def on_table_select(key):
    rows = st.session_state[key].selection.rows
    order = st.session_state.get('_t_order', [])
    set_active(order[rows[0]] if rows and rows[0] < len(order) else None)


# ------------------------------------------------------------------ helpers
def fmt_int(v):
    return f'{int(v):,}'


def table_config():
    return {
        'Rank': st.column_config.NumberColumn('Rank', format='localized', width=56, help='Original rank among all districts after non-district filters.'),
        'RPT Dist No': st.column_config.TextColumn('Reporting district', width=262),
        'AREA NAME': st.column_config.TextColumn('Area', width=88),
        'Priority score': st.column_config.NumberColumn('Score', format='%.2f', width=62, help=settings.SCORE_FORMULA),
        'Nighttime reported offenses': st.column_config.NumberColumn('Nighttime', format='localized', width=78, help='Nighttime reported offenses'),
        'Active months': st.column_config.NumberColumn('Active', format='localized', width=60, help='Active months: months with at least one nighttime reported offense'),
        'Eligible months': st.column_config.NumberColumn('Eligible', format='localized', width=64, help='Eligible months: calendar months in the selected period'),
        'Persistence rate': st.column_config.NumberColumn('Persist.', format='percent', width=68, help='Persistence rate: active months / eligible months'),
        'Average monthly nighttime offenses': st.column_config.NumberColumn('Avg/mo', format='%.2f', width=64, help='Average monthly nighttime offenses'),
        'Recent nighttime offenses': st.column_config.NumberColumn('Recent', format='localized', width=60, help='Recent nighttime offenses: latest up to three complete months'),
        'Valid mapped nighttime offenses': st.column_config.NumberColumn('Mapped', format='localized', width=64, help='Valid mapped nighttime offenses'),
        'Frequency percentile': st.column_config.NumberColumn(format='%.4f'),
        'Persistence percentile': st.column_config.NumberColumn(format='%.4f'),
    }


def show_chart(fig, empty_message, key):
    if fig is None:
        st.info(empty_message)
    else:
        st.plotly_chart(fig, config={'displaylogo': False}, key=key)


def display_frame(frame, columns):
    """On-screen copy only: the frames behind downloads keep plain district codes."""
    out = frame[columns].copy()
    out['RPT Dist No'] = out['RPT Dist No'].map(adapters.district_names(frame, streets=streets))
    if 'AREA NAME' in out:
        out['AREA NAME'] = out['AREA NAME'].map(adapters.area_label)
    return out


MAP_LAYER_KEYS = [f'{m}_{layer}' for m in ('map_overview', 'map_evidence') for layer in ('offenses', 'powered', 'unknown')]


def render_map(d, filters, ids, title, period, scope_label, key, lights=None, spots=None, lights_on=True, height=480):
    """Map is isolated: any failure leaves metrics/tables/export usable.

    Layer switches: offenses, powered lights and unknown-power lights (the last two only when
    ``lights`` loaded). ``lights_on`` sets whether the light layers start on; after that the
    switches keep the user's choice, including across section changes.
    """
    try:
        memo_key = (signature, astuple(filters), tuple(ids))
        cells = session_memo('cells', memo_key, lambda: mapping.generalize(adapters.mapped_records(d, filters, ids)))
        if cells.empty:
            st.info('No valid mapped nighttime offenses in this scope. Metrics and tables remain available.')
            return
        shown, reduced = mapping.render_cells(cells)
        st.session_state.setdefault(f'{key}_offenses', True)
        st.session_state.setdefault(f'{key}_powered', lights_on)
        st.session_state.setdefault(f'{key}_unknown', lights_on)
        switches = st.columns([1, 1.35, 1.35, 1])
        show_offenses = switches[0].toggle('Offenses', key=f'{key}_offenses')
        show_powered = show_unknown = False
        if lights is not None:
            # Meaning of each layer is in the map legend and in Methods; no help icons here.
            show_powered = switches[1].toggle('Powered lights', key=f'{key}_powered')
            show_unknown = switches[2].toggle('Unknown power', key=f'{key}_unknown')
        nearby, light_note = None, ''
        if show_powered or show_unknown:
            nearby = lights_view.lights_near_offenses(lights, shown, settings.MAP_DECIMALS)
            capped = len(nearby) >= lights_view.MAX_MAP_LIGHTS
            power = nearby['STATUS'].map(lights_view.power_label)
            keep = (power.eq('Unknown') & show_unknown) | (power.ne('Unknown') & show_powered)
            nearby = nearby.loc[keep]
            light_note = (f" Showing {int(power[keep].ne('Unknown').sum()):,} powered and "
                          f"{int(power[keep].eq('Unknown').sum()):,} unknown-power listed streetlights within about "
                          '200 m of the mapped offenses' + (' (capped; those beside the busiest areas first)' if capped
                                                            else '') + f'. Source: {lights_view.source_line(lights)}.')
        fig = mapping.map_figure(shown, title, period, lights=nearby, spots=spots, show_offenses=show_offenses,
                                 height=height)
        st.plotly_chart(fig, config={'displaylogo': False, 'scrollZoom': True}, key=key)
        outside = mapping.view(shown)['outside']
        st.caption(f'{scope_label}. {int(cells["offenses"].sum()):,} mapped nighttime reported offenses in '
                   f'{len(cells):,} cells. Locations are approximate: valid coordinates rounded to '
                   f'{settings.MAP_DECIMALS} decimals (about 100 m). Not measured lighting conditions.'
                   + (f' Rendering reduced to the {len(shown):,} busiest of {len(cells):,} cells; counts are '
                      'unaffected.' if reduced else '')
                   + (f' The map opens on where most points are; {outside:,} plot outside this view, so zoom out to '
                      'see them.' if outside else '') + light_note)
    except Exception:  # noqa: BLE001
        log.exception('map rendering failed')
        st.warning('The map could not be rendered. Metrics, charts and export are unaffected.')


# ------------------------------------------------------------------ top bar + load
PAGES = ['Priority Overview', 'District Evidence', 'Compare Districts', 'Methods & Data Quality']
PAGE_HEAD = {
    PAGES[0]: ('Which districts merit assessment first?',
               'Reporting districts ranked by how often and how consistently nighttime offenses are reported. '
               'Select a row to see its evidence.'),
    PAGES[1]: ("Is this district's pattern recurring or concentrated?",
               'One district: its score, monthly pattern, what and where offenses are reported, and nearby '
               'listed streetlights.'),
    PAGES[2]: ('How do selected districts compare on the same evidence?',
               'Two to five districts side by side, with their original ranks.'),
    PAGES[3]: ('How reliable and interpretable is this evidence?',
               'Limitations, definitions, the full-source audit and data provenance.'),
}
# Widgets that live on one section only. Re-assigning them each run keeps their values while
# another section is shown (Streamlit otherwise drops state for widgets that were not drawn).
PERSIST = ['sort', 'top_n', 'show_all_columns', 'evidence_select', 'compare_select'] + MAP_LAYER_KEYS

st.session_state.setdefault('page', PAGES[0])
with st.container(key='topbar'):
    brand_col, nav_col, fresh_col = st.columns([1.25, 3, 1.25], vertical_alignment='center')
    with brand_col.container(key='brand'):
        st.markdown('**Streetlight Assessment Planner**')
        st.caption(settings.APP_EYEBROW)
    with nav_col.container(key='nav'):
        page = st.segmented_control('Section', PAGES, key='page', required=True, label_visibility='collapsed')
    freshness = fresh_col.container(key='freshness')

try:
    signature = launch_signature()
    with st.spinner('Loading and validating the data...'):
        bundle = cached_bundle(signature)
except DataError as err:
    log.exception('data load failed')
    st.error(f'**{err.title}.** {err.public_message}')
    st.markdown(f'**How to recover:** {err.recovery}')
    st.stop()
except Exception:  # noqa: BLE001
    log.exception('unexpected load failure')
    st.error('**Data error.** The dashboard data could not be loaded. See the local console log for details.')
    st.stop()

d, meta, quality = bundle.frame, bundle.meta, bundle.quality
lights = cached_lights(lights_signature())
bounds = filtering.date_bounds(meta['full_max_date'])
st.session_state['_bounds'] = bounds
init_state(bounds)
for persisted in PERSIST:
    if persisted in st.session_state:
        st.session_state[persisted] = st.session_state[persisted]

data_through = pd.Timestamp(meta['data_through']) if meta['data_through'] else None
freshness.markdown(
    (f'Data through **{data_through:%b %d, %Y}**' if data_through else 'No valid dates'),
    help=f"Source file {meta['processed_file'].rsplit('/', 1)[-1]} ({meta['rows']:,} rows). "
         f'{settings.NIGHT_DEFINITION} Data refreshes on the 1st of each month when LAPD publishes a newer file.')

title, description = PAGE_HEAD[page]
with st.container(key='pagehead'):
    st.title(title, anchor=False)
    st.caption(description)
with st.container(key='notice'):
    st.caption(f':material/info: **Not a causal finding.** {settings.WARNING_TEXT} Streetlights show listed locations, '
               'not whether lights work.')

# ------------------------------------------------------------------ filter toolbar
ADVANCED = NON_DISTRICT[1:]  # offense codes, descriptions, crime against, premises

with st.container(key='filters'):
    bar = st.columns([1, 1, 1.5, 2.2, 0.8], vertical_alignment='bottom')
    dates_ok = bounds is not None
    start = bar[0].date_input('Start date (inclusive)', key='start', min_value=bounds[0] if bounds else None,
                              max_value=bounds[1] if bounds else None, disabled=not dates_ok, format='YYYY-MM-DD')
    end = bar[1].date_input('End date (inclusive)', key='end', min_value=bounds[0] if bounds else None,
                            max_value=bounds[1] if bounds else None, disabled=not dates_ok, format='YYYY-MM-DD')
    area_box, district_box = bar[2].container(), bar[3].container()
    bar[4].button('Reset filters', on_click=reset_all, width='stretch', key='reset_button',
                  icon=':material/restart_alt:', help='Reset every filter and selection to its default.')
    # A plain expander, not a popover: popover bodies redraw checkboxes unreliably after reruns.
    # Its label stays fixed so it keeps its open or closed state while filters change.
    more_filters = st.expander('More filters: offense, premise, crime against, minimum active months',
                               icon=':material/tune:')
    advanced_cols = more_filters.columns([1, 1, 1, 1, 0.8])
    filter_messages = st.container()
    active_line = st.container(key='activefilters')

if not dates_ok:
    filter_messages.error('Data error: no valid occurrence dates in the data. Date-dependent controls are disabled.')
errors = filtering.date_errors(start, end, bounds)
for e in errors:
    filter_messages.error(e)
dates_ok = not errors

options = cached_options(signature)
streets = cached_streets(signature)
categories = {}


def lower_label(label):
    """Lowercase a filter label for use mid-sentence, keeping acronyms such as NIBR."""
    return ' '.join(w if w.isupper() else w.lower() for w in label.split())


def category_widget(container, attr, column, label, choices, names=None, help=None):
    """All and none stay distinct: untick All to choose values; choosing nothing means no records."""
    with container:
        all_on = st.checkbox(f'All {lower_label(label)}', key=f'all_{attr}', help=help or
                             'All includes records whose category is missing. Untick to choose specific values.')
        if not all_on:
            st.multiselect(label, choices, key=f'sel_{attr}', placeholder='Search and choose',
                           format_func=(lambda v: names.get(v, v)) if names else str, label_visibility='collapsed')
            if not st.session_state[f'sel_{attr}']:
                st.caption(f'No {lower_label(label)} selected: results are empty until you choose values or tick All.')
    categories[attr] = (all_on, st.session_state[f'sel_{attr}'])


category_widget(area_box, 'areas', 'AREA NAME', 'Areas', options['AREA NAME'])
for col, (attr, column, label) in zip(advanced_cols, ADVANCED):
    category_widget(col.container(), attr, column, label, options[column])

# F (no district) -> U, computed before the district widget so options derive from U.
f_no_district = filtering.build_filters(start if dates_ok else None, end if dates_ok else None,
                                        {**categories, 'districts': (True, ())})
if dates_ok:
    universe = cached_universe(signature, astuple(f_no_district))
else:
    universe = pd.DataFrame(columns=settings.RANKED_COLUMNS)
district_choices = list(universe.sort_values('RPT Dist No')['RPT Dist No']) if len(universe) else []
universe_names = adapters.district_names(universe, streets=streets)

previous = list(st.session_state['sel_districts'])
st.session_state['sel_districts'] = adapters.reconcile(previous, district_choices)
category_widget(district_box, 'districts', 'RPT Dist No', 'Reporting districts', district_choices,
                names=universe_names, help=settings.DISTRICT_CODE_HELP)
if previous and not st.session_state['sel_districts'] and not st.session_state['all_districts']:
    district_box.caption('None of the previously chosen districts exist under the current filters, '
                         'so the district selection is now empty.')

filters = filtering.build_filters(start if dates_ok else None, end if dates_ok else None, categories)
interval = selected_interval(d, filters) if dates_ok else (None, None)
month_count = len(eligible_months(*interval)) if dates_ok else 0

with advanced_cols[4]:
    clamped = adapters.clamp_min_active(st.session_state['min_active'], month_count)
    if clamped is not None:
        st.session_state['min_active'] = clamped
        st.number_input('Minimum active months', min_value=1, max_value=month_count, step=1, key='min_active',
                        help='Hide districts active in fewer months. This never changes scores or ranks.')
    else:
        st.number_input('Minimum active months', value=1, disabled=True, key='_min_active_disabled')
        st.caption('Disabled: the selected period has no eligible months.')
min_active = clamped or 1


def active_filter_summary():
    """One plain line saying which filters differ from their defaults."""
    parts = []
    if bounds and dates_ok and (start, end) != tuple(bounds):
        parts.append(f'dates {start:%b %d, %Y} to {end:%b %d, %Y}')
    for attr, _, label in settings.CATEGORY_FILTERS:
        on, chosen = categories.get(attr, (True, []))
        if not on:
            parts.append(f'{lower_label(label)}: {len(chosen):,} chosen' if chosen else f'{lower_label(label)}: none chosen')
    if min_active != settings.DEFAULT_MIN_ACTIVE:
        parts.append(f'active in at least {min_active} months')
    return ('Filtered by ' + '; '.join(parts) + '.') if parts else 'No filters applied: all areas, districts and categories.'


active_line.caption(active_filter_summary())

# ------------------------------------------------------------------ scopes
E = adapters.eligible_scope(universe, filters.districts, min_active) if dates_ok else universe.iloc[:0]
e_ids = list(E.sort_values('Rank')['RPT Dist No'])
names = adapters.district_names(E, streets=streets)  # '0182 · Central · near S Flower St'
ranked_names = adapters.district_names(E, with_rank=True, streets=streets)  # same label plus '(rank 1)'
zero_night = adapters.zero_night_districts(universe)
if st.session_state['active_district'] and st.session_state['active_district'] not in e_ids:
    gone = st.session_state['active_district']
    st.session_state['notices'].append(
        f"District {universe_names.get(gone, gone)} no longer matches your filters, so it was deselected.")
    set_active(None)
if st.session_state['evidence_select'] not in [None] + e_ids:
    st.session_state['evidence_select'] = None
pruned = adapters.reconcile(st.session_state['compare_select'], e_ids)
if len(pruned) != len(st.session_state['compare_select']):
    st.session_state['notices'].append('Comparison districts that no longer match your filters were removed.')
st.session_state['compare_select'] = pruned
recent = adapters.recent_for(d, filters) if dates_ok else (None, None)
recent_text = adapters.recent_label(*recent)
period = adapters.period_label(*interval) if dates_ok else 'No valid period'
resolved = filtering.resolved_dates(d, filters) if dates_ok else (None, None)

for notice in st.session_state['notices']:
    st.toast(notice)
st.session_state['notices'] = []

partial = adapters.partial_months(*interval) if dates_ok else []


def open_evidence():
    st.session_state['page'] = PAGES[1]


# ------------------------------------------------------------------ overview
if page == PAGES[0]:
    if not dates_ok:
        st.error('Choose a valid date range in the filter bar to see results. Filters are kept as entered.')
    k = adapters.kpi_summary(E)
    with st.container(key='kpis'):
        c1, c2, c3, c4 = st.columns(4)
        c1.metric('Nighttime reported offenses', fmt_int(k['nighttime']),
                  help=f'{period}. {settings.NIGHT_DEFINITION}')
        c2.metric('Eligible reporting districts', fmt_int(k['districts']),
                  help=f'{settings.ELIGIBLE_HELP} Districts must be active in at least {min_active} month(s). The '
                       "table limit doesn't change these totals.")
        c3.metric('Mean district persistence', charts.percent(k['mean_persistence']),
                  help='Average persistence rate across these districts, each counted equally.')
        c4.metric('Valid mapped nighttime offenses', fmt_int(k['mapped']),
                  help=f"Mapped coverage: {charts.percent(k['coverage'])}")

    top_n = st.session_state['top_n']
    T = adapters.overview_rows(E, top_n, st.session_state['sort'])
    st.session_state['_t_order'] = list(T['RPT Dist No'])
    table_col, map_col = st.columns([1.08, 1], gap='medium')

    with table_col.container(key='panel_table'):
        shown = 'all' if top_n == 'All' else f'top {top_n}'
        st.subheader(f'Ranked reporting districts ({shown} of {len(E):,} eligible)', anchor=False)
        zero_note = (f' {zero_night:,} district(s) with zero nighttime offenses score 0 and are not listed; see '
                     '"How zeros are handled" in Methods & Data Quality.' if zero_night else '')
        st.caption(f'Recent = {recent_text}.',
                   help=f'Rank is out of all {len(universe):,} districts after non-district filters, including '
                        f'{len(universe) - len(E):,} not listed here (zero nighttime offenses, or below the minimum '
                        f'active months or district selection). {settings.DISTRICT_CODE_SHORT}{zero_note}')
        controls = st.columns([2.2, 1, 1.15, 1.15], vertical_alignment='bottom')
        sort_label = controls[0].selectbox('Sort table by', list(settings.SORT_OPTIONS), key='sort',
                                           help='Reorders the shown rows only; membership, scores and ranks are unchanged.')
        controls[1].selectbox('Show', settings.TOP_N_OPTIONS, key='top_n',
                              format_func=lambda v: 'All' if v == 'All' else f'Top {v}',
                              help='Limits the table, map and downloads. Totals above are unaffected.')
        if E.empty:
            st.info('No districts match the current filters and minimum active months. '
                    'Adjust or reset the filters above; your selections are kept.')
        else:
            active = st.session_state['active_district']
            rows = [st.session_state['_t_order'].index(active)] if active in st.session_state['_t_order'] else []
            key = f"overview_table_{st.session_state['table_nonce']}_{hash((tuple(T['RPT Dist No']), active))}"
            columns = settings.DISPLAY_COLUMNS if st.session_state['show_all_columns'] else settings.COMPACT_COLUMNS
            st.dataframe(display_frame(T, columns), hide_index=True, column_config=table_config(),
                         on_select=lambda: on_table_select(key), selection_mode='single-row', key=key,
                         selection_default={'selection': {'rows': rows}},
                         height=min(3 + 35 * (len(T) + 1), 560))
            controls[2].download_button('Worklist CSV', export.worklist_csv(T), file_name='district_worklist.csv',
                                        mime='text/csv', width='stretch', icon=':material/download:',
                                        help='Exactly these rows in this order, unrounded, all 15 columns, with plain '
                                             'district codes. Import "RPT Dist No" as text to keep leading zeros.')
            controls[3].download_button('Metadata', export.worklist_metadata(
                meta=meta, filters=filters, resolved=resolved, min_active=min_active, top_n=top_n,
                sort_label=sort_label, counts={'U': len(universe), 'E': len(E), 'T': len(T)}, recent=recent),
                file_name='district_worklist_metadata.json', mime='application/json', width='stretch',
                icon=':material/download:', help='JSON: filters, sort, counts, source and formulas behind this worklist.')
            note, open_box, columns_box, clear_box = st.columns([2.2, 1.1, 1.2, 0.8], vertical_alignment='center')
            note.caption(f'Selected: **{names[active]}**' if active else 'Select a row to see a district\'s evidence.')
            open_box.button('Open evidence', on_click=open_evidence, disabled=active is None, key='open_evidence',
                            type='primary', width='stretch', icon=':material/arrow_forward:')
            columns_box.toggle('All columns', key='show_all_columns',
                               help='Adds Area, Active and Eligible months, Avg/mo and Mapped. Downloads always have '
                                    'all 15 columns.')
            clear_box.button('Clear', on_click=clear_active, disabled=active is None, key='clear_button',
                             type='tertiary', width='stretch', help='Clear the selected district.')

    with map_col.container(key='panel_map'):
        active = st.session_state['active_district']
        st.subheader(f'Where {names[active]} offenses are' if active else 'Where these offenses are', anchor=False)
        if active:
            render_map(d, filters, (active,), '', period,
                       f'Map focus: selected district {names[active]} (may be outside the table). Clear the '
                       'selection to return to the table districts', key='map_overview', lights=lights,
                       lights_on=False, height=600)
        elif dates_ok:
            render_map(d, filters, adapters.scope_ids(T), '', period,
                       f'Map scope: the {len(T):,} districts in the table', key='map_overview', lights=lights,
                       lights_on=False, height=600)

    score_col, quality_col = st.columns(2, gap='medium')
    with score_col.expander('How the priority score works'):
        st.markdown(
            f'Each district earns up to **{100 * FREQUENCY_WEIGHT:.0f} points for nighttime volume** and up to '
            f'**{100 * PERSISTENCE_WEIGHT:.0f} points for persistence** (how many months had any nighttime '
            'offense), both by percentile among all districts. Tied districts share a percentile, so many '
            'districts active every month split the top persistence rank. District Evidence shows the '
            'breakdown for one district.')
        if not T.empty:  # an empty selection has no rows to break down
            parts = T.apply(adapters.score_parts, axis=1, result_type='expand')
            breakdown = display_frame(T, ['Rank', 'RPT Dist No', 'Priority score']).assign(
                **{'Volume points': parts['volume'].to_numpy(), 'Persistence points': parts['persistence'].to_numpy()})
            st.dataframe(breakdown, hide_index=True, column_config=dict(
                table_config(),
                **{'Volume points': st.column_config.NumberColumn(format='%.1f', help=f'Out of {100 * FREQUENCY_WEIGHT:.0f}'),
                   'Persistence points': st.column_config.NumberColumn(format='%.1f', help=f'Out of {100 * PERSISTENCE_WEIGHT:.0f}')}))
    with quality_col.expander('Data-quality summary'):
        q = quality
        st.markdown(
            f"- Full-source audit (unfiltered): {q['processed_rows']:,} processed rows; "
            f"{q['exact_duplicates_removed']:,} exact duplicates removed; {q['repeated_offense_id_rows']:,} repeated offense IDs.\n"
            f"- {q['records_before_2025']:,} records before 2025 are kept in the data but outside metrics.\n"
            f"- {q['invalid_coordinates_total']:,} records have invalid coordinates (still counted in district metrics, not mapped).\n"
            f"- Full-source qualifying mapped coverage: {q['qualifying_mapped_percentage']:.2f}%.\n"
            f"- Mapped coverage for the eligible selected districts: {charts.percent(k['coverage'])}.\n"
            "- See Methods & Data Quality for the full audit, definitions and limitations.")

# ------------------------------------------------------------------ evidence
elif page == PAGES[1]:
    pick, pick_note = st.columns([2.2, 1], vertical_alignment='bottom')
    pick.selectbox('Reporting district', [None] + e_ids, key='evidence_select', on_change=on_evidence_change,
                   format_func=lambda v: 'Choose a district' if v is None else ranked_names[v],
                   help='Type a code, area or street to search.')
    pick_note.caption(f'{len(e_ids):,} eligible districts, including those outside the overview table. {period}.')
    active = st.session_state['active_district']
    if not e_ids:
        st.info('No eligible districts under the current filters.')
    elif active is None:
        st.info('Choose a district above, or select a row in Priority Overview and press Open evidence.')
    else:
        ev = session_memo('evidence', (signature, astuple(filters), active),
                          lambda: adapters.evidence(d, filters, active, universe))
        row = ev['row']
        st.markdown(adapters.evidence_sentence(row, period, names[active]))
        with st.container(key='kpis'):
            m = st.columns(4)
            m[0].metric('Original rank', fmt_int(row['Rank']), help=f"Area: {adapters.area_label(row['AREA NAME'])}")
            m[1].metric('Priority score', f"{row['Priority score']:.1f}", help=settings.SCORE_FORMULA)
            m[2].metric('Nighttime reported offenses', fmt_int(row['Nighttime reported offenses']),
                        help=f"Recent ({recent_text}): {fmt_int(row['Recent nighttime offenses'])}")
            m[3].metric('Active months', f"{int(row['Active months'])} of {int(row['Eligible months'])}",
                        help=f"Persistence rate {charts.percent(row['Persistence rate'])}")

        left, right = st.columns([1, 1.15], gap='medium')
        spots = None
        with left.container(key='panel_left'):
            st.subheader('Why this score', anchor=False)
            st.markdown(adapters.score_sentence(row))
            show_chart(charts.score_bar(adapters.score_parts(row)), 'No score to show.', 'chart_score_parts')
            st.subheader(f'Streetlights near these offenses (within {RADIUS_FT} ft)', anchor=False)
            if lights is None:
                st.info('Streetlight data is unavailable right now. Every other figure on this page is unaffected.')
            else:
                near = session_memo('lights', (signature, astuple(filters), active), lambda: lights_view.offense_summary(
                    adapters.mapped_records(d, filters, (active,)), lights))
                if near is None:
                    st.info('No mapped nighttime offenses in this selection, so there is nothing to measure.')
                else:
                    c = st.columns(2)
                    c[0].metric(f'No listed light within {RADIUS_FT} ft', charts.percent(near['no_light_share']),
                                help=f"{near['no_light']:,} of {near['offenses']:,} mapped nighttime offenses measured")
                    c[1].metric('Median distance to nearest light', f"{near['median_ft']:,.0f} ft")
                    st.caption('Locations are LAPD hundred-block points, so these are lights near the recorded block, '
                               'not at the exact spot. Lights are listed assets: the data does not say whether they '
                               'work or how bright they are. Not part of the priority score.')
                st.subheader('Spots to check on site', anchor=False)
                spots = session_memo('spots', (signature, astuple(filters), active), lambda: lights_view.assessment_spots(
                    adapters.mapped_records(d, filters, (active,)), lights, settings.MAP_DECIMALS))
                if spots is None or spots.empty:
                    st.info(f'No place in this district has two or more nighttime offenses without a listed streetlight '
                            f'within {RADIUS_FT} ft in this selection.')
                else:
                    st.dataframe(spots.drop(columns=['lat', 'lon']), hide_index=True, column_config={
                        'Spot': st.column_config.NumberColumn(width=50),
                        'Near': st.column_config.TextColumn(help='Most common street or intersection recorded there '
                                                                  '(block numbers removed)'),
                        'Offenses with no listed light': st.column_config.NumberColumn(
                            format='localized', help=f'Nighttime offenses in this ~100 m area with no listed '
                                                     f'streetlight within {RADIUS_FT} ft'),
                        'Months with these offenses': st.column_config.NumberColumn(format='localized'),
                        'Median feet to nearest light': st.column_config.NumberColumn(format='%.0f ft')})
                    st.caption('Places where several nighttime offenses had no listed streetlight nearby, numbered on '
                               'the map. A place to look on site, not proof that lighting is missing or that it caused '
                               'offenses. The city list covers Bureau of Street Lighting poles only, so airports, '
                               'ports, freeways and private lots can be lit but unlisted: check the premise column.')
        with right.container(key='panel_right'):
            st.subheader('Approximate mapped locations', anchor=False)
            render_map(d, filters, (active,), '', period,
                       f'Map scope: district {names[active]}; mapped coverage {charts.percent(ev["coverage"])}',
                       key='map_evidence', lights=lights, spots=spots, height=640)

        fig = charts.monthly_line(ev['monthly'], f'Monthly nighttime reported offenses, {names[active]}', period,
                                  names, partial)
        show_chart(fig, 'No monthly data for this selection.', 'chart_evidence_monthly')
        comp_left, comp_right = st.columns(2, gap='medium')
        with comp_left:
            fig = charts.composition_bar(ev['offenses'], 'NIBR Description',
                                         f"Offense composition (top {settings.TOP_CATEGORIES} of "
                                         f"{ev['offense_categories']:,} descriptions)", period)
            show_chart(fig, 'No offense categories.', 'chart_offenses')
        with comp_right:
            fig = charts.composition_bar(ev['premises'], 'Premise Desc',
                                         f"Premise composition (top {settings.TOP_CATEGORIES} of "
                                         f"{ev['premise_categories']:,} premises)", period)
            show_chart(fig, 'No premise categories.', 'chart_premises')
        st.caption(f'"{settings.OTHER_LABEL}" sums every category below the top {settings.TOP_CATEGORIES}. '
                   '"Unknown" marks records with no recorded description/premise; it is different from source '
                   'labels such as "Location Unknown". Shares are of this district\'s nighttime total.')
        with st.expander('Composition tables'):
            for name, col in [('offenses', 'NIBR Description'), ('premises', 'Premise Desc')]:
                st.dataframe(ev[name][[col, 'nighttime_offenses', 'share']].rename(
                    columns={'nighttime_offenses': 'Nighttime reported offenses', 'share': 'Share of district'}),
                    hide_index=True, column_config={'Share of district': st.column_config.NumberColumn(format='percent')})

# ------------------------------------------------------------------ comparison
elif page == PAGES[2]:
    if len(e_ids) < settings.COMPARE_MIN:
        st.info(f'Comparison needs at least {settings.COMPARE_MIN} eligible districts; the current filters leave '
                f'{len(e_ids)}. Broaden the filters or lower the minimum active months.')
    else:
        st.multiselect('Districts to compare', e_ids, key='compare_select', max_selections=settings.COMPARE_MAX,
                       format_func=lambda v: ranked_names[v], placeholder='Search and choose 2 to 5 districts',
                       help=f'From the {len(e_ids):,} eligible districts, including ones outside the overview table. '
                            f'Ranks are original. {period}.')
        chosen = st.session_state['compare_select']
        if len(chosen) < settings.COMPARE_MIN:
            hint, quick = st.columns([3, 1], vertical_alignment='center')
            hint.caption(f'Choose {settings.COMPARE_MIN} to {settings.COMPARE_MAX} districts above, or start from the '
                         'three highest-ranked eligible districts.')
            quick.button('Compare top 3', key='compare_top3', width='stretch', icon=':material/compare_arrows:',
                         on_click=lambda: st.session_state.update(compare_select=e_ids[:3]))
        else:
            result = session_memo('compare', (signature, astuple(filters), tuple(chosen)),
                                  lambda: adapters.comparison(d, filters, chosen, E))
            table = result['districts']
            st.dataframe(display_frame(table, settings.DISPLAY_COLUMNS), hide_index=True, column_config=table_config())
            if lights is not None:
                near = session_memo('compare_lights', (signature, astuple(filters), tuple(chosen)),
                                    lambda: lights_view.summary_columns(d, filters, chosen, lights,
                                                                        adapters.mapped_records))
                near['RPT Dist No'] = near['RPT Dist No'].map(lambda v: names.get(v, v))
                st.subheader(f'Streetlights near each district\'s offenses (within {RADIUS_FT} ft)', anchor=False)
                st.caption('Context only; not part of the score.')
                st.dataframe(near.rename(columns={'RPT Dist No': 'Reporting district'}), hide_index=True,
                             column_config={
                                 f'No light within {RADIUS_FT} ft': st.column_config.NumberColumn(format='percent'),
                                 'Median feet to nearest light': st.column_config.NumberColumn(format='%.0f ft')})
            panels, monthly = st.columns(2, gap='medium')
            with panels:
                show_chart(charts.comparison_panels(table, period, names), 'No comparison data.', 'chart_compare_panels')
            with monthly:
                fig = charts.monthly_line(result['monthly'], 'Monthly nighttime reported offenses, selected districts',
                                          period, names, partial)
                show_chart(fig, 'No monthly data.', 'chart_compare_monthly')

# ------------------------------------------------------------------ methods
else:
    q = quality
    lim_col, def_col = st.columns(2, gap='large')
    with lim_col:
        st.subheader('Limitations', anchor=False)
        st.markdown('\n'.join(f'- {item}' for item in settings.LIMITATIONS))
        st.subheader('How zeros are handled', anchor=False)
        st.markdown('\n'.join(f'- {rule}' for rule in settings.ZERO_RULES))
        st.caption(f'In the current selection, {zero_night:,} of {len(universe):,} ranked districts have zero '
                   'nighttime reported offenses (score 0, not listed).')
    with def_col:
        st.subheader('What reporting-district codes mean', anchor=False)
        st.markdown(settings.DISTRICT_CODE_HELP)
        st.subheader('Mapped coverage in the current selection', anchor=False)
        k = adapters.kpi_summary(E)
        st.markdown(f"{fmt_int(k['mapped'])} of {fmt_int(k['nighttime'])} nighttime reported offenses in the "
                    f"{fmt_int(k['districts'])} eligible districts have valid coordinates "
                    f"(mapped coverage {charts.percent(k['coverage'])}).")
    with st.expander('Metric definitions'):
        st.markdown(f"""
- **Qualifying nighttime record:** inside the selected dates and category filters, {settings.NIGHT_DEFINITION.lower()}
  Nonmissing reporting district and offense ID required; missing coordinates do not disqualify a record.
- **Counts** are distinct offense IDs (`UniqueNIBRNo`). Source `TotalOffenseCount`/`TotalVictimCount` are never summed.
- **Eligible months:** calendar months intersecting the selected inclusive dates (partial end months count).
  Metrics start {settings.START_DATE} and end at the latest valid occurrence date in the full file ({meta['data_through']}).
- **Active months:** eligible months with at least one nighttime reported offense. **Persistence rate** = active / eligible.
- **Average monthly nighttime offenses** = nighttime count / eligible months.
- **Recent nighttime offenses:** latest up to three *complete* calendar months in the selected period (currently {recent_text}).
- **{settings.SCORE_FORMULA}.** {settings.PERCENTILE_METHOD}. The scoring universe is every district present after
  non-district filters, including districts with only daytime records.
- **Rank:** score, nighttime count, persistence (all descending), then numeric district ascending, then district text.
- **Which districts each part uses:** ranks and scores use all districts after non-district filters. Totals and the
  evidence and comparison choices use the eligible districts: those that also pass the district selection and minimum
  active months. The table, map and downloads use the top rows of those, in your sort order. Selections, limits and
  sorting never change scores or ranks.
- **Coordinates:** {settings.COORDINATE_RULE}
- No population-adjusted rates and no spatial measure enter any metric.
""")
    with st.expander('Full-source audit (unfiltered, from the quality report)'):
        st.caption('Flags overlap (for example, a pre-2025 record may also have invalid coordinates); they are not '
                   'disjoint removals and must not be summed. Only exact duplicate rows were removed during cleaning.')
        audit = [
            ('Raw rows / processed rows', f"{q['raw_rows']:,} / {q['processed_rows']:,}"),
            ('Exact duplicate rows found / removed', f"{q['exact_duplicates_found']:,} / {q['exact_duplicates_removed']:,}"),
            ('Repeated offense-ID rows (retained, flagged)', fmt_int(q['repeated_offense_id_rows'])),
            ('Rows in multi-offense cases (repeated CaseNo, retained)', fmt_int(q['repeated_case_rows_retained'])),
            ('Missing offense IDs', fmt_int(q['missing_offense_ids'])),
            ('Invalid or missing occurrence dates', fmt_int(q['invalid_or_missing_dates'])),
            ('Records before 2025 (kept, outside metrics)', fmt_int(q['records_before_2025'])),
            ('Invalid or missing occurrence times', fmt_int(q['invalid_or_missing_times'])),
            ('Recorded midnight (0000) values, full history', fmt_int(q['midnight_codes'])),
            ('Missing reporting districts', fmt_int(q['missing_reporting_districts'])),
            ('Missing / nonnumeric coordinates', f"{q['missing_coordinates']:,} / {q['nonnumeric_coordinates']:,}"),
            ('Zero / nonzero out-of-box coordinates', f"{q['zero_coordinates']:,} / {q['out_of_area_nonzero_coordinates']:,}"),
            ('Invalid coordinates, total (union)', fmt_int(q['invalid_coordinates_total'])),
            ('Qualifying nighttime records, 2025 onward', fmt_int(q['qualifying_nighttime_records'])),
            ('Qualifying mapped nighttime records', fmt_int(q['qualifying_mapped_nighttime_records'])),
            ('Full-source qualifying mapped coverage', f"{q['qualifying_mapped_percentage']:.2f}%"),
        ]
        st.table(pd.DataFrame(audit, columns=['Full-source measure', 'Count']).set_index('Full-source measure'))
        st.markdown('**Midnight treatment:** `0000` is valid midnight, included in nighttime metrics and flagged '
                    'separately. Invalid or missing times stay in quality totals but never enter nighttime metrics; '
                    'hours are never derived from the date field.')
    with st.expander('Data source and file details'):
        st.table(pd.DataFrame([
            ('Approved source file', q['source']['filename']),
            ('Source SHA-256', q['source']['sha256']),
            ('Processed file', meta['processed_file']),
            ('Processed file SHA-256', meta['processed_sha256']),
            ('Processed file size', f"{meta['processed_bytes']:,} bytes"),
            ('Loaded rows / columns', f"{meta['rows']:,} / {meta['columns']}"),
            ('Full date range in file', f"{meta['full_min_date']} to {meta['full_max_date']}"),
            ('Available analysis range', f"{meta['analysis_start']} to {meta['data_through']}"),
            ('App version / code revision', f"{meta['app_version']} / {meta['code_revision']}"),
            ('Last successful load (UTC)', meta['loaded_at_utc']),
            ('Quality report / dictionary', f"{meta['quality_file']} / {meta['dictionary_file']}"),
        ], columns=['Item', 'Value']).set_index('Item'))

    with st.expander('Schema and derived-field checks run at load'):
        st.caption('Every column and type matched reports/phase2/data_dictionary.csv; rows violating each invariant:')
        st.table(pd.DataFrame(list(meta['invariant_checks'].items()), columns=['Check', 'Violating rows']).set_index('Check'))
    with st.expander('Streetlight data and method'):
        if lights is None:
            st.markdown('Streetlight files could not be loaded, so no streetlight figures are shown. Every other '
                        'result is unaffected.')
        else:
            lq = lights.quality
            st.markdown(
                f'- **Source:** {lights_view.source_line(lights)}, Bureau of Street Lighting, public domain (CC0).\n'
                f"- **Checks:** every SLID is unique and every point parses; {lq['dropped_bad_geometry']:,} bad "
                f"geometries and {lq['dropped_outside_box']:,} points outside the coordinate box were dropped.\n"
                '- **Power:** ' + ', '.join(f'{k} {v:,}' for k, v in lights_view.power_counts(lq['status_counts']).items())
                + '. Only the city code "Energized" says a light is powered; the other codes ('
                + ', '.join(f'{k} {v:,}' for k, v in lq['status_counts'].items() if k != lights_view.POWERED_STATUS)
                + ') are undefined in the source and say nothing about power, so they show as Unknown. Even '
                '"Energized" is a record, not a live outage check. All listed lights are included.\n'
                f'- **Measures:** for each offense with valid coordinates, the distance to the nearest listed light and '
                f'the number of lights within {RADIUS_FT} ft (inclusive). District figures summarize the selected '
                'mapped nighttime offenses.\n'
                f"- **Distance method:** {lq['distance_method']}. An independent great-circle check agreed within "
                '0.2 ft (tests/test_streetlights.py).\n'
                '- **Limits:** offense points are hundred-block locations, so distances describe the recorded block. '
                'These measures never enter the priority score or ranks.\n'
                f'- **Spots to check:** in District Evidence, the map cells (about 100 m) with at least two selected '
                f'nighttime offenses that had no listed light within {RADIUS_FT} ft, up to five, ordered by that count '
                'and then by months. Labels are the most common street or intersection without block numbers. The '
                'city list covers Bureau of Street Lighting poles only, so airports, ports, freeways and private lots '
                'can be lit but unlisted (for example LAX in district 1494).')
    st.caption(settings.WARNING_TEXT)
