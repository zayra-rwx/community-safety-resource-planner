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
import streamlit.components.v1 as components

from src.analysis import Filters, eligible_months, selected_interval
from src.dashboard import adapters, charts, city3d, export, filtering, mapping, settings, style
from src.dashboard.loading import launch_signature, load_bundle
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
              'compare_select': []}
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


def render_map(d, filters, ids, title, period, scope_label, key):
    """Map is isolated: any failure leaves metrics/tables/export usable."""
    try:
        memo_key = (signature, astuple(filters), tuple(ids))
        cells = session_memo('cells', memo_key, lambda: mapping.generalize(adapters.mapped_records(d, filters, ids)))
        st.caption(f'{scope_label}. Points are approximate: valid coordinates rounded to '
                   f'{settings.MAP_DECIMALS} decimals (about 100 m) and aggregated per cell. Not measured lighting conditions.')
        if cells.empty:
            st.info('No valid mapped nighttime offenses in this scope. Metrics and tables above remain available.')
            return
        shown, reduced = mapping.render_cells(cells)
        if reduced:
            st.caption(f'Rendering reduced to the {len(shown):,} busiest of {len(cells):,} cells; counts are unaffected.')
        fig = mapping.map_figure(shown, title, period)
        st.plotly_chart(fig, config={'displaylogo': False}, key=key)
        outside = mapping.view(shown)['outside']
        st.caption(f'{int(cells["offenses"].sum()):,} mapped nighttime reported offenses in {len(cells):,} cells.'
                   + (f' The map opens on where most points are; {outside:,} plot outside this view, so zoom out to '
                      'see them.' if outside else ''))
    except Exception:  # noqa: BLE001
        log.exception('map rendering failed')
        st.warning('The map could not be rendered. Metrics, charts and export are unaffected.')


def render_city(d, filters, ids, period):
    """Header map of every eligible district, 2D (Plotly) or 3D (deck.gl); isolated like render_map."""
    if not ids:
        st.info('No eligible districts to map under the current filters.')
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
bounds = filtering.date_bounds(meta['full_max_date'])
st.session_state['_bounds'] = bounds
init_state(bounds)

data_through = pd.Timestamp(meta['data_through']) if meta['data_through'] else None
style.facts(([('Data through', f'{data_through:%B %d, %Y}')] if data_through else [])
            + [('Loaded file', f"{meta['processed_file'].rsplit('/', 1)[-1]} ({meta['rows']:,} rows)"),
               ('Nighttime is', '18:00 to 05:59, midnight included')])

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

sb.subheader('Recurrence')
clamped = adapters.clamp_min_active(st.session_state['min_active'], month_count)
if clamped is not None:
    st.session_state['min_active'] = clamped
    sb.number_input('Minimum active months', min_value=1, max_value=month_count, step=1, key='min_active',
                    help='Hide districts active in fewer months. This never changes scores or ranks.')
else:
    sb.number_input('Minimum active months', value=1, disabled=True, key='_min_active_disabled')
    sb.caption('Disabled: the selected period has no eligible months.')
min_active = clamped or 1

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

k = adapters.kpi_summary(E)
top_n = st.session_state['top_n']
T = adapters.overview_rows(E, top_n, st.session_state['sort'])
with hero:
    h1, h2, h3, h4 = st.columns(4, gap='medium')
    h1.metric('Nighttime reported offenses', fmt_int(k['nighttime']))
    h2.metric('Reporting districts', fmt_int(k['districts']))
    h3.metric('Mean district persistence', charts.percent(k['mean_persistence']),
              help='Average persistence rate across these districts, each counted equally.')
    h4.metric('Valid mapped nighttime offenses', fmt_int(k['mapped']),
              help=f"Mapped coverage: {charts.percent(k['coverage'])}")
    st.caption(f'Totals: all {len(E):,} eligible selected districts, active in at least {min_active} month(s); the '
               f"table limit doesn't change them. Period: {period}. Mapped coverage: {charts.percent(k['coverage'])}.",
               help=settings.ELIGIBLE_HELP)
with city:
    style.city_head('Where the nighttime reports fall',
                    'Every eligible district. In 2D each point is an area about 100 m across: zoom in to see where '
                    'reports fall, zoom out to see where they gather. In 3D each column is about 1 km and the months '
                    'can be played. Not measured lighting conditions.')
    render_city(d, filters, e_ids, period)
    top = T.head(settings.REGISTER_ROWS)
    trend = session_memo('trend', (signature, astuple(filters), tuple(top['RPT Dist No'])),
                         lambda: adapters.worklist_monthly(d, filters, list(top['RPT Dist No']))) if dates_ok else None
    style.register(top, names, st.session_state['active_district'], period, len(E), dates_ok, trend)

for notice in st.session_state['notices']:
    st.toast(notice)
st.session_state['notices'] = []

tabs = st.tabs(['Priority Overview', 'District Evidence', 'Compare Districts', 'Methods and Data Quality'], key='main_tabs')
partial = adapters.partial_months(*interval) if dates_ok else []

