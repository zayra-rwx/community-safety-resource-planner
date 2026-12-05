"""Open streetlight outage reports near offenses. Run with python -m src.outages [--download | --csv PATH | --offenses-only].

Source: MyLA311 Cases 2026 (data.lacity.org dataset 2cy6-i7zn), cases of type
"Streetlight Repair Services". For every offense with valid coordinates this counts the
repair requests that are still open (not closed or cancelled) within 150 ft. Descriptive
context only: it never enters the priority score or ranks.

Limits, shown in the app:
- "Open" is the status on the download date, not at the time of the offense.
- MyLA311 cases from late March to December 2025 are published without a location, so only
  this 2026 file can be used. On 2026-03-25 about 7,400 older requests were created in one
  hour (a bulk move into the new system); they keep their locations and are counted while open.
- Reports show where people called, not every outage.

Kept columns: case number, created/closed dates, status and coordinates rounded to 5 decimals
(about 1 m). No addresses, reporter details or free text are stored.
"""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode

import numpy as np
import pandas as pd

from .clean_data import describe_source
from .config import LAT_BOUNDS, LON_BOUNDS, MANIFEST, PROCESSED, ROOT
from .streetlights import RADIUS_FT, to_feet

DATASET_ID = '2cy6-i7zn'
REQUEST_TYPE = 'Streetlight Repair Services'
REPORTS_FILE = ROOT / 'data/processed/outage_reports.parquet'
PROXIMITY = ROOT / 'data/processed/offense_outage.parquet'
QUALITY = ROOT / 'reports/outages/quality.json'
WITHIN = f'open_reports_within_{RADIUS_FT}ft'
SOURCE_COLUMNS = ['casenumber', 'createddate', 'closeddate', 'status',
                  'geolocation__latitude__s', 'geolocation__longitude__s']
# Statuses that mean the request is finished. Anything else (Workorder Created, New, In Progress, ...)
# is open, so a new status the city adds later counts as open rather than silently disappearing.
DONE_PREFIXES = ('Closed', 'Cancelled')
BULK_DAY, BULK_MIN_CASES = '2026-03-25', 1000


def query_url():
    params = {'$select': ','.join(SOURCE_COLUMNS), '$where': f"type='{REQUEST_TYPE}'",
              '$order': 'casenumber', '$limit': 500000}
    return f'https://data.lacity.org/resource/{DATASET_ID}.csv?{urlencode(params)}'


def is_open(status):
    return ~status.fillna('').str.startswith(DONE_PREFIXES)


def bulk_hour(created):
    """Mask of cases created in the busiest hour of BULK_DAY when that hour holds a bulk import."""
    hour = created.dt.floor('h')
    on_day = created.dt.strftime('%Y-%m-%d').eq(BULK_DAY)
    if not on_day.any():
        return pd.Series(False, index=created.index)
    busiest = hour[on_day].value_counts()
    return hour.eq(busiest.index[0]) & on_day if busiest.iloc[0] >= BULK_MIN_CASES else pd.Series(False, index=created.index)


def parse_reports(raw):
    """Validated repair requests and a quality dict. Raises on a schema or identity problem."""
    if list(raw.columns) != SOURCE_COLUMNS:
        raise ValueError(f'311 columns differ from the expected schema: {list(raw.columns)}')
    if raw['casenumber'].isna().any() or raw['casenumber'].duplicated().any():
        raise ValueError('311 cases without a case number or with repeated case numbers')
    lat = pd.to_numeric(raw['geolocation__latitude__s'], errors='coerce')
    lon = pd.to_numeric(raw['geolocation__longitude__s'], errors='coerce')
    created = pd.to_datetime(raw['createddate'], errors='coerce')
    missing = lat.isna() | lon.isna()
    outside = ~missing & ~(lat.between(*LAT_BOUNDS) & lon.between(*LON_BOUNDS))
    keep = ~missing & ~outside
    reports = pd.DataFrame({
        'casenumber': raw['casenumber'].astype('string'), 'created': created,
        'closed': pd.to_datetime(raw['closeddate'], errors='coerce'), 'status': raw['status'].astype('string'),
        'open': is_open(raw['status'].astype('string')), 'bulk_import': bulk_hour(created),
        'lat': lat.round(5), 'lon': lon.round(5)})[keep].reset_index(drop=True)
    quality = dict(
        source_rows=len(raw), kept=len(reports), dropped_no_location=int(missing.sum()),
        dropped_outside_box=int(outside.sum()), open=int(reports['open'].sum()),
        bulk_import_cases=int(reports['bulk_import'].sum()),
        bulk_import_open=int((reports['bulk_import'] & reports['open']).sum()),
        first_created=f"{reports['created'].min():%Y-%m-%d}", last_created=f"{reports['created'].max():%Y-%m-%d}",
        status_counts={str(k): int(v) for k, v in reports['status'].fillna('(blank)').value_counts().items()})
    return reports, quality


