"""Streetlight proximity: geometry, hand-checked distances, isolation from the score, app wiring."""
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from src import streetlights as sl
from src.dashboard import streetlights as lights_view

APP = str(Path(__file__).resolve().parent.parent / 'app.py')
R_FT = 6371008.8 / (1200 / 3937)  # mean Earth radius in US survey feet


def haversine_ft(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (math.sin((p2 - p1) / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 2 * R_FT * math.asin(math.sqrt(a))


def raw(rows):
    base = dict.fromkeys(sl.SOURCE_COLUMNS, pd.NA)
    return pd.DataFrame([dict(base, **r) for r in rows], dtype='string')


# ------------------------------------------------------------------ geometry and parsing
@pytest.mark.parametrize('lat,lon', [(33.75, -118.28), (34.05, -118.25), (34.30, -118.45), (34.20, -118.60)])
def test_local_feet_match_great_circle_within_one_foot_across_the_city(lat, lon):
    for dlat, dlon in [(150 / sl.FT_PER_DEG_LAT, 0), (0, 150 / sl.FT_PER_DEG_LON), (100 / sl.FT_PER_DEG_LAT, 100 / sl.FT_PER_DEG_LON)]:
        xy = sl.to_feet([lat, lat + dlat], [lon, lon + dlon])
        planar = float(np.hypot(*(xy[1] - xy[0])))
        assert abs(planar - haversine_ft(lat, lon, lat + dlat, lon + dlon)) < 1.0


def test_parse_drops_bad_and_outside_points_and_counts_them():
    lights, q = sl.parse_lights(raw([
        {'the_geom': 'POINT (-118.25 34.05)', 'SLID': '1', 'STATUS': 'AsBuilt'},
        {'the_geom': 'POINT (-118.26 34.06)', 'SLID': '2', 'STATUS': 'Energized'},
        {'the_geom': 'POINT EMPTY', 'SLID': '3'},
        {'the_geom': 'POINT (-120.00 36.00)', 'SLID': '4'},
    ]))
    assert list(lights['SLID']) == ['1', '2']
    assert (q['source_rows'], q['kept'], q['dropped_bad_geometry'], q['dropped_outside_box']) == (4, 2, 1, 1)
    assert q['status_counts'] == {'AsBuilt': 1, 'Energized': 1}
    assert lights.loc[0, 'lat'] == 34.05 and lights.loc[0, 'lon'] == -118.25


def test_parse_rejects_repeated_slid_and_schema_changes():
    with pytest.raises(ValueError, match='repeated SLID'):
        sl.parse_lights(raw([{'the_geom': 'POINT (-118.25 34.05)', 'SLID': '1'},
                             {'the_geom': 'POINT (-118.26 34.06)', 'SLID': '1'}]))
    with pytest.raises(ValueError, match='schema'):
        sl.parse_lights(raw([{'the_geom': 'POINT (-118.25 34.05)', 'SLID': '1'}]).rename(columns={'SLID': 'slid'}))


# ------------------------------------------------------------------ proximity by hand
def test_proximity_counts_100_ft_but_not_160_ft():
    lat, lon = 34.05, -118.25
    lights_lat = [lat + 100 / sl.FT_PER_DEG_LAT, lat + 160 / sl.FT_PER_DEG_LAT, lat]
    lights_lon = [lon, lon, lon + 400 / sl.FT_PER_DEG_LON]
    nearest, within = sl.proximity([lat], [lon], lights_lat, lights_lon)
    assert abs(nearest[0] - 100) < 1 and within[0] == 1


def test_proximity_radius_is_inclusive_and_dark_offenses_count_zero():
    lat, lon = 34.05, -118.25
    nearest, within = sl.proximity([lat, lat + 0.05], [lon, lon], [lat + 149.9 / sl.FT_PER_DEG_LAT], [lon])
    assert within.tolist() == [1, 0]
    assert nearest[1] > 10_000


def test_district_summary_matches_a_hand_count():
    prox = pd.DataFrame({'UniqueNIBRNo': ['a', 'b', 'c', 'd'], 'nearest_light_ft': [20.0, 80.0, 200.0, 400.0],
                         sl_within(): [5, 2, 0, 0]}).set_index('UniqueNIBRNo')
    lights = lights_view.Lights(pd.DataFrame(), prox, {})
    mapped = pd.DataFrame({'UniqueNIBRNo': ['a', 'b', 'c', 'd', 'not measured']})
    s = lights_view.offense_summary(mapped, lights)
    assert s == {'offenses': 4, 'no_light': 2, 'no_light_share': 0.5, 'median_ft': 140.0}
    assert lights_view.offense_summary(mapped.iloc[:0], lights) is None
    assert lights_view.offense_summary(mapped, None) is None


def sl_within():
    return f'lights_within_{sl.RADIUS_FT}ft'


def test_map_lights_stay_in_the_view_box_and_are_capped(monkeypatch):
    points = pd.DataFrame({'SLID': ['in', 'edge', 'out'], 'lat': [34.05, 34.0615, 34.20], 'lon': [-118.25, -118.25, -118.25],
                           'STATUS': 'AsBuilt', 'LAMPA': '55W LED'})
    lights = lights_view.Lights(points, pd.DataFrame(), {})
    box = (34.04, 34.06, -118.26, -118.24)
    assert list(lights_view.lights_in_view(lights, box)['SLID']) == ['in', 'edge']
    monkeypatch.setattr(lights_view, 'MAX_MAP_LIGHTS', 1)
    assert list(lights_view.lights_in_view(lights, box)['SLID']) == ['in']


# ------------------------------------------------------------------ independent check on the real data
def test_committed_proximity_agrees_with_brute_force_great_circle():
    lights = lights_view.load()
    assert lights is not None
    d = pd.read_parquet(sl.PROCESSED, columns=['UniqueNIBRNo', 'LAT', 'LON', 'has_valid_coordinates'])
    sample = d.loc[d['has_valid_coordinates']].sample(8, random_state=576)
    lat2, lon2 = np.radians(lights.points['lat'].to_numpy()), np.radians(lights.points['lon'].to_numpy())
    for _, r in sample.iterrows():
        lat1, lon1 = math.radians(float(r['LAT'])), math.radians(float(r['LON']))
        a = np.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
        dist = 2 * R_FT * np.arcsin(np.sqrt(a))
        got = lights.proximity.loc[r['UniqueNIBRNo']]
        assert abs(dist.min() - got['nearest_light_ft']) < 1.0
        assert abs(int((dist <= sl.RADIUS_FT).sum()) - int(got[sl_within()])) <= 1  # a light exactly at 150 ft may round


def test_dashboard_imports_without_scipy():
    # Regression: the live app crashed on Streamlit Cloud with scipy missing, because the dashboard
    # imported src.streetlights, which imported scipy at module level. Only the pipeline needs scipy.
    import subprocess
    import sys
    code = ("import sys; sys.modules['scipy'] = None; sys.modules['scipy.spatial'] = None; "
            "import src.dashboard.streetlights, src.dashboard.check_load; print('ok')")
    result = subprocess.run([sys.executable, '-c', code], cwd=Path(APP).parent, capture_output=True, text=True)
    assert result.stdout.strip() == 'ok', result.stderr


# ------------------------------------------------------------------ app wiring
def overview_and_evidence(code=None):
    at = AppTest.from_file(APP, default_timeout=300).run()
    assert not at.exception
    table = at.dataframe[0].value.copy()
    code = code or table['RPT Dist No'].iloc[0].split(' · ')[0]
    at.selectbox(key='evidence_select').select(code).run()
    assert not at.exception
    return at, table, code


def test_streetlights_show_in_evidence_and_toggle_adds_a_map_layer():
    at, _, _ = overview_and_evidence()
    assert any(m.label.startswith('No listed light within') for m in at.metric)
    at.toggle(key='map_evidence_lights').set_value(True).run()
    assert not at.exception
    assert any('Listed streetlight' in c.proto.spec for c in at.get('plotly_chart'))


def test_score_and_ranks_are_identical_without_streetlights(monkeypatch):
    _, with_lights, code = overview_and_evidence()
    st.cache_resource.clear()
    monkeypatch.setattr(lights_view, 'load', lambda: None)
    at, without, _ = overview_and_evidence(code)
    st.cache_resource.clear()
    pd.testing.assert_frame_equal(with_lights, without)
    assert any('Streetlight data is unavailable' in i.value for i in at.info)
