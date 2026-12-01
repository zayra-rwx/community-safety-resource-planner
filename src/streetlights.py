"""Streetlight proximity. Run with python -m src.streetlights [--download | --csv PATH | --offenses-only].

Source: City of Los Angeles STLIGHT (data.lacity.org dataset twzm-wihy, Bureau of
Street Lighting, CC0). Implements the BUILD_SPEC section 5 extension: validate
unique SLID and point geometry, keep the raw file, and for every offense with valid
coordinates measure the nearest-light distance and the number of distinct lights
within 150 ft. These are descriptive measures only and never enter the priority score.

Distances use a local flat projection in US survey feet centred on Los Angeles
instead of EPSG:2229 (which would need a GIS dependency). Across the city its scale
error is under 0.4%, under 1 ft at the 150 ft radius.
"""
import argparse
import json
import math
import re
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from .config import LAT_BOUNDS, LON_BOUNDS, MANIFEST, PROCESSED, ROOT
from .clean_data import describe_source

DATASET_ID = 'twzm-wihy'
LIGHTS = ROOT / 'data/processed/streetlights.parquet'
PROXIMITY = ROOT / 'data/processed/offense_streetlight.parquet'
QUALITY = ROOT / 'reports/streetlights/quality.json'
RADIUS_FT = 150
SOURCE_COLUMNS = ['the_geom', 'SLID', 'STLID', 'STATUS', 'LASTPLAN', 'POSTDESC',
                  'LAMPA', 'LAMPB', 'LAMPC', 'LAMPD', 'LAMPE', 'LAMPF']
POINT = re.compile(r'^POINT \((-?\d+(?:\.\d+)?) (-?\d+(?:\.\d+)?)\)$')

# Local projection origin (central Los Angeles) and feet per degree there.
LAT0, LON0 = 34.05, -118.25
_PHI = math.radians(LAT0)
US_FOOT_M = 1200 / 3937
FT_PER_DEG_LAT = (111132.954 - 559.822 * math.cos(2 * _PHI) + 1.175 * math.cos(4 * _PHI)) / US_FOOT_M
FT_PER_DEG_LON = (111412.84 * math.cos(_PHI) - 93.5 * math.cos(3 * _PHI)) / US_FOOT_M


def to_feet(lat, lon):
    """Planar x/y in feet around (LAT0, LON0); valid for distances within the city."""
    lat, lon = np.asarray(lat, dtype=float), np.asarray(lon, dtype=float)
    return np.column_stack([(lon - LON0) * FT_PER_DEG_LON, (lat - LAT0) * FT_PER_DEG_LAT])


def parse_lights(raw):
    """Validated light points and a quality dict. Raises on a schema or identity problem."""
    if list(raw.columns) != SOURCE_COLUMNS:
        raise ValueError(f'Streetlight columns differ from the expected schema: {list(raw.columns)}')
    if raw['SLID'].isna().any():
        raise ValueError('Streetlight records without SLID')
    if raw['SLID'].duplicated().any():
        raise ValueError(f"{int(raw['SLID'].duplicated().sum())} repeated SLID values")
    points = raw['the_geom'].fillna('').str.extract(POINT)
    lon, lat = pd.to_numeric(points[0], errors='coerce'), pd.to_numeric(points[1], errors='coerce')
    bad_geometry = lon.isna() | lat.isna()
    outside = ~bad_geometry & ~(lat.between(*LAT_BOUNDS) & lon.between(*LON_BOUNDS))
    keep = ~bad_geometry & ~outside
    lights = pd.DataFrame({
        'SLID': raw['SLID'].astype('string'), 'STLID': raw['STLID'].astype('string'),
        'STATUS': raw['STATUS'].astype('string'), 'LAMPA': raw['LAMPA'].astype('string'),
        'lat': lat.astype(float), 'lon': lon.astype(float)})[keep].reset_index(drop=True)
    quality = dict(
        source_rows=len(raw), kept=len(lights),
        dropped_bad_geometry=int(bad_geometry.sum()), dropped_outside_box=int(outside.sum()),
        status_counts={str(k): int(v) for k, v in lights['STATUS'].fillna('(blank)').value_counts().items()})
    return lights, quality