# ------------------------------------------------------------------ overview
with tabs[0]:
    if not dates_ok:
        st.error('Choose a valid date range in the sidebar to see results. Filters are kept as entered.')
    shown = 'all' if top_n == 'All' else f'top {top_n}'
    st.subheader(f'Ranked reporting districts ({shown} of {len(E):,} eligible)')
    st.caption(f'Rank compares all {len(universe):,} districts after non-district filters. '
               f'Recent period: {recent_text}. {settings.DISTRICT_CODE_SHORT}')
    if zero_night:
        st.caption(f'{zero_night:,} ranked district(s) have zero nighttime reported offenses: they score 0 and are '
                   'not listed. See "How zeros are handled" in Methods and Data Quality.')
    controls = st.columns([2.4, 1, 1.25, 1.25], vertical_alignment='bottom')
    sort_label = controls[0].selectbox('Sort table by', list(settings.SORT_OPTIONS), key='sort',
                                       help='Reorders the shown rows only; membership, scores and ranks are unchanged.')
    controls[1].selectbox('Show', settings.TOP_N_OPTIONS, key='top_n',
                          format_func=lambda v: 'All' if v == 'All' else f'Top {v}',
                          help='Limits the table, map and downloads. Totals above are unaffected.')
    T = adapters.overview_rows(E, top_n, sort_label)
    st.session_state['_t_order'] = list(T['RPT Dist No'])
    if E.empty:
        st.info('No districts match the current filters and minimum active months. '
                'Adjust or reset the filters in the sidebar; your selections are kept.')
    else:
        active = st.session_state['active_district']
        rows = [st.session_state['_t_order'].index(active)] if active in st.session_state['_t_order'] else []
        key = f"overview_table_{st.session_state['table_nonce']}_{hash((tuple(T['RPT Dist No']), active))}"
        st.dataframe(display_frame(T, settings.DISPLAY_COLUMNS), hide_index=True, column_config=table_config(),
                     on_select=lambda: on_table_select(key), selection_mode='single-row', key=key,
                     selection_default={'selection': {'rows': rows}})
        controls[2].download_button('Worklist CSV', export.worklist_csv(T), file_name='district_worklist.csv',
                                    mime='text/csv', width='stretch',
                                    help='Exactly these rows in this order, unrounded, all 15 columns, with plain '
                                         'district codes. Import "RPT Dist No" as text to keep leading zeros.')
        controls[3].download_button('Metadata JSON', export.worklist_metadata(
            meta=meta, filters=filters, resolved=resolved, min_active=min_active, top_n=top_n,
            sort_label=sort_label, counts={'U': len(universe), 'E': len(E), 'T': len(T)}, recent=recent),
            file_name='district_worklist_metadata.json', mime='application/json', width='stretch',
            help='Filters, sort, counts, source and formulas behind this worklist.')
        selected_note, clear_box = st.columns([4, 1], vertical_alignment='center')
        selected_note.caption(f'Selected district: **{names[active]}**. See District Evidence.' if active else
                              'Select a row to see that district in District Evidence.')
        clear_box.button('Clear selection', on_click=clear_active, disabled=active is None, key='clear_button',
                         width='stretch')
        with st.expander('Score detail: percentiles behind the priority score'):
            st.markdown(f'{settings.SCORE_FORMULA}. {settings.PERCENTILE_METHOD}.')
            st.dataframe(display_frame(T, ['Rank', 'RPT Dist No', 'Priority score', 'Frequency percentile',
                                           'Persistence percentile']), hide_index=True, column_config=table_config())

    st.subheader('Approximate offense locations')
    active = st.session_state['active_district']
    if active:
        render_map(d, filters, (active,), f'Mapped nighttime reported offenses, {names[active]}', period,
                   f'Map focus: selected district {names[active]} (may be outside the table). '
                   'Clear the selection to return to the table districts', key='map_overview')
    elif dates_ok:
        render_map(d, filters, adapters.scope_ids(T), 'Mapped nighttime reported offenses, overview districts',
                   period, f'Map scope: the {len(T):,} districts in the table', key='map_overview')

    with st.expander('Data-quality summary'):
        q = quality
        st.markdown(
            f"- Full-source audit (unfiltered): {q['processed_rows']:,} processed rows; "
            f"{q['exact_duplicates_removed']:,} exact duplicates removed; {q['repeated_offense_id_rows']:,} repeated offense IDs.\n"
            f"- {q['records_before_2025']:,} records before 2025 are kept in the data but outside metrics.\n"
            f"- {q['invalid_coordinates_total']:,} records have invalid coordinates (still counted in district metrics, not mapped).\n"
            f"- Full-source qualifying mapped coverage: {q['qualifying_mapped_percentage']:.2f}%.\n"
            f"- Mapped coverage for the eligible selected districts: {charts.percent(k['coverage'])}.\n"
            "- See Methods and Data Quality for the full audit, definitions and limitations.")

