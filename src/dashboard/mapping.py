"""Display-only generalization of valid offense coordinates.

Input must be the backend's ``nighttime_offenses(..., mapped_only=True)`` frame.
Output cells contain only rounded coordinates and aggregate counts: no offense
IDs, case numbers, LOCATION text or original precise coordinates.
"""
import pandas as pd
import plotly.graph_objects as go

from .settings import MAP_DECIMALS, MAP_MAX_CELLS, MAP_VIEW_SHARE as VIEW_SHARE
from .style import FONT, SEQUENTIAL, T

CELL_COLUMNS = ['lat', 'lon', 'offenses', 'districts', 'district_list', 'first_month', 'last_month']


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


def map_figure(cells, title, period):
    """Plotly map of generalized cells; returns None for an empty layer."""
    if cells.empty:
        return None
    hover = ('<b>%{customdata[0]:,} nighttime reported offenses</b> (approximate cell)<br>'
             'Reporting district(s): %{customdata[1]}<br>'
             'Months with records: %{customdata[2]} to %{customdata[3]}<br>'
             f'Period: {period}<extra></extra>')
    custom = list(zip(cells['offenses'], cells['district_list'],
                      pd.to_datetime(cells['first_month']).dt.strftime('%b %Y'),
                      pd.to_datetime(cells['last_month']).dt.strftime('%b %Y')))
    size = 5 + 13 * (cells['offenses'] / cells['offenses'].max()) ** 0.5
    fig = go.Figure(go.Scattermap(
        lat=cells['lat'], lon=cells['lon'], mode='markers', customdata=custom, hovertemplate=hover,
        marker=dict(size=size, color=cells['offenses'], colorscale=[[i / 4, c] for i, c in enumerate(SEQUENTIAL)],
                    opacity=0.85, colorbar=dict(title=dict(text='Offenses', font=dict(family=FONT, size=11, color=T['muted'])),
                                  tickfont=dict(family=FONT, size=11, color=T['muted']), outlinewidth=0, thickness=14, x=0.915, xanchor='left'))))
    opening = view(cells)
    fig.update_layout(
        title=dict(text=title, x=0, font=dict(size=15)),
        map=dict(style='carto-darkmatter', zoom=opening['zoom'], center=dict(lat=opening['lat'], lon=opening['lon']),
                 domain=dict(x=[0, 0.9], y=[0, 1])),
        margin=dict(l=0, r=0, t=40, b=0), height=480,
        font=dict(family=FONT, size=13, color=T['ink-2']), title_font=dict(family=FONT, color=T['ink'], size=16),
        paper_bgcolor='rgba(0,0,0,0)', hoverlabel=dict(font=dict(family=FONT, color=T['ink']), bgcolor=T['paper-3'], bordercolor=T['rule-2']))
    return fig


def monthly_cells(mapped, decimals=2):
    """Offenses per coarser cell (about 1 km) per month, for the city map's month-by-month play-through.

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