def count_within(offense_lat, offense_lon, report_lat, report_lon, radius_ft=RADIUS_FT):
    """Open reports within radius_ft (inclusive) of each offense; zeros when there are no open reports."""
    offenses = to_feet(offense_lat, offense_lon)
    if len(report_lat) == 0 or len(offenses) == 0:
        return np.zeros(len(offenses), dtype='int64')
    from scipy.spatial import cKDTree  # offline only; the dashboard never imports scipy
    within = cKDTree(to_feet(report_lat, report_lon)).query_ball_point(offenses, r=radius_ft, return_length=True)
    return np.asarray(within, dtype='int64')


def write_proximity(reports, quality):
    d = pd.read_parquet(PROCESSED, columns=['UniqueNIBRNo', 'LAT', 'LON', 'has_valid_coordinates'])
    d = d.loc[d['has_valid_coordinates'] & d['UniqueNIBRNo'].notna()]
    if d['UniqueNIBRNo'].duplicated().any():
        raise ValueError('Repeated UniqueNIBRNo; proximity needs one location per offense')
    open_reports = reports.loc[reports['open']]
    table = pd.DataFrame({'UniqueNIBRNo': d['UniqueNIBRNo'].astype('string').to_numpy(),
                          WITHIN: count_within(d['LAT'], d['LON'], open_reports['lat'], open_reports['lon'])})
    PROXIMITY.parent.mkdir(parents=True, exist_ok=True)
    table.to_parquet(PROXIMITY, index=False, compression='zstd')
    quality['offenses_measured'] = len(table)
    quality['offenses_with_open_report_within_radius'] = int(table[WITHIN].gt(0).sum())
    quality['nibrs_source_sha256'] = json.loads(MANIFEST.read_text(encoding='utf-8'))['nibrs']['sha256']
    QUALITY.parent.mkdir(parents=True, exist_ok=True)
    QUALITY.write_text(json.dumps(quality, indent=2) + '\n', encoding='utf-8')
    return table


def import_reports(csv_path, rows_updated_at=None):
    raw = pd.read_csv(csv_path, dtype='string', keep_default_na=False, na_values=[''])
    reports, quality = parse_reports(raw)
    info = describe_source(csv_path)
    quality = dict(dataset_id=DATASET_ID, request_type=REQUEST_TYPE, source_filename=info['filename'],
                   source_sha256=info['sha256'], source_rows_updated_at=rows_updated_at,
                   downloaded_at=f'{datetime.now(timezone.utc):%Y-%m-%d}', radius_ft=RADIUS_FT, **quality)
    REPORTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    reports.to_parquet(REPORTS_FILE, index=False, compression='zstd')
    return reports, quality


def download(dest):
    import shutil
    import urllib.request
    from .refresh import USER_AGENT
    request = urllib.request.Request(query_url(), headers={'User-Agent': USER_AGENT})
    dest.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(request, timeout=300) as response, dest.open('wb') as f:
        shutil.copyfileobj(response, f, length=1 << 20)
    return dest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--download', action='store_true', help='download the current 311 cases first')
    source.add_argument('--csv', type=Path, help='import this 311 CSV (columns as in query_url())')
    source.add_argument('--offenses-only', action='store_true',
                        help='recompute offense counts from the committed outage-report parquet')
    args = parser.parse_args(argv)
    if args.offenses_only:
        reports = pd.read_parquet(REPORTS_FILE)
        quality = json.loads(QUALITY.read_text(encoding='utf-8'))
    else:
        updated = None
        if args.download:
            from .refresh import fetch_metadata
            updated = fetch_metadata(DATASET_ID).get('rowsUpdatedAt')
            csv_path = download(ROOT / f'data/raw/MyLA311_streetlight_{datetime.now(timezone.utc):%Y%m%d}.csv')
        else:
            csv_path = args.csv
        reports, quality = import_reports(csv_path, updated)
    table = write_proximity(reports, quality)
    print(f"{len(reports):,} repair requests ({quality['open']:,} open); {len(table):,} offenses measured; "
          f"{quality['offenses_with_open_report_within_radius']:,} with an open report within {RADIUS_FT} ft.")


if __name__ == '__main__':
    main()
