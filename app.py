"""Community Safety Resource Planner: Streetlight Assessment (final team project).

Run from the repository root:
    .venv\\Scripts\\python.exe -m streamlit run app.py

UI and session state only. Metrics come from ``src.analysis`` through the
presentation adapters in ``src.dashboard``.
"""
import logging
from dataclasses import astuple
from pathlib import Path

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from src.analysis import Filters, eligible_months, selected_interval
from src.config import FREQUENCY_WEIGHT, PERSISTENCE_WEIGHT
from src.dashboard import adapters, charts, city3d, export, filtering, mapping, settings, style
from src.dashboard import outages as outages_view
from src.dashboard import streetlights as lights_view
from src.dashboard.loading import file_signature, launch_signature, load_bundle
from src.streetlights import LIGHTS, PROXIMITY, QUALITY as LIGHTS_QUALITY, RADIUS_FT
from src.dashboard.validation import DataError

log = logging.getLogger('dashboard')
st.set_page_config(page_title='Streetlight Assessment Planner', layout='wide',
                   page_icon=str(Path(__file__).resolve().parent / 'assets' / 'favicon.png'))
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


@st.cache_resource(show_spinner=False, max_entries=2)
def cached_outages(signature):
    """Open 311 streetlight outage reports near offenses, or None (optional context; never blocks the app)."""
    return outages_view.load()


