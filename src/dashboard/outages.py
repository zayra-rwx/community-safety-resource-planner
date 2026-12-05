"""Open streetlight outage reports (MyLA311) for the dashboard: descriptive only, never part of scores or ranks.

Loading is isolated like the streetlights: if the files are missing or invalid, ``load()`` returns
None, the column shows blanks and every other view keeps working.
"""
import json
import logging
from dataclasses import dataclass

import pandas as pd

from ..outages import PROXIMITY, QUALITY, REPORTS_FILE, WITHIN

log = logging.getLogger(__name__)
OUTAGE_COLUMN = 'Offenses near an open outage report'


MAX_MAP_REPORTS = 4000


@dataclass(frozen=True)
class Outages:
    proximity: pd.Series  # open reports within the radius, indexed by UniqueNIBRNo
    quality: dict
    points: pd.DataFrame = None  # open reports for the map: lat, lon, created, bulk_import, status


def load():
    try:
        proximity = pd.read_parquet(PROXIMITY)
        quality = json.loads(QUALITY.read_text(encoding='utf-8'))
        reports = pd.read_parquet(REPORTS_FILE, columns=['casenumber', 'created', 'status', 'open', 'bulk_import',
                                                         'lat', 'lon'])
        points = reports.loc[reports['open']].drop(columns=['open', 'casenumber']).reset_index(drop=True)
        if len(points) != quality['open']:
            raise ValueError('open report count differs from its quality report')
        if {'UniqueNIBRNo', WITHIN} - set(proximity.columns):
            raise ValueError('outage proximity columns missing')
        if proximity['UniqueNIBRNo'].duplicated().any():
            raise ValueError('repeated offense IDs')
        if len(proximity) != quality['offenses_measured']:
            raise ValueError('outage proximity count differs from its quality report')
        return Outages(proximity.set_index('UniqueNIBRNo')[WITHIN], quality, points)
    except Exception:  # noqa: BLE001 - outage reports are optional context
        log.exception('outage report load failed')
        return None


def signature_paths():
    return (REPORTS_FILE, PROXIMITY, QUALITY)


def near_counts(mapped, outages):
    """Per district: mapped nighttime offenses with at least one open outage report within the radius.

    Empty when the 311 data is unavailable, so the column shows blanks rather than zeros.
    """
    if outages is None or mapped is None or mapped.empty:
        return pd.Series(dtype='float64')
    near = outages.proximity.reindex(mapped['UniqueNIBRNo']).gt(0)
    counts = pd.Series(near.to_numpy(), index=mapped['RPT Dist No'].astype(str).to_numpy())
    return counts.groupby(level=0).sum().astype('int64')


def offense_summary(mapped, outages):
    """For mapped nighttime offenses: how many are within the radius of an open report, and the share."""
    if outages is None or mapped is None or mapped.empty:
        return None
    counts = outages.proximity.reindex(mapped['UniqueNIBRNo'].dropna().unique()).dropna()
    if counts.empty:
        return None
    near = int(counts.gt(0).sum())
    return dict(offenses=len(counts), near=near, share=near / len(counts))


def reports_near_offenses(outages, cells, decimals):
    """Open reports within about 200 m of any mapped offense cell, for the map layer (None without data)."""
    if outages is None or outages.points is None or cells is None or cells.empty:
        return None
    from .streetlights import points_near_cells
    return points_near_cells(outages.points, cells, decimals, cap=MAX_MAP_REPORTS, tiebreak='created')


def as_of(outages):
    return pd.Timestamp(outages.quality['downloaded_at'])


def source_line(outages):
    q = outages.quality
    when = as_of(outages)
    return (f"MyLA311 Cases 2026 ({q['dataset_id']}), \"{q['request_type']}\": {q['kept']:,} requests with a "
            f"location, {q['open']:,} open on {when:%b} {when.day}, {when.year}")