# ------------------------------------------------------------------ evidence
with tabs[1]:
    st.subheader('Is this district\'s pattern recurring or concentrated?')
    st.caption(f'Choices: all {len(e_ids):,} eligible districts, including those outside the overview table. '
               f'Period: {period}.')
    st.selectbox('Reporting district', [None] + e_ids, key='evidence_select', on_change=on_evidence_change,
                 format_func=lambda v: 'Choose a district' if v is None else ranked_names[v])
    active = st.session_state['active_district']
    if not e_ids:
        st.info('No eligible districts under the current filters.')
    elif active is None:
        st.info('Select a district here or click a row in the Priority Overview table to see its evidence.')
    else:
        ev = session_memo('evidence', (signature, astuple(filters), active),
                          lambda: adapters.evidence(d, filters, active, universe))
        row = ev['row']
        facts_col, trend_col = st.columns([5, 7], gap='large')
        with facts_col:
            m = st.columns(2) + st.columns(2) + st.columns(2)
            m[0].metric('Area', adapters.area_label(row['AREA NAME']))
            m[1].metric('Original rank', fmt_int(row['Rank']))
            m[2].metric('Priority score', f"{row['Priority score']:.2f}")
            m[3].metric('Nighttime reported offenses', fmt_int(row['Nighttime reported offenses']))
            m[4].metric('Active / eligible months', f"{int(row['Active months'])} / {int(row['Eligible months'])}",
                        help=f"Persistence rate {charts.percent(row['Persistence rate'])}")
            m[5].metric('Mapped coverage', charts.percent(ev['coverage']),
                        help=f"{fmt_int(row['Valid mapped nighttime offenses'])} valid mapped nighttime offenses")
        with trend_col:
            fig = charts.monthly_line(ev['monthly'], f'Monthly nighttime reported offenses, {names[active]}', period,
                                      names, partial)
            show_chart(fig, 'No monthly data for this selection.', 'chart_evidence_monthly')
        st.markdown(adapters.evidence_sentence(row, period, names[active]))
        st.caption(f"Persistence rate {charts.percent(row['Persistence rate'])}; recent nighttime offenses "
                   f"{fmt_int(row['Recent nighttime offenses'])} ({recent_text}).")
        fig = charts.composition_bar(ev['offenses'], 'NIBR Description',
                                     f"Offense composition (top {settings.TOP_CATEGORIES} of "
                                     f"{ev['offense_categories']:,} descriptions)", period)
        show_chart(fig, 'No offense categories.', 'chart_offenses')
        premise_col, map_col = st.columns([5, 7], gap='large')
        with premise_col:
            fig = charts.composition_bar(ev['premises'], 'Premise Desc',
                                         f"Premise composition (top {settings.TOP_CATEGORIES} of "
                                         f"{ev['premise_categories']:,} premises)", period)
            show_chart(fig, 'No premise categories.', 'chart_premises')
        with map_col:
            st.subheader('Approximate mapped locations for this district')
            render_map(d, filters, (active,), f'Mapped nighttime reported offenses, {names[active]}', period,
                       f'Map scope: district {names[active]}', key='map_evidence')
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
    st.caption(f'Choose {settings.COMPARE_MIN}-{settings.COMPARE_MAX} districts from the {len(e_ids):,} eligible '
               f'districts, including ones outside the overview table. Ranks are original. Period: {period}.')
    if len(e_ids) < settings.COMPARE_MIN:
        st.info(f'Comparison needs at least {settings.COMPARE_MIN} eligible districts; the current filters leave '
                f'{len(e_ids)}. Broaden the filters or lower the minimum active months.')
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
            st.dataframe(display_frame(table, settings.DISPLAY_COLUMNS), hide_index=True, column_config=table_config())
            fig = charts.comparison_panels(table, period, names)
            show_chart(fig, 'No comparison data.', 'chart_compare_panels')
            fig = charts.monthly_line(result['monthly'], 'Monthly nighttime reported offenses, selected districts', period,
                                      names, partial)
            show_chart(fig, 'No monthly data.', 'chart_compare_monthly')

# ------------------------------------------------------------------ methods
with tabs[3]:
    q = quality
    st.subheader('How reliable and interpretable is this evidence?')
    left, right = st.columns(2, gap='large')
    left.markdown('#### Limitations')
    left.markdown('\n'.join(f'- {item}' for item in settings.LIMITATIONS))
    right.markdown('#### How zeros are handled')
    right.markdown('\n'.join(f'- {rule}' for rule in settings.ZERO_RULES))
    right.caption(f'In the current selection, {zero_night:,} of {len(universe):,} ranked districts have zero '
                  'nighttime reported offenses (score 0, not listed).')
    left, right = st.columns(2, gap='large')
    left.markdown('#### What reporting-district codes mean')
    left.markdown(settings.DISTRICT_CODE_HELP)
    right.markdown('#### Mapped coverage in the current selection')
    right.markdown(f"{fmt_int(k['mapped'])} of {fmt_int(k['nighttime'])} nighttime reported offenses in the "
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
    with st.expander('Future extension (not part of this MVP)'):
        st.markdown('With a separately approved streetlight GIS file, a future version could validate asset IDs '
                    '(SLID/STLID), geometry and CRS, project to EPSG:2229 and describe nearest-light distance and lights '
                    'within 150 feet. Those descriptive measures would never enter the priority score. Nothing of this is '
                    'implemented or displayed here.')
    st.caption(settings.WARNING_TEXT)
