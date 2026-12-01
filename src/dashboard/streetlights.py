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
MAX_MAP_LIGHTS = 6000
MAP_MARGIN_DEG = 0.002  # about 700 ft around the district's busiest area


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
                     f'No light within {RADIUS_FT} ft': s['no_light_share'] if s else None,
                     'Median feet to nearest light': s['median_ft'] if s else None})
    return pd.DataFrame(rows)


def lights_in_view(lights, view_box):
    """Listed lights inside the map's opening box (plus a margin), nearest the centre first, capped."""
    if lights is None or view_box is None:
        return None
    lat_low, lat_high, lon_low, lon_high = view_box
    p = lights.points
    inside = p.loc[p['lat'].between(lat_low - MAP_MARGIN_DEG, lat_high + MAP_MARGIN_DEG)
                   & p['lon'].between(lon_low - MAP_MARGIN_DEG, lon_high + MAP_MARGIN_DEG)]
    if len(inside) > MAX_MAP_LIGHTS:
        centre = ((inside['lat'] - (lat_low + lat_high) / 2) ** 2 + (inside['lon'] - (lon_low + lon_high) / 2) ** 2)
        inside = inside.loc[centre.nsmallest(MAX_MAP_LIGHTS).index]
    return inside


def source_line(lights):
    q = lights.quality
    updated = pd.Timestamp(q['source_rows_updated_at'], unit='s') if q.get('source_rows_updated_at') else None
    when = f'{updated:%B} {updated.day}, {updated.year}' if updated is not None else 'date unknown'
    return f"City of Los Angeles STLIGHT dataset ({q['kept']:,} listed streetlights, updated {when})"
