"""Display-only generalization of valid offense coordinates.

Input must be the backend's ``nighttime_offenses(..., mapped_only=True)`` frame.
Output cells contain only rounded coordinates and aggregate counts: no offense
IDs, case numbers, LOCATION text or original precise coordinates.
"""
import pandas as pd
import plotly.graph_objects as go

from .settings import MAP_DECIMALS, MAP_MAX_CELLS, MAP_VIEW_SHARE as VIEW_SHARE
from .streetlights import power_label
from .style import FONT, SEQUENTIAL, T

CELL_COLUMNS = ['lat', 'lon', 'offenses', 'districts', 'district_list', 'first_month', 'last_month']
LIGHT_UNKNOWN = '#a9b4c4'  # light cool grey: city record says nothing about power; lighter than basemap dots
LIGHT_POWERED = '#e0a800'  # yellow: city record "Energized"
SPOT_COLOR = '#e8590c'  # orange: distinct from the blue offense scale, white numbers stay readable


def generalize(mapped, decimals=MAP_DECIMALS):
    """Aggregate mapped records into rounded lat/lon cells (deterministic order)."""
    if mapped is None or mapped.empty:
        return pd.DataFrame(columns=CELL_COLUMNS)
    if mapped['UniqueNIBRNo'].dropna().duplicated().any():
        raise ValueError('Repeated UniqueNIBRNo requires review before mapping')
    work = pd.DataFrame({
        'lat': mapped['LAT'].astype(float).round(decimals),
        'lon': mapped['LON'].astype(float).round(decimals),
        'id': mapped['UniqueNIBRNo'],
        'district': mapped['RPT Dist No'].astype(str),
        'month': mapped['offense_month'],
    })
    grouped = work.groupby(['lat', 'lon'], sort=True)
    cells = grouped.agg(offenses=('id', 'nunique'), districts=('district', 'nunique'),
                        first_month=('month', 'min'), last_month=('month', 'max')).reset_index()
    lists = grouped['district'].agg(lambda s: _district_list(s)).reset_index(drop=True)
    cells['district_list'] = lists.values
    cells = cells.sort_values(['offenses', 'lat', 'lon'], ascending=[False, True, True]).reset_index(drop=True)
    cells['offenses'] = cells['offenses'].astype('int64')
    cells['districts'] = cells['districts'].astype('int64')
    return cells[CELL_COLUMNS]


def _district_list(series, limit=4):
    values = sorted(series.unique(), key=lambda v: (pd.to_numeric(v, errors='coerce') if
                                                     str(v).isdigit() else float('inf'), v))
    shown = ', '.join(values[:limit])
    return shown + (f' (+{len(values) - limit} more)' if len(values) > limit else '')


def render_cells(cells, max_cells=MAP_MAX_CELLS):
    """Cells to draw (largest counts first) and whether rendering was reduced."""
    if len(cells) <= max_cells:
        return cells, False
    return cells.head(max_cells), True


def _core_range(values, weights, share):
    """Smallest and largest value after trimming equal offense-weighted tails."""
    order = values.argsort()
    ordered, cumulative = values.iloc[order], weights.iloc[order].cumsum() / weights.sum()
    tail = (1 - share) / 2
    return float(ordered[cumulative >= tail].iloc[0]), float(ordered[cumulative >= 1 - tail].iloc[0])


def view_box(cells, share=VIEW_SHARE):
    """(lat_low, lat_high, lon_low, lon_high) of the map's opening area, or None for no cells."""
    if cells is None or cells.empty:
        return None
    return (*_core_range(cells['lat'], cells['offenses'], share), *_core_range(cells['lon'], cells['offenses'], share))


def view(cells, share=VIEW_SHARE):
    """Opening center/zoom for the middle of the offenses, so a few stray points can't zoom the map out.

    Display only: every cell is still plotted and ``outside`` counts offenses beyond the opening box.
    """
    lat_low, lat_high = _core_range(cells['lat'], cells['offenses'], share)
    lon_low, lon_high = _core_range(cells['lon'], cells['offenses'], share)
    span = max(lat_high - lat_low, lon_high - lon_low)
    zoom = next((z for limit, z in ((.015, 14), (.03, 13), (.07, 12), (.14, 11), (.3, 10), (.6, 9)) if span < limit), 8)
    inside = cells['lat'].between(lat_low, lat_high) & cells['lon'].between(lon_low, lon_high)
    return dict(lat=(lat_low + lat_high) / 2, lon=(lon_low + lon_high) / 2, zoom=zoom,
                outside=int(cells.loc[~inside, 'offenses'].sum()))


LEGEND_OFFENSES = 'Nighttime offenses (~100 m cells)'
LEGEND_POWERED = 'Light listed, powered (city record)'
LEGEND_UNKNOWN = 'Light listed, power unknown'
LEGEND_SPOTS = 'Spot to check (2+ offenses, no listed light)'
LEGEND_OUTAGES = 'Open outage report (311)'
OUTAGE_COLOR = '#ff4d6d'  # red-pink: reads as "out", distinct from yellow/grey lights, blue offenses, orange spots
COLORBAR_ROOM = 52  # px under the map for the horizontal offense colorbar