def outages_signature():
    try:
        return tuple(file_signature(p) for p in outages_view.signature_paths())
    except (DataError, OSError):
        return None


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
    period = filtering.default_period(bounds)  # last 12 complete months; any range back to 2025 can be chosen
    values = {'start': period[0] if period else None, 'end': period[1] if period else None,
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
    st.session_state.pop('compare_seeded', None)


def set_active(district):
    st.session_state['active_district'] = district
    st.session_state['evidence_select'] = district


def clear_active():
    set_active(None)
    st.session_state['table_nonce'] += 1


def on_evidence_change():
    st.session_state['active_district'] = st.session_state['evidence_select']


def on_table_select(key):
    selection = st.session_state[key].selection
    rows = [cell[0] for cell in selection.get('cells', [])] or list(selection.get('rows', []))
    order = st.session_state.get('_t_order', [])
    set_active(order[rows[0]] if rows and rows[0] < len(order) else None)


# ------------------------------------------------------------------ helpers
def fmt_int(v):
    return f'{int(v):,}'


def table_config():
    return {
        'Rank': st.column_config.NumberColumn('Rank', format='localized', width=44, help='Rank among all districts after the date, area, offense and premise filters.'),
        'RPT Dist No': st.column_config.TextColumn('Reporting district', width=266),
        'AREA NAME': st.column_config.TextColumn('Area', width=88),
        'Priority score': st.column_config.NumberColumn('Score', format='%.2f', width=54, help='Out of 100: up to 60 points for volume (how many nighttime offenses) and 40 for regularity (how many months had any).'),
        'Nighttime reported offenses': st.column_config.NumberColumn('Nighttime', format='localized', width=72, help='Nighttime reported offenses'),
        'Active months': st.column_config.NumberColumn('Months', format='localized', width=56, help='Months in the period with at least one nighttime reported offense.'),
        'Eligible months': st.column_config.NumberColumn('Of months', format='localized', width=72, help='Calendar months in the selected period.'),
        'Persistence rate': st.column_config.NumberColumn('% months', format='percent', width=72, help='% of months with offenses: Months divided by months in the period.'),
        'Average monthly nighttime offenses': st.column_config.NumberColumn('Avg/mo', format='%.2f', width=64, help='Average monthly nighttime offenses'),
        'Recent nighttime offenses': st.column_config.NumberColumn('Recent', format='localized', width=60, help='Nighttime offenses in the latest three complete months of the period.'),
        'Valid mapped nighttime offenses': st.column_config.NumberColumn('Mapped', format='localized', width=64, help='Valid mapped nighttime offenses'),
        lights_view.NO_LIGHT_COLUMN: st.column_config.NumberColumn(
            'No listed light', format='localized', width=96,
            help=f'Mapped nighttime offenses with no listed streetlight within {RADIUS_FT} ft (city STLIGHT list). '
                 'Context only: not part of the score, and not proof that a place is unlit.'),
        outages_view.OUTAGE_COLUMN: st.column_config.NumberColumn(
            'Open outage', format='localized', width=92,
            help=f'Mapped nighttime offenses with at least one open MyLA311 streetlight repair request within '
                 f'{RADIUS_FT} ft. "Open" is the status when the 311 data was downloaded, not at the time of the '
                 'offense. Context only: not part of the score.'),
        'Trend': st.column_config.LineChartColumn('Trend', width=48, y_min=0,
                                                 help='Nighttime reported offenses per month in the period; the '
                                                      'last month may be partial.'),
        'Frequency percentile': st.column_config.NumberColumn(format='%.4f'),
        'Persistence percentile': st.column_config.NumberColumn(format='%.4f'),
    }


def show_chart(fig, empty_message, key, toolbar=True):
    if fig is None:
        st.info(empty_message)
    else:
        st.plotly_chart(fig, config={'displaylogo': False, 'displayModeBar': toolbar}, key=key)


def display_frame(frame, columns):
    """On-screen copy only: the frames behind downloads keep plain district codes."""
    out = frame[columns].copy()
    out['RPT Dist No'] = out['RPT Dist No'].map(adapters.district_names(frame, streets=streets))
    if 'AREA NAME' in out:
        out['AREA NAME'] = out['AREA NAME'].map(adapters.area_label)
    return out


def render_map(d, filters, ids, title, period, scope_label, key, lights=None, spots=None, lights_on=True, zoom_out=0.0,
               height=480):
    """Map is isolated: any failure leaves metrics/tables/export usable.

    Layers are controlled from the map's own legend: click an item to hide or show it, double-click
    to show only that layer. ``lights_on`` sets whether the two streetlight layers start visible.
    """
    try:
        memo_key = (signature, astuple(filters), tuple(ids))
        cells = session_memo('cells', memo_key, lambda: mapping.generalize(adapters.mapped_records(d, filters, ids)))
        if cells.empty:
            st.info('No valid mapped nighttime offenses in this scope. Metrics and tables above remain available.')
            return
        shown, reduced = mapping.render_cells(cells)
        nearby, light_note = None, ''
        if lights is not None:
            nearby = lights_view.lights_near_offenses(lights, shown, settings.MAP_DECIMALS)
            capped = len(nearby) >= lights_view.MAX_MAP_LIGHTS
            power = nearby['STATUS'].map(lights_view.power_label)
            light_note = (f" Streetlights within ~200 m: {int(power.ne('Unknown').sum()):,} powered (city record, "
                          f"not an outage check), {int(power.eq('Unknown').sum()):,} power unknown"
                          + (' (capped, busiest areas first)' if capped else '') + '; source: City of LA STLIGHT.')
        open_reports = outages_view.reports_near_offenses(outages, shown, settings.MAP_DECIMALS)
        if open_reports is not None:
            capped = len(open_reports) >= outages_view.MAX_MAP_REPORTS
            light_note += (f' Open 311 streetlight repair requests within ~200 m: {len(open_reports):,}'
                           + (' (capped, busiest areas first)' if capped else '') + '.')
        fig = mapping.map_figure(shown, title, period, lights=nearby, spots=spots, lights_visible=lights_on,
                                 ui_key=f'{key}:{abs(hash(tuple(ids)))}', height=height, outages=open_reports, zoom_out=zoom_out)
        st.plotly_chart(fig, config={'displaylogo': False}, key=key)
        outside = mapping.view(shown)['outside']
        # One line on screen; the detail sits in the (?) tooltip.
        st.caption(f'{scope_label}: {int(cells["offenses"].sum()):,} mapped offenses. Click the legend to show or '
                   'hide layers.',
                   help=f'{len(cells):,} cells of about 100 m (approximate locations, not lighting conditions).'
                        + (f' Showing the {len(shown):,} busiest cells; counts are unaffected.' if reduced else '')
                        + (f' {outside:,} offenses plot outside the opening view; zoom out to see them.'
                           if outside else '')
                        + light_note)
    except Exception:  # noqa: BLE001
        log.exception('map rendering failed')
        st.warning('The map could not be rendered. Metrics, charts and export are unaffected.')


def render_city(d, filters, ids, period):
    """Full-width map of every eligible district, 2D (Plotly) or 3D (deck.gl); isolated like render_map."""
    if not ids:
        st.info('No districts to map under the current filters.')
        return
    try:
        def build():
            records = adapters.mapped_records(d, filters, ids)
            areas = mapping.area_labels(records)
            return (mapping.generalize(records), mapping.monthly_cells(records),
                    areas.assign(area=areas['area'].map(adapters.area_label)))
        cells, monthly, areas = session_memo('city', (signature, astuple(filters), tuple(ids)), build)
        view = st.segmented_control('Map view', ['2D', '3D'], default='2D', key='city_view',
                                    label_visibility='collapsed')
        if cells.empty:
            st.info('No valid mapped nighttime offenses in this scope.')
        elif view == '3D':
            components.html(city3d.page(monthly, period, areas), height=640)
        else:
            st.plotly_chart(mapping.city_figure(mapping.render_cells(cells)[0], period),
                            config={'displaylogo': False, 'scrollZoom': True}, key='map_city')
    except Exception:  # noqa: BLE001
        log.exception('city map rendering failed')
        st.warning('The city map could not be rendered. Metrics, tables and export are unaffected.')


# ------------------------------------------------------------------ header + load
style.wordmark(settings.APP_EYEBROW, settings.APP_HEADLINE)
hero, city = st.container(key='hero'), st.container(key='city')
with hero:
    style.header(settings.HERO_QUESTION, settings.PURPOSE)
with st.container(key='notes'):
    style.notes(settings.WARNING_TEXT, settings.STREETLIGHT_TEXT)

try:
    signature = launch_signature()
    # Runs every time so the page layout never shifts; it only appears during a slow first load.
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
outages = cached_outages(outages_signature())
bounds = filtering.date_bounds(meta['full_max_date'])
st.session_state['_bounds'] = bounds
init_state(bounds)

data_through = pd.Timestamp(meta['data_through']) if meta['data_through'] else None
style.facts(([('Data available through', adapters.fmt_date(data_through))] if data_through else [])
            + [('Nighttime is', '18:00 to 05:59, midnight included')])

# ------------------------------------------------------------------ sidebar filters
sb = st.sidebar
sb.header('Filters')
sb.button('Reset all to defaults', on_click=reset_all, width='stretch', key='reset_button')
sb.subheader('Dates')
dates_ok = bounds is not None
if not dates_ok:
    sb.error('Data error: no valid occurrence dates in the data. Date-dependent controls are disabled.')
start = sb.date_input('Start date (inclusive)', key='start', min_value=bounds[0] if bounds else None,
                      max_value=bounds[1] if bounds else None, disabled=not dates_ok, format='YYYY-MM-DD')
end = sb.date_input('End date (inclusive)', key='end', min_value=bounds[0] if bounds else None,
                    max_value=bounds[1] if bounds else None, disabled=not dates_ok, format='YYYY-MM-DD')
errors = filtering.date_errors(start, end, bounds)
for e in errors:
    sb.error(e)
dates_ok = not errors

options = cached_options(signature)
streets = cached_streets(signature)
categories = {}


def category_widget(container, attr, column, label, choices, names=None, help=None):
    """All and none stay distinct: untick All to choose values; choosing nothing means no records."""
    with container:
        all_on = st.checkbox(f'All {label.lower()}', key=f'all_{attr}', help=help or
                             'All includes records whose category is missing. Untick to choose specific values.')
        if not all_on:
            st.multiselect(label, choices, key=f'sel_{attr}', placeholder='Choose values',
                           format_func=(lambda v: names.get(v, v)) if names else str)
            if not st.session_state[f'sel_{attr}']:
                st.caption(f'No {label.lower()} selected: results are empty until you choose values or tick All.')
    categories[attr] = (all_on, st.session_state[f'sel_{attr}'])


sb.subheader('Location')
area_box, district_box = sb.container(), sb.container()
category_widget(area_box, 'areas', 'AREA NAME', 'Areas', options['AREA NAME'])
more_filters = sb.expander('Offense and premise filters')
for attr, column, label in NON_DISTRICT[1:]:
    category_widget(more_filters.container(), attr, column, label, options[column])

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

sb.subheader('Minimum months')
clamped = adapters.clamp_min_active(st.session_state['min_active'], month_count)
if clamped is not None:
    st.session_state['min_active'] = clamped
    sb.number_input('Show districts with offenses in at least this many months', min_value=1, max_value=month_count, step=1, key='min_active',
                    help='Hide districts active in fewer months. This never changes scores or ranks.')
else:
    sb.number_input('Show districts with offenses in at least this many months', value=1, disabled=True, key='_min_active_disabled')
    sb.caption('Disabled: the selected dates contain no months.')
min_active = clamped or 1

# ------------------------------------------------------------------ scopes
E = adapters.eligible_scope(universe, filters.districts, min_active) if dates_ok else universe.iloc[:0]
# Streetlight context per district, for the table's "No listed light" column and sort; never enters the score.
def _lights_scope():
    mapped = adapters.mapped_records(d, filters, tuple(E['RPT Dist No']))
    return lights_view.no_light_counts(mapped, lights), lights_view.offense_summary(mapped, lights)


no_light, city_lights = (session_memo('no_light', (signature, astuple(filters), tuple(E['RPT Dist No'])),
                                      _lights_scope) if len(E) else (None, None))
E = E.assign(**{lights_view.NO_LIGHT_COLUMN: E['RPT Dist No'].astype(str).map(no_light) if no_light is not None
                and not no_light.empty else float('nan')})
# Open 311 outage reports near each district's offenses: display and sort only, never in the score.
near_outage = (session_memo('near_outage', (signature, astuple(filters), tuple(E['RPT Dist No'])),
                            lambda: outages_view.near_counts(adapters.mapped_records(d, filters, tuple(E['RPT Dist No'])),
                                                             outages)) if len(E) else None)
E = E.assign(**{outages_view.OUTAGE_COLUMN: E['RPT Dist No'].astype(str).map(near_outage).fillna(0).astype('int64')
                if near_outage is not None and not near_outage.empty else float('nan')})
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
if not st.session_state.get('compare_seeded') and len(e_ids) >= settings.COMPARE_MIN:
    # Compare opens on the top three once; after that the reader's choice, even an empty one, stands.
    st.session_state['compare_select'] = e_ids[:3]
    st.session_state['compare_seeded'] = True
recent = adapters.recent_for(d, filters) if dates_ok else (None, None)
recent_text = adapters.recent_label(*recent)
period = adapters.period_label(*interval) if dates_ok else 'No valid period'
resolved = filtering.resolved_dates(d, filters) if dates_ok else (None, None)

for notice in st.session_state['notices']:
    st.toast(notice)
st.session_state['notices'] = []

k = adapters.kpi_summary(E)
with hero:
    h1, h3, h4 = st.columns(3, gap='medium')
    h1.metric('Nighttime reported offenses', fmt_int(k['nighttime']))
    head = adapters.headline(E, st.session_state['top_n'])
    h3.metric(f'Offenses with no listed light within {RADIUS_FT} ft',
              charts.percent(city_lights['no_light_share']) if city_lights else 'N/A',
              help='Share of mapped nighttime offenses with no streetlight on the city list within '
                   f'{RADIUS_FT} ft. The list says where lights are, not whether they work. Not part of the score.'
                   + ('' if city_lights else ' Streetlight data is unavailable.'))
    h4.metric(f"Districts with offenses every month, of {k['districts']:,}", fmt_int(head['every_month']),
              help='So many districts have offenses every month that regularity barely separates the busiest '
                   'ones; volume decides most of the order.')
    # Say why the view can end before the newest data: the default leaves out the partial last month.
    newer = (f' (data runs to {adapters.fmt_date(data_through)}; set the end date to include the partial month)'
             if dates_ok and data_through is not None and pd.Timestamp(interval[1]) < data_through.normalize() else '')
    st.caption(f"{period}{newer}. Totals cover the {len(E):,} districts that match your filters; "
               f"{charts.percent(k['coverage'])} of their offenses are mapped.",
               help=f'{settings.ELIGIBLE_HELP} Districts need offenses in at least {min_active} month(s). The '
                    "table's Show setting doesn't change the totals.")
with city:
    style.city_head('Where the nighttime reports fall',
                    'Every district that matches your filters. In 2D each point is an area about 100 m across: zoom in to see where '
                    'reports fall, zoom out to see where they gather. In 3D each column is about 1 km: drag, tilt '
                    'and hover it. Not measured lighting conditions.')
    if dates_ok:
        render_city(d, filters, e_ids, period)

tabs = st.tabs(['Priority Overview', 'District Evidence', 'Compare Districts', 'Methods and Data Quality'], key='main_tabs')
partial = adapters.partial_months(*interval) if dates_ok else []

# ------------------------------------------------------------------ overview
with tabs[0]:
    if not dates_ok:
        st.error('Choose a valid date range in the sidebar to see results. Filters are kept as entered.')

    top_n = st.session_state['top_n']
    T = adapters.overview_rows(E, top_n, st.session_state['sort'])
    st.session_state['_t_order'] = list(T['RPT Dist No'])
    table_col, map_col = st.columns([11, 6], gap='medium')

    with table_col:
        shown = 'all' if top_n == 'All' else f'top {top_n}'
        st.subheader('Ranked reporting districts')
        zero_note = (f' {zero_night:,} district(s) with zero nighttime offenses score 0 and are not listed; see "How '
                     'zeros are handled" in Methods and Data Quality.' if zero_night else '')
        st.caption(f'Showing {shown} of {len(E):,} districts that match your filters. Score out of 100: up to '
                   f'{100 * FREQUENCY_WEIGHT:.0f} points for volume (how many nighttime offenses), up to '
                   f'{100 * PERSISTENCE_WEIGHT:.0f} for regularity (how many months had any). Scores a point or less '
                   'apart are close to tied. Click a district to select it.',
                   help=f'Rank compares all {len(universe):,} districts after the date, area, offense and premise '
                        f'filters. Recent period: {recent_text}. {settings.DISTRICT_CODE_SHORT}{zero_note}')
        controls = st.columns([2, 1], vertical_alignment='bottom')
        sort_label = controls[0].selectbox('Sort table by', list(settings.SORT_OPTIONS), key='sort',
                                           help='Reorders the shown rows only; membership, scores and ranks are unchanged.')
        controls[1].selectbox('Show', settings.TOP_N_OPTIONS, key='top_n',
                              format_func=lambda v: 'All' if v == 'All' else f'Top {v}',
                              help='Limits the table, map and downloads. Totals above are unaffected.')
        if E.empty:
            st.info('No districts match the current filters and minimum months. '
                    'Adjust or reset the filters in the sidebar; your selections are kept.')
        else:
            active = st.session_state['active_district']
            rows = [st.session_state['_t_order'].index(active)] if active in st.session_state['_t_order'] else []
            key = f"overview_table_{st.session_state['table_nonce']}_{hash((tuple(T['RPT Dist No']), active))}"
            columns = settings.DISPLAY_COLUMNS if st.session_state['show_all_columns'] else settings.COMPACT_COLUMNS
            # Click any cell to pick that district: no checkbox column, one district at a time.
            trend = session_memo('trend', (signature, astuple(filters), tuple(T['RPT Dist No'])),
                                 lambda: adapters.worklist_monthly(d, filters, list(T['RPT Dist No'])))
            series = {code: list(g.sort_values('offense_month')['nighttime_offenses'])
                      for code, g in trend.groupby('RPT Dist No')}
            shown_frame = display_frame(T, columns)
            shown_frame.insert(shown_frame.columns.get_loc('Nighttime reported offenses') + 1, 'Trend',
                               [series.get(code, []) for code in T['RPT Dist No']])
            shown_frame[lights_view.NO_LIGHT_COLUMN] = T[lights_view.NO_LIGHT_COLUMN].to_numpy()
            shown_frame[outages_view.OUTAGE_COLUMN] = T[outages_view.OUTAGE_COLUMN].to_numpy()
            st.dataframe(shown_frame, hide_index=True, column_config=table_config(),
                         on_select=lambda: on_table_select(key), selection_mode='single-cell', key=key,
                         selection_default={'selection': {'cells': [(r, 'RPT Dist No') for r in rows]}})
            key_lines = []
            if lights is not None:
                key_lines += [f'**No listed light:** no streetlight on the city list within {RADIUS_FT} ft.',
                              '**Power unknown** (grey on the map): a light is listed, but its power is not recorded.']
            if outages is not None:
                key_lines.append(f'**Open outage:** within {RADIUS_FT} ft of an open 311 repair request (as of '
                                 f'{adapters.fmt_date(outages_view.as_of(outages))}); only where people reported one.')
            if lights is not None and '1494' in set(T['RPT Dist No']):
                key_lines.append('**LAX (1494)** runs its own lighting, which is not on the city list.')
            if key_lines:
                st.caption('\n'.join(f'- {line}' for line in key_lines))
            if settings.SORT_OPTIONS[sort_label][0] == lights_view.NO_LIGHT_COLUMN:
                st.caption('Sorted by offenses with no listed streetlight nearby. The city list covers Bureau of '
                           'Street Lighting poles only: airports, ports, freeways and private lots can be lit but '
                           'unlisted, so check the premise mix in District Evidence before reading a gap as dark.'
                           + ('' if lights is not None else ' Streetlight data could not be loaded, so this '
                              'column is blank and the order falls back to rank.'))
            actions = st.columns([1.3, 1, 1, 1], vertical_alignment='center')
            actions[2].download_button('Worklist CSV', export.worklist_csv(T), file_name='district_worklist.csv',
                                        mime='text/csv', width='stretch',
                                        help='Exactly these rows in this order, unrounded, all 15 columns, with plain '
                                             'district codes. Import "RPT Dist No" as text to keep leading zeros.')
            actions[3].download_button('Metadata JSON', export.worklist_metadata(
                meta=meta, filters=filters, resolved=resolved, min_active=min_active, top_n=top_n,
                sort_label=sort_label, counts={'U': len(universe), 'E': len(E), 'T': len(T)}, recent=recent),
                file_name='district_worklist_metadata.json', mime='application/json', width='stretch',
                help='Filters, sort, counts, source and formulas behind this worklist.')
            st.caption(f'Selected: **{names[active]}**. The map now focuses on it; open District Evidence for '
                       'details.' if active else 'No district selected.')
            columns_box, clear_box = actions[0], actions[1]
            columns_box.toggle('All columns', key='show_all_columns',
                               help='Adds Area, Months, Of months, % months, Avg/mo, Recent and Mapped. Downloads always '
                                    'have all 15 columns.')
            clear_box.button('Clear', on_click=clear_active, disabled=active is None, key='clear_button',
                             width='stretch')

    with map_col:
        active = st.session_state['active_district']
        st.subheader(f'Where offenses are in {names[active]}' if active else 'Where offenses are in the listed districts')
        if active:
            render_map(d, filters, (active,), '', period,
                       'Selected district (clear the selection to see the table districts)', key='map_overview',
                       lights=lights, height=560)
        elif dates_ok:
            render_map(d, filters, adapters.scope_ids(T), '',
                       period, f'The {len(T):,} districts in the table', key='map_overview',
                       lights=lights, height=560, zoom_out=0.6)

    with st.expander('How the priority score works'):
        st.markdown(
            f'Each district earns up to **{100 * FREQUENCY_WEIGHT:.0f} points for volume** (how many nighttime '
            f'offenses were reported) and up to **{100 * PERSISTENCE_WEIGHT:.0f} points for regularity** (how many '
            'months had any). Points come from rank among all districts: the busiest district gets all 60 volume '
            'points. Many districts had offenses every month and tie on regularity, so a perfect record earns about '
            '28 of the 40. Among the busiest districts, volume decides most of the order. District Evidence shows '
            'the breakdown for one district.\n\n'
            '**Why streetlights are not in the score:** most listed lights (the grey dots) have no recorded power '
            'status, so status cannot separate districts. The on-site assessment is what checks it. Open outage '
            'reports, where people said a light is out, are in the table to sort by.')
        if not T.empty:
            parts = T.apply(adapters.score_parts, axis=1, result_type='expand')
            breakdown = display_frame(T, ['Rank', 'RPT Dist No', 'Priority score']).assign(
                **{'Volume points': parts['volume'].to_numpy(), 'Regularity points': parts['persistence'].to_numpy()})
            st.dataframe(breakdown, hide_index=True, column_config=dict(
                table_config(),
                **{'Volume points': st.column_config.NumberColumn(format='%.2f', help=f'Out of {100 * FREQUENCY_WEIGHT:.0f}'),
                   'Regularity points': st.column_config.NumberColumn(format='%.2f', help=f'Out of {100 * PERSISTENCE_WEIGHT:.0f}')}))

# ------------------------------------------------------------------ evidence
with tabs[1]:
    st.subheader('Is this district\'s pattern recurring or concentrated?')
    st.caption(f'Choose from all {len(e_ids):,} districts that match your filters, including ones outside the '
               f'overview table. Period: {period}.')
    # With nothing picked, the tab opens on the top-ranked district instead of an empty page.
    top_pick = e_ids[0] if e_ids else None
    st.selectbox('Reporting district', [None] + e_ids, key='evidence_select', on_change=on_evidence_change,
                 format_func=lambda v: 'Choose a district' if v is None else ranked_names[v],
                 placeholder=(f'Showing the top-ranked district, {ranked_names[top_pick]}. Choose another'
                              if top_pick else 'Choose a district'))
    active = st.session_state['active_district'] or top_pick
    if not e_ids:
        st.info('No districts match the current filters.')
    else:
        ev = session_memo('evidence', (signature, astuple(filters), active),
                          lambda: adapters.evidence(d, filters, active, universe))
        row = ev['row']
        st.markdown(adapters.evidence_sentence(row, period, names[active]))
        m = st.columns(4)
        m[0].metric('Rank', fmt_int(row['Rank']), help=f"Area: {adapters.area_label(row['AREA NAME'])}")
        m[1].metric('Priority score', f"{row['Priority score']:.2f}",
                    help='Out of 100: volume (up to 60) plus regularity (up to 40). Breakdown below.')
        m[2].metric('Nighttime reported offenses', fmt_int(row['Nighttime reported offenses']),
                    help=f"Recent ({recent_text}): {fmt_int(row['Recent nighttime offenses'])}")
        m[3].metric('Months with offenses', f"{int(row['Active months'])} of {int(row['Eligible months'])}",
                    help='Months in the period with at least one nighttime reported offense.')

        left, right = st.columns([1, 1.15], gap='medium')
        spots = None
        with left:
            st.markdown('**Why this score**')
            st.markdown(adapters.score_sentence(row))
            show_chart(charts.score_bar(adapters.score_parts(row)), 'No score to show.', 'chart_score_parts',
                       toolbar=False)  # a single bar needs no zoom tools; the toolbar caused a scrollbar
            st.markdown(f'**Streetlights near these offenses** (within {RADIUS_FT} ft of the recorded location)')
            if lights is None:
                st.info('Streetlight data is unavailable right now. Every other figure on this page is unaffected.')
            else:
                near = session_memo('lights', (signature, astuple(filters), active), lambda: lights_view.offense_summary(
                    adapters.mapped_records(d, filters, (active,)), lights))
                if near is None:
                    st.info('No mapped nighttime offenses in this selection, so there is nothing to measure.')
                else:
                    outage = session_memo('outage', (signature, astuple(filters), active),
                                          lambda: outages_view.offense_summary(
                                              adapters.mapped_records(d, filters, (active,)), outages))
                    c = st.columns(3)
                    # Short labels so they fit on one line in a third of the page; 150 ft is in the heading above.
                    c[0].metric('No listed light', charts.percent(near['no_light_share']),
                                help=f"{near['no_light']:,} of {near['offenses']:,} mapped nighttime offenses have no "
                                     f'listed streetlight within {RADIUS_FT} ft.')
                    c[1].metric('Open outage',
                                charts.percent(outage['share']) if outage else 'N/A',
                                help=(f"{outage['near']:,} of {outage['offenses']:,} mapped nighttime offenses are "
                                      'within 150 ft of an open 311 streetlight repair request.' if outage
                                      else '311 outage data is unavailable.'))
                    c[2].metric('Typical distance', f"{near['median_ft']:,.0f} ft",
                                help='Typical distance to the nearest listed light (median: half of the offenses are '
                                     'closer than this).')
                    st.caption('Distances are from the recorded hundred block. Listed lights may or may not work. '
                               'Not part of the score.')
                spots = session_memo('spots', (signature, astuple(filters), active), lambda: lights_view.assessment_spots(
                    adapters.mapped_records(d, filters, (active,)), lights, settings.MAP_DECIMALS))
        with right:
            st.markdown('**Approximate mapped locations for this district**')
            render_map(d, filters, (active,), '', period,
                       f'This district ({charts.percent(ev["coverage"])} of offenses mapped)',
                       key='map_evidence', lights=lights, spots=spots, height=560)
            if spots is not None and not spots.empty:
                st.caption(f'**Numbered orange circles** are spots to check: small areas (about 100 m) where 2 or '
                           f'more nighttime offenses had no listed streetlight within {RADIUS_FT} ft. Details in '
                           '**Spots to check on site** below.')

        if lights is not None:
            st.markdown('**Spots to check on site**')
            st.caption(f'Up to 5 small areas (about 100 m) in this district where 2 or more nighttime offenses had '
                       f'no listed streetlight within {RADIUS_FT} ft, most such offenses first. The numbers match '
                       'the orange circles on the map.')
            if spots is None or spots.empty:
                st.info(f'No place in this district has two or more nighttime offenses without a listed streetlight '
                        f'within {RADIUS_FT} ft in this selection.')
            else:
                st.dataframe(spots.drop(columns=['lat', 'lon']), hide_index=True, column_config={
                    'Spot': st.column_config.NumberColumn(width=50),
                    'Near': st.column_config.TextColumn(help='Most common street or intersection recorded there '
                                                              '(block numbers removed)'),
                    'Offenses with no listed light': st.column_config.NumberColumn(
                        format='localized', help=f'Nighttime offenses in this ~100 m area with no listed streetlight '
                                                 f'within {RADIUS_FT} ft'),
                    'Months with these offenses': st.column_config.NumberColumn(format='localized'),
                    'Median feet to nearest light': st.column_config.NumberColumn(
                        'Typical distance to light', format='%.0f ft', help='Median distance to the nearest listed light')})
                st.caption('Worth a look on site, not proof that lights are missing. Airports, ports, freeways and '
                           'private lots can be lit but unlisted, so check the premise column.',
                           help='Offenses recorded far outside the district (likely location errors in the LAPD data) '
                                'are left out of spots.')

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
with tabs[2]:
    st.subheader('How do selected districts compare on the same evidence?')
    st.caption(f'Choose {settings.COMPARE_MIN} to {settings.COMPARE_MAX} of the {len(e_ids):,} districts that match '
               f'your filters, including ones outside the overview table. Ranks match the Overview. Period: {period}.')
    if len(e_ids) < settings.COMPARE_MIN:
        st.info(f'Comparison needs at least {settings.COMPARE_MIN} districts; the current filters leave '
                f'{len(e_ids)}. Broaden the filters or lower the minimum months.')
    else:
        st.multiselect('Districts to compare', e_ids, key='compare_select', max_selections=settings.COMPARE_MAX,
                       format_func=lambda v: ranked_names[v])
        chosen = st.session_state['compare_select']
        if len(chosen) < settings.COMPARE_MIN:
            st.info(f'Select at least {settings.COMPARE_MIN} districts (up to {settings.COMPARE_MAX}).')
        else:
            result = session_memo('compare', (signature, astuple(filters), tuple(chosen)),
                                  lambda: adapters.comparison(d, filters, chosen, E))
            table = result['districts']
            # Same columns as the Overview table, with its two streetlight context columns from E.
            context = [lights_view.NO_LIGHT_COLUMN, outages_view.OUTAGE_COLUMN]
            compare_frame = display_frame(table, settings.COMPACT_COLUMNS + ['Active months'])
            for column in context:
                compare_frame[column] = table['RPT Dist No'].map(E.set_index('RPT Dist No')[column]).to_numpy()
            st.dataframe(compare_frame, hide_index=True, column_config=table_config())
            fig = charts.comparison_panels(table, period, names)
            show_chart(fig, 'No comparison data.', 'chart_compare_panels')
            fig = charts.monthly_line(result['monthly'], 'Monthly nighttime reported offenses, selected districts', period,
                                      names, partial)
            show_chart(fig, 'No monthly data.', 'chart_compare_monthly')

# ------------------------------------------------------------------ methods
with tabs[3]:
    q = quality
    st.subheader('How reliable and interpretable is this evidence?')
    st.markdown('#### Limitations')
    st.markdown('\n'.join(f'- {item}' for item in settings.LIMITATIONS))
    st.markdown('#### How zeros are handled')
    st.markdown('\n'.join(f'- {rule}' for rule in settings.ZERO_RULES))
    st.caption(f'In the current selection, {zero_night:,} of {len(universe):,} ranked districts have zero '
               'nighttime reported offenses (score 0, not listed).')
    st.markdown('#### What reporting-district codes mean')
    st.markdown(settings.DISTRICT_CODE_HELP)
    st.caption(f"Loaded file: {meta['processed_file'].rsplit('/', 1)[-1]} ({meta['rows']:,} rows).")
    st.markdown('#### Mapped coverage in the current selection')
    k = adapters.kpi_summary(E)
    st.markdown(f"{fmt_int(k['mapped'])} of {fmt_int(k['nighttime'])} nighttime reported offenses in the "
                f"{fmt_int(k['districts'])} districts that match your filters have valid coordinates "
                f"({charts.percent(k['coverage'])} mapped).")
    with st.expander('Metric definitions'):
        st.markdown(f"""
- **Nighttime offense:** inside the selected dates and filters, {settings.NIGHT_DEFINITION.lower()}
  It needs a reporting district and an offense ID; a missing location does not exclude it.
- **Counts** are distinct offense IDs (`UniqueNIBRNo`). Source `TotalOffenseCount`/`TotalVictimCount` are never summed.
- **Months in the period** (eligible months): calendar months that overlap the selected dates; a partial month counts.
  Data starts {adapters.fmt_date(settings.START_DATE)} and ends at the latest valid date in the file
  ({adapters.fmt_date(meta['data_through'])}).
- **Months with offenses** (active months): months in the period with at least one nighttime offense.
  **% of months with offenses** (persistence rate) = months with offenses / months in the period.
- **Avg/mo** = nighttime offenses / months in the period.
- **Recent offenses:** the latest three *complete* calendar months in the period (currently {recent_text}).
- **Score:** volume points (up to 60) + regularity points (up to 40). Volume comes from how a district's nighttime
  count ranks among all districts, regularity from how its months with offenses rank. Exact formula:
  {settings.SCORE_FORMULA}. {settings.PERCENTILE_METHOD}. All districts after the date, area, offense and premise
  filters take part, including districts with only daytime records.
- **Rank:** by score, then nighttime count, then % of months with offenses (all high to low), then district number.
- **Which districts each part uses:** ranks and scores use all districts after the date, area, offense and premise
  filters. Totals, District Evidence and Compare use the districts that also match your district choice and minimum
  months. The table, map and downloads use the top rows of those, in your sort order. None of these choices change
  scores or ranks.
- **Coordinates:** {settings.COORDINATE_RULE}
- No population-adjusted rates and no spatial measure enter any metric.
""")
    with st.expander('Technical details: source audit, files and load checks'):
        st.markdown('**Full-source audit** (unfiltered, from the quality report)')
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
        st.markdown('**Data source and file details**')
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
        st.markdown('**Checks run at load**')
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
                'can be lit but unlisted (for example LAX in district 1494). Offenses recorded over 1 mile from the '
                'district centre and over 4 times as far as 90% of its offenses are treated as location errors and '
                'left out of spots only; they still count everywhere else.')
    with st.expander('Streetlight outage reports (MyLA311)'):
        if outages is None:
            st.markdown('The 311 outage-report files could not be loaded, so the "Open outage" column is blank. '
                        'Every other result is unaffected.')
        else:
            oq = outages.quality
            st.markdown(
                f'- **Source:** {outages_view.source_line(outages)}. City of Los Angeles open data.\n'
                f"- **Open:** any status other than closed or cancelled ({', '.join(f'{k} {v:,}' for k, v in oq['status_counts'].items())}). "
                'This is the status on the download date, not at the time of each offense.\n'
                f'- **Measure:** for each offense with valid coordinates, the number of open requests within '
                f'{RADIUS_FT} ft (inclusive). The table counts the selected mapped nighttime offenses with at least one.\n'
                '- **2025 gap:** MyLA311 cases from late March to December 2025 are published without a location, '
                'so only the 2026 file is used. Some older requests are still covered: '
                f"{oq['bulk_import_cases']:,} cases were created within one hour on March 25, 2026 "
                f"({oq['bulk_import_open']:,} still open), most likely older requests moved into the new system. "
                'Their original report dates are not published.\n'
                f"- **Checks:** case numbers are unique; {oq['dropped_no_location']:,} requests without a location "
                'were left out.\n'
                '- **Limits:** reports show where people noticed and called, not every outage, and reporting differs '
                'between neighborhoods. Never part of the priority score or ranks.')
    st.caption(settings.WARNING_TEXT)