def proximity(offense_lat, offense_lon, light_lat, light_lon, radius_ft=RADIUS_FT):
    """Nearest-light distance (ft) and distinct lights within radius_ft (inclusive) for each offense."""
    if len(light_lat) == 0:
        raise ValueError('No streetlights to measure against')
    # Imported here: only the offline pipeline needs scipy. The dashboard imports this module for
    # its constants and must start even where scipy is missing (it crashed on Streamlit Cloud).
    from scipy.spatial import cKDTree
    tree = cKDTree(to_feet(light_lat, light_lon))
    offenses = to_feet(offense_lat, offense_lon)
    if len(offenses) == 0:
        return np.array([], dtype=float), np.array([], dtype='int64')
    nearest, _ = tree.query(offenses, k=1)
    within = tree.query_ball_point(offenses, r=radius_ft, return_length=True)
    return nearest, np.asarray(within, dtype='int64')


def offense_proximity(lights):
    """Proximity for every offense with valid coordinates in the canonical Parquet."""
    d = pd.read_parquet(PROCESSED, columns=['UniqueNIBRNo', 'LAT', 'LON', 'has_valid_coordinates'])
    d = d.loc[d['has_valid_coordinates'] & d['UniqueNIBRNo'].notna()]
    if d['UniqueNIBRNo'].duplicated().any():
        raise ValueError('Repeated UniqueNIBRNo; proximity needs one location per offense')
    nearest, within = proximity(d['LAT'], d['LON'], lights['lat'], lights['lon'])
    return pd.DataFrame({'UniqueNIBRNo': d['UniqueNIBRNo'].astype('string').to_numpy(),
                         'nearest_light_ft': nearest.round(1), f'lights_within_{RADIUS_FT}ft': within})


def write_proximity(lights, quality):
    table = offense_proximity(lights)
    PROXIMITY.parent.mkdir(parents=True, exist_ok=True)
    table.to_parquet(PROXIMITY, index=False, compression='zstd')
    quality['offenses_measured'] = len(table)
    quality['offenses_with_no_light_within_radius'] = int(table[f'lights_within_{RADIUS_FT}ft'].eq(0).sum())
    quality['nibrs_source_sha256'] = json.loads(MANIFEST.read_text(encoding='utf-8'))['nibrs']['sha256']
    QUALITY.parent.mkdir(parents=True, exist_ok=True)
    QUALITY.write_text(json.dumps(quality, indent=2) + '\n', encoding='utf-8')
    return table


def import_lights(csv_path, rows_updated_at=None):
    raw = pd.read_csv(csv_path, dtype='string', keep_default_na=False, na_values=[''])
    lights, quality = parse_lights(raw)
    info = describe_source(csv_path)
    quality = dict(dataset_id=DATASET_ID, source_filename=info['filename'], source_bytes=info['bytes'],
                   source_sha256=info['sha256'], source_rows_updated_at=rows_updated_at,
                   imported_at=f'{datetime.now(timezone.utc):%Y-%m-%d}', radius_ft=RADIUS_FT,
                   distance_method=f'Local planar projection in US survey feet centred on {LAT0}, {LON0}; '
                                   'scale error under 0.4% across the city', **quality)
    LIGHTS.parent.mkdir(parents=True, exist_ok=True)
    lights.to_parquet(LIGHTS, index=False, compression='zstd')
    return lights, quality


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--download', action='store_true', help='download the current city file first')
    source.add_argument('--csv', type=Path, help='import this STLIGHT CSV')
    source.add_argument('--offenses-only', action='store_true',
                        help='recompute offense proximity from the committed streetlight parquet')
    args = parser.parse_args(argv)
    if args.offenses_only:
        lights = pd.read_parquet(LIGHTS)
        quality = json.loads(QUALITY.read_text(encoding='utf-8'))
    else:
        updated = None
        if args.download:
            from .refresh import download, fetch_metadata
            updated = fetch_metadata(DATASET_ID).get('rowsUpdatedAt')
            csv_path = download(DATASET_ID, ROOT / f'data/raw/STLIGHT_{datetime.now(timezone.utc):%Y%m%d}.csv')
        else:
            csv_path = args.csv
        lights, quality = import_lights(csv_path, updated)
    table = write_proximity(lights, quality)
    none = quality['offenses_with_no_light_within_radius']
    print(f"{len(lights):,} streetlights; {len(table):,} offenses measured; {none:,} with no light within "
          f'{RADIUS_FT} ft.')


if __name__ == '__main__':
    main()