def map_figure(cells, title, period, lights=None, spots=None, show_offenses=True, lights_visible=True, ui_key=None,
               height=480, outages=None, zoom_out=0.0):
    """Plotly map of generalized cells; returns None for an empty layer.

    Every layer has a legend entry, and the legend is the layer control: click to hide or show,
    double-click to isolate. ``lights`` (optional) adds listed streetlights beneath the offenses:
    unknown power in grey, powered (city record "Energized") in yellow; they start hidden when
    ``lights_visible`` is False. ``spots`` (optional) adds numbered orange markers for the
    spots-to-check table. ``outages`` (optional) adds open MyLA311 streetlight repair requests in
    red. ``ui_key`` keeps the user's legend choices when the app redraws the map.
    """
    if cells.empty:
        return None
    fig = go.Figure()
    if lights is not None and not lights.empty:
        power = lights['STATUS'].map(power_label)
        for is_unknown, color, size, opacity in [(True, LIGHT_UNKNOWN, 5, 0.9), (False, LIGHT_POWERED, 6, 0.95)]:
            layer = lights.loc[power.eq('Unknown') == is_unknown]
            if layer.empty:
                continue
            fig.add_trace(go.Scattermap(
                lat=layer['lat'], lon=layer['lon'], mode='markers',
                name=LEGEND_UNKNOWN if is_unknown else LEGEND_POWERED,
                uid='lights_unknown' if is_unknown else 'lights_powered', legendrank=3 if is_unknown else 2,
                visible=True if lights_visible else 'legendonly',
                customdata=list(zip(layer['SLID'], layer['STATUS'].map(power_label),
                                    layer['LAMPA'].fillna('not listed'), layer['STATUS'].fillna('blank'))),
                hovertemplate='<b>Listed streetlight</b> %{customdata[0]}<br>Power: %{customdata[1]}<br>'
                              'Lamp: %{customdata[2]}<br><span style="font-size:11px">City status code: '
                              '%{customdata[3]}</span><extra></extra>',
                marker=dict(size=size, color=color, opacity=opacity), showlegend=True))
    if outages is not None and not outages.empty:
        # Beneath the offenses: thousands of reports drawn on top would hide the offense cells.
        dates = pd.to_datetime(outages['created'])
        reported = [f'moved into 311 on {d:%b} {d.day}, {d.year} (original date not published)' if bulk
                    else f'{d:%b} {d.day}, {d.year}' for d, bulk in zip(dates, outages['bulk_import'])]
        fig.add_trace(go.Scattermap(
            lat=outages['lat'], lon=outages['lon'], mode='markers', name=LEGEND_OUTAGES, uid='outages',
            legendrank=5, showlegend=True, customdata=list(zip(reported, outages['status'].fillna('Open'))),
            hovertemplate='<b>Open streetlight repair request</b> (MyLA311)<br>Reported: %{customdata[0]}<br>'
                          'Status: %{customdata[1]}<extra></extra>',
            marker=dict(size=8, color=OUTAGE_COLOR, opacity=0.9)))
    hover = ('<b>%{customdata[0]:,} nighttime reported offenses</b> (approximate cell)<br>'
             'Reporting district(s): %{customdata[1]}<br>'
             'Months with records: %{customdata[2]} to %{customdata[3]}<br>'
             f'Period: {period}<extra></extra>')
    custom = list(zip(cells['offenses'], cells['district_list'],
                      pd.to_datetime(cells['first_month']).dt.strftime('%b %Y'),
                      pd.to_datetime(cells['last_month']).dt.strftime('%b %Y')))
    size = 5 + 13 * (cells['offenses'] / cells['offenses'].max()) ** 0.5
    if show_offenses:
        fig.add_trace(go.Scattermap(
            lat=cells['lat'], lon=cells['lon'], mode='markers', customdata=custom, hovertemplate=hover,
            name=LEGEND_OFFENSES, uid='offenses', legendrank=1, showlegend=True,
            # Ramp starts one step brighter and tops out at the 99th percentile, so one very busy cell
            # can't push every ordinary cell into the darkest blue on the dark basemap.
            marker=dict(size=size, color=cells['offenses'], colorscale=[[i / 3, c] for i, c in enumerate(SEQUENTIAL[1:])],
                        cmin=1, cmax=max(float(cells['offenses'].quantile(0.99)), 2.0),
                        # Horizontal, under the map: a side colorbar took ~70 px and clipped the map's right edge.
                        opacity=0.85, colorbar=dict(
                            orientation='h', x=0, xanchor='left', y=-0.015, yanchor='top', len=0.7, thickness=10,
                            title=dict(text='Offenses per cell', side='top', font=dict(size=11, color=T['muted'])),
                            tickfont=dict(size=11, color=T['muted']), outlinewidth=0))))
    if spots is not None and not spots.empty:
        # Numbered markers only; street names stay in the table, never in map hover (BUILD_SPEC section 10).
        fig.add_trace(go.Scattermap(
            lat=spots['lat'], lon=spots['lon'], mode='markers+text', text=[str(n) for n in spots['Spot']],
            textfont=dict(color='#ffffff', size=12), textposition='middle center',
            name=LEGEND_SPOTS, uid='spots', legendrank=4, showlegend=True,
            customdata=list(zip(spots['Spot'], spots['Offenses with no listed light'])),
            hovertemplate='<b>Spot %{customdata[0]} to check</b><br>%{customdata[1]:,} nighttime offenses with no '
                          'listed streetlight within 150 ft<extra></extra>',
            marker=dict(size=22, color=SPOT_COLOR, opacity=0.95)))
    opening = view(cells)
    fig.update_layout(
        title=dict(text=title, x=0, font=dict(size=15)),
        map=dict(style='carto-darkmatter', zoom=opening['zoom'] - zoom_out, center=dict(lat=opening['lat'], lon=opening['lon']),
                 domain=dict(x=[0, 1], y=[0, 1])),
        margin=dict(l=0, r=0, t=40 if title else 4, b=COLORBAR_ROOM if show_offenses else 0),
        height=height + (COLORBAR_ROOM if show_offenses else 0), uirevision=ui_key,
        legend=dict(orientation='v', x=0.01, y=0.99, xanchor='left', yanchor='top', bgcolor=T['paper-3'],
                    bordercolor=T['rule-2'], borderwidth=1, font=dict(size=12, color=T['ink']), itemclick='toggle', itemsizing='constant',
                    itemdoubleclick='toggleothers', title=dict(text='Layers (click to show or hide)', font=dict(size=11, color=T['muted']))),
        font=dict(family=FONT, size=13, color=T['ink-2']), title_font=dict(family=FONT, color=T['ink'], size=17),
        paper_bgcolor='rgba(0,0,0,0)',
        hoverlabel=dict(font=dict(family=FONT, color=T['ink']), bgcolor=T['paper-3'], bordercolor=T['rule-2']))
    return fig
