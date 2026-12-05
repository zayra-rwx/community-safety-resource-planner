"""Streetlight context for the dashboard: descriptive only, never part of scores or ranks.

Loading is isolated: if the streetlight files are missing or invalid, ``load()`` returns
None and the app shows an "unavailable" note while every other view keeps working.
"""
import json
import logging
from dataclasses import dataclass

import pandas as pd

from ..streetlights import LIGHTS, PROXIMITY, QUALITY, RADIUS_FT

log = logging.getLogger(__name__)
WITHIN = f'lights_within_{RADIUS_FT}ft'
MAX_MAP_LIGHTS = 8000
NEAR_CELLS = 2  # draw lights within 2 map cells (about 200 m) of any mapped offense cell


POWERED_STATUS = 'Energized'


def power_label(status):
    """What the city record says about power. Only 'Energized' states it; every other code
    (AsBuilt, Not BSL Maintained, blank) says nothing about whether the light is on."""
    return 'Powered (city record)' if isinstance(status, str) and status == POWERED_STATUS else 'Unknown'


def power_counts(status_counts):
    """Status counts from the quality report, regrouped into powered vs unknown for display."""
    powered = sum(v for k, v in status_counts.items() if k == POWERED_STATUS)
    return {'Powered (city record)': powered, 'Unknown': sum(status_counts.values()) - powered}


@dataclass(frozen=True)
class Lights:
    points: pd.DataFrame
    proximity: pd.DataFrame
    quality: dict


def load():
    try:
        points = pd.read_parquet(LIGHTS)
        proximity = pd.read_parquet(PROXIMITY)
        quality = json.loads(QUALITY.read_text(encoding='utf-8'))
        if {'SLID', 'STATUS', 'LAMPA', 'lat', 'lon'} - set(points.columns):
            raise ValueError('streetlight columns missing')
        if {'UniqueNIBRNo', 'nearest_light_ft', WITHIN} - set(proximity.columns):
            raise ValueError('proximity columns missing')
        if points['SLID'].duplicated().any() or proximity['UniqueNIBRNo'].duplicated().any():
            raise ValueError('repeated streetlight or offense IDs')
        if len(points) != quality['kept']:
            raise ValueError('streetlight count differs from its quality report')
        return Lights(points, proximity.set_index('UniqueNIBRNo'), quality)
    except Exception:  # noqa: BLE001 - streetlights are optional context
        log.exception('streetlight load failed')
        return None


def offense_summary(mapped, lights):
    """For mapped nighttime offenses: how many have no listed light within the radius, and median distance."""
    if lights is None or mapped is None or mapped.empty:
        return None
    joined = lights.proximity.reindex(mapped['UniqueNIBRNo'].dropna().unique()).dropna()
    if joined.empty:
        return None
    none = int(joined[WITHIN].eq(0).sum())
    return dict(offenses=len(joined), no_light=none, no_light_share=none / len(joined),
                median_ft=float(joined['nearest_light_ft'].median()))


def summary_columns(d, filters, district_ids, lights, mapped_records):
    """Per-district streetlight figures for the comparison table (absent districts get blanks)."""
    rows = []
    for district in district_ids:
        s = offense_summary(mapped_records(d, filters, (district,)), lights)
        rows.append({'RPT Dist No': district,
                     f'No listed light within {RADIUS_FT} ft': s['no_light_share'] if s else None,
                     'Median feet to nearest light': s['median_ft'] if s else None})
    return pd.DataFrame(rows)


def lights_near_offenses(lights, cells, decimals, reach=NEAR_CELLS, cap=MAX_MAP_LIGHTS):
    """Listed lights within ``reach`` map cells (about 100 m each) of any mapped offense cell.

    Lights follow the offenses, not the map's centre: a map spanning several districts once drew
    a disc of lights around a point between them. Over the cap, lights beside the busiest offense
    cells are kept first.
    """
    if lights is None or cells is None or cells.empty:
        return None
    return points_near_cells(lights.points, cells, decimals, reach, cap, tiebreak='SLID')


def points_near_cells(points, cells, decimals, reach=NEAR_CELLS, cap=MAX_MAP_LIGHTS, tiebreak=None):
    """Rows of ``points`` (lat/lon) within ``reach`` map cells of any offense cell, busiest cells first."""
    scale = 10 ** decimals
    cell_lat = (cells['lat'].astype(float) * scale).round().astype('int64').to_numpy()
    cell_lon = (cells['lon'].astype(float) * scale).round().astype('int64').to_numpy()
    weight = cells['offenses'].to_numpy()
    offsets = range(-reach, reach + 1)
    near = pd.DataFrame({
        'lat_i': [la + i for la in cell_lat for i in offsets for _ in offsets],
        'lon_i': [lo + j for lo in cell_lon for _ in offsets for j in offsets],
        'priority': [w for w in weight for _ in offsets for _ in offsets],
    }).groupby(['lat_i', 'lon_i'], as_index=False)['priority'].max()
    p = points
    keyed = p.assign(lat_i=(p['lat'] * scale).round().astype('int64'), lon_i=(p['lon'] * scale).round().astype('int64'))
    shown = keyed.merge(near, on=['lat_i', 'lon_i'], how='inner')
    order = ['priority'] + ([tiebreak] if tiebreak else [])
    shown = shown.sort_values(order, ascending=[False] + [True] * (len(order) - 1), kind='stable').head(cap)
    return shown.drop(columns=['lat_i', 'lon_i', 'priority'])


SPOT_COLUMNS = ['Spot', 'Near', 'Offenses with no listed light', 'Months with these offenses',
                'Median feet to nearest light', 'Most common premise', 'lat', 'lon']


def _street(location):
    """Street or intersection without the block number (never a full address)."""
    return (location.astype('string').str.replace(r'^\d+(\s+\d+/\d+)?\s+', '', regex=True).str.strip()
            .replace('', pd.NA))


def _mode(series):
    counts = series.dropna().value_counts()
    if counts.empty:
        return 'Not recorded'
    return sorted(counts.index[counts.eq(counts.max())])[0]


MISPLACED_MIN_MILES = 1.0
MISPLACED_SPREAD = 4  # times the distance within which 90% of the district's offenses fall


def likely_misplaced(mapped):
    """Offenses recorded far from the rest of their district: likely location errors in the source.

    Example: two 0182 (Downtown) records at "S Hill St & W 11th St" carry coordinates near Santa Monica.
    Far away they have no listed light nearby, so they formed a false spot. A record counts as misplaced
    when it is over MISPLACED_MIN_MILES from its district's median point and over MISPLACED_SPREAD times
    the district's 90th-percentile distance. Used for spots only; counts and scores keep every record.
    """
    from ..streetlights import to_feet
    district = (mapped['RPT Dist No'].astype(str) if 'RPT Dist No' in mapped
                else pd.Series('one district', index=mapped.index))
    lat, lon = mapped['LAT'].astype(float), mapped['LON'].astype(float)
    centre = pd.DataFrame({'lat': lat, 'lon': lon}).groupby(district.to_numpy()).transform('median')
    gap = to_feet(lat, lon) - to_feet(centre['lat'], centre['lon'])
    miles = pd.Series((gap ** 2).sum(axis=1) ** 0.5 / 5280, index=mapped.index)
    spread = miles.groupby(district.to_numpy()).transform(lambda s: s.quantile(0.9))
    return miles.gt(MISPLACED_MIN_MILES) & miles.gt(MISPLACED_SPREAD * spread)


def assessment_spots(mapped, lights, decimals, top=5, minimum=2):
    """Map cells in a district where several nighttime offenses had no listed light within the radius.

    Uses the same rounded cells as the map (``decimals``). A cell qualifies with at least ``minimum``
    such offenses; cells are ordered by that count, then by distinct months, then position. Labels
    use the street or intersection only, never a block number, ID or exact coordinate. Descriptive:
    a place to check on site, not a finding that lighting is missing or that it caused offenses.
    """
    if lights is None or mapped is None or mapped.empty:
        return None
    mapped = mapped.loc[~likely_misplaced(mapped)]
    joined = mapped.join(lights.proximity, on='UniqueNIBRNo', how='inner')
    dark = joined.loc[joined[WITHIN].eq(0)]
    if dark.empty:
        return pd.DataFrame(columns=SPOT_COLUMNS)
    work = pd.DataFrame({
        'lat': dark['LAT'].astype(float).round(decimals), 'lon': dark['LON'].astype(float).round(decimals),
        'id': dark['UniqueNIBRNo'], 'month': dark['offense_month'], 'nearest': dark['nearest_light_ft'],
        'street': _street(dark['LOCATION']), 'premise': dark['Premise Desc']})
    grouped = work.groupby(['lat', 'lon'], sort=True)
    spots = grouped.agg(**{'Offenses with no listed light': ('id', 'nunique'),
                           'Months with these offenses': ('month', 'nunique'),
                           'Median feet to nearest light': ('nearest', 'median')})
    spots['Near'] = grouped['street'].agg(_mode)
    spots['Most common premise'] = grouped['premise'].agg(_mode)
    spots = (spots.reset_index()
             .loc[lambda s: s['Offenses with no listed light'].ge(minimum)]
             .sort_values(['Offenses with no listed light', 'Months with these offenses', 'lat', 'lon'],
                          ascending=[False, False, True, True])
             .head(top).reset_index(drop=True))
    spots['Spot'] = range(1, len(spots) + 1)
    return spots[SPOT_COLUMNS]


def source_line(lights):
    q = lights.quality
    updated = pd.Timestamp(q['source_rows_updated_at'], unit='s') if q.get('source_rows_updated_at') else None
    when = f'{updated:%B} {updated.day}, {updated.year}' if updated is not None else 'date unknown'
    return f"City of Los Angeles STLIGHT dataset ({q['kept']:,} listed streetlights, updated {when})"


NO_LIGHT_COLUMN = 'Offenses with no listed light'


def no_light_counts(mapped, lights):
    """Per district: mapped nighttime offenses with no listed light within the radius (display and sort only).

    Empty when the streetlight data is unavailable, so the column shows blanks rather than zeros.
    """
    if lights is None or mapped is None or mapped.empty:
        return pd.Series(dtype='float64')
    within = lights.proximity[WITHIN].reindex(mapped['UniqueNIBRNo'])
    none = pd.Series(within.eq(0).to_numpy(), index=mapped['RPT Dist No'].astype(str).to_numpy())
    return none.groupby(level=0).sum().astype('int64')