def monthly_cells(mapped, decimals=2):
    """Offenses per coarser cell (about 1 km) per month, for the 3D city map (summed over the period there).

    Same privacy contract as ``generalize``: rounded coordinates and counts only.
    """
    if mapped is None or mapped.empty:
        return pd.DataFrame(columns=['month', 'lat', 'lon', 'offenses'])
    work = pd.DataFrame({'lat': mapped['LAT'].astype(float).round(decimals),
                         'lon': mapped['LON'].astype(float).round(decimals),
                         'month': pd.to_datetime(mapped['offense_month']), 'id': mapped['UniqueNIBRNo']})
    return (work.groupby(['month', 'lat', 'lon'], sort=True)['id'].nunique().rename('offenses')
            .reset_index().astype({'offenses': 'int64'}))


def area_labels(mapped):
    """One label point per LAPD area: the median of its mapped records, rounded like the cells."""
    if mapped is None or mapped.empty:
        return pd.DataFrame(columns=['area', 'lat', 'lon', 'offenses'])
    work = mapped.assign(lat=mapped['LAT'].astype(float), lon=mapped['LON'].astype(float))
    out = work.groupby('AREA NAME')[['lat', 'lon']].median().round(3)
    out['offenses'] = work.groupby('AREA NAME')['UniqueNIBRNo'].nunique()
    return out.reset_index().rename(columns={'AREA NAME': 'area'})


def city_figure(cells, period, height=640):
    """The header's 2D city map: every generalized cell as a point of cold light on the dark basemap."""
    if cells.empty:
        return None
    hover = ('<b>%{customdata[0]:,} nighttime reported offenses</b> (approximate cell)<br>'
             'Reporting district(s): %{customdata[1]}<br>'
             f'Period: {period}<extra></extra>')
    order = cells.sort_values('offenses')  # brightest cells drawn last, on top
    fig = go.Figure(go.Scattermap(
        lat=order['lat'], lon=order['lon'], mode='markers', hovertemplate=hover,
        customdata=list(zip(order['offenses'], order['district_list'])),
        marker=dict(size=3 + 9 * (order['offenses'] / order['offenses'].max()) ** 0.5, color=order['offenses'],
                    colorscale=[[i / 4, c] for i, c in enumerate(SEQUENTIAL)], cmin=1,
                    cmax=max(float(order['offenses'].quantile(0.99)), 2.0), opacity=0.85, showscale=False)))
    opening = view(cells)
    fig.update_layout(
        map=dict(style='carto-darkmatter', zoom=max(opening['zoom'] - 0.4, 8.6),
                 center=dict(lat=opening['lat'], lon=opening['lon'])),
        margin=dict(l=0, r=0, t=0, b=0), height=height, paper_bgcolor='rgba(0,0,0,0)', showlegend=False,
        hoverlabel=dict(font=dict(family=FONT, color=T['ink']), bgcolor=T['paper-3'], bordercolor=T['rule-2']))
    return fig
