"""Streetlight proximity: geometry, hand-checked distances, isolation from the score, app wiring."""
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from src import streetlights as sl
from src.dashboard import mapping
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


def test_map_lights_follow_the_offenses_not_the_map_centre():
    # Regression: lights were picked nearest the map centre, so a map over two far-apart areas
    # drew a disc of lights between them where there were no offenses.
    cells = pd.DataFrame({'lat': [34.050, 34.150], 'lon': [-118.250, -118.450], 'offenses': [50, 5]})
    points = pd.DataFrame({
        'SLID': ['busy', 'busy_edge', 'quiet', 'middle', 'far_out'],
        'lat': [34.0503, 34.0520, 34.1502, 34.1000, 34.0550],
        'lon': [-118.2502, -118.2480, -118.4498, -118.3500, -118.2500],
        'STATUS': 'AsBuilt', 'LAMPA': '55W LED'})
    lights = lights_view.Lights(points, pd.DataFrame(), {})
    near = lights_view.lights_near_offenses(lights, cells, decimals=3)
    assert set(near['SLID']) == {'busy', 'busy_edge', 'quiet'}  # 'middle' sits between areas; 'far_out' is 500 m off
    capped = lights_view.lights_near_offenses(lights, cells, decimals=3, cap=2)
    assert set(capped['SLID']) == {'busy', 'busy_edge'}  # over the cap, the busiest area's lights come first
    assert lights_view.lights_near_offenses(lights, cells.iloc[:0], decimals=3) is None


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


def evidence_map(at):
    # With a district selected the Overview map has the same title; District Evidence's map comes later.
    return [c.proto.spec for c in at.get('plotly_chart') if '"scattermap"' in c.proto.spec][-1]


def traces(spec):
    return {t.get('name'): t for t in json.loads(spec)['data']}


def test_evidence_map_layers_are_controlled_from_the_legend():
    at, _, _ = overview_and_evidence('1494')  # has both powered and unknown-power lights nearby
    assert any(m.label.startswith('No listed light within') for m in at.metric)
    assert not [w for w in at.toggle if w.key and w.key.startswith('map_')]  # no separate layer switches
    spec = evidence_map(at)
    layers = traces(spec)
    for name in (mapping.LEGEND_OFFENSES, mapping.LEGEND_POWERED, mapping.LEGEND_UNKNOWN, mapping.LEGEND_SPOTS):
        assert layers[name].get('showlegend') is True
        assert layers[name].get('visible', True) is True  # District Evidence starts with every layer on
    layout = json.loads(spec)['layout']
    assert layout['legend']['itemclick'] == 'toggle' and layout['legend']['itemdoubleclick'] == 'toggleothers'
    assert layout['uirevision'].startswith('map_evidence:')  # legend and view survive redraws, reset per district


def test_score_and_ranks_are_identical_without_streetlights(monkeypatch):
    _, with_lights, code = overview_and_evidence()
    st.cache_resource.clear()
    monkeypatch.setattr(lights_view, 'load', lambda: None)
    at, without, _ = overview_and_evidence(code)
    st.cache_resource.clear()
    # The table's "No listed light" column is streetlight context and is blank without the data; scores and ranks are not.
    context = [lights_view.NO_LIGHT_COLUMN]
    pd.testing.assert_frame_equal(with_lights.drop(columns=context, errors='ignore'),
                                  without.drop(columns=context, errors='ignore'))
    assert without[lights_view.NO_LIGHT_COLUMN].isna().all()
    assert any('Streetlight data is unavailable' in i.value for i in at.info)


# ------------------------------------------------------------------ spots to check
def spot_rows(rows):
    """rows: (id, lat, lon, month, location, premise, lights_within, nearest_ft)."""
    mapped = pd.DataFrame([r[:6] for r in rows], columns=['UniqueNIBRNo', 'LAT', 'LON', 'offense_month', 'LOCATION',
                                                         'Premise Desc'])
    mapped['offense_month'] = pd.to_datetime(mapped['offense_month'])
    prox = pd.DataFrame({'UniqueNIBRNo': [r[0] for r in rows], 'nearest_light_ft': [r[7] for r in rows],
                         sl_within(): [r[6] for r in rows]}).set_index('UniqueNIBRNo')
    return mapped, lights_view.Lights(pd.DataFrame(), prox, {})


def test_spots_group_dark_offenses_by_map_cell_and_rank_them():
    mapped, lights = spot_rows([
        ('a', 34.0501, -118.2501, '2025-01-01', '100 W 1st St', 'Street', 0, 300.0),
        ('b', 34.0502, -118.2502, '2025-02-01', '120 W 1st St', 'Street', 0, 200.0),
        ('c', 34.0503, -118.2503, '2025-02-01', 'Main St & 1st St', 'Sidewalk', 0, 250.0),
        ('d', 34.0601, -118.2601, '2025-03-01', '900 S Hope St', 'Parking Lot', 0, 400.0),
        ('e', 34.0602, -118.2602, '2025-03-01', '910 S Hope St', 'Parking Lot', 0, 500.0),
        ('f', 34.0501, -118.2501, '2025-04-01', '100 W 1st St', 'Street', 3, 40.0),   # lit: never counts
        ('g', 34.0701, -118.2701, '2025-05-01', '5 Lone Ave', 'Street', 0, 600.0),    # only 1 in its cell
    ])
    spots = lights_view.assessment_spots(mapped, lights, decimals=3)
    assert list(spots['Spot']) == [1, 2]
    first = spots.iloc[0]
    assert first['Near'] == 'W 1st St' and first['Offenses with no listed light'] == 3
    assert first['Months with these offenses'] == 2 and first['Median feet to nearest light'] == 250.0
    assert first['Most common premise'] == 'Street'
    assert spots.iloc[1]['Near'] == 'S Hope St' and spots.iloc[1]['Offenses with no listed light'] == 2
    assert not spots['Near'].str.contains(r'^\d').any()  # never a block number


def test_no_dark_offenses_gives_an_empty_table_not_an_error():
    mapped, lights = spot_rows([('a', 34.05, -118.25, '2025-01-01', '1 A St', 'Street', 2, 30.0)])
    assert lights_view.assessment_spots(mapped, lights, decimals=3).empty
    assert lights_view.assessment_spots(mapped, None, decimals=3) is None


def test_lax_shows_up_labelled_as_an_airport_not_a_street():
    # Real-data check found while building this: LAX terminals ("World Way") have no city-listed
    # streetlights because the airport lights itself. The premise column must make that visible.
    from src.analysis import load_processed, nighttime_offenses, Filters
    lights = lights_view.load()
    mapped = nighttime_offenses(load_processed(), Filters(districts=('1494',)), mapped_only=True)
    spots = lights_view.assessment_spots(mapped, lights, decimals=3)
    top = spots.iloc[0]
    assert top['Near'] == 'World Way'
    assert 'Airport' in top['Most common premise'] or 'Terminal' in top['Most common premise']


def test_evidence_shows_spots_and_numbers_them_on_the_map():
    at = AppTest.from_file(APP, default_timeout=300).run()
    at.selectbox(key='evidence_select').select('1494').run()
    assert not at.exception
    assert any('Spots to check on site' in m.value for m in at.markdown)
    table = next(df.value for df in at.dataframe if 'Near' in df.value.columns)
    assert 'lat' not in table.columns and len(table) >= 1
    specs = [c.proto.spec for c in at.get('plotly_chart')]
    assert any('"markers+text"' in s and 'Listed streetlight' in s for s in specs)  # spots and lights together


def test_overview_map_streetlight_layers_start_visible():
    at = AppTest.from_file(APP, default_timeout=300).run()
    assert not at.exception
    # The city map above the tabs has no legend layers; the overview map is the one with streetlights.
    spec = next(c.proto.spec for c in at.get('plotly_chart')
                if '"scattermap"' in c.proto.spec and mapping.LEGEND_OFFENSES in c.proto.spec)
    layers = traces(spec)
    assert layers[mapping.LEGEND_OFFENSES].get('visible', True) is True
    assert layers[mapping.LEGEND_POWERED]['visible'] is True
    assert layers[mapping.LEGEND_UNKNOWN]['visible'] is True


def test_only_energized_counts_as_powered():
    assert lights_view.power_label('Energized') == 'Powered (city record)'
    for code in ['AsBuilt', 'Not BSL Maintained', None, pd.NA, '']:
        assert lights_view.power_label(code) == 'Unknown'
    counts = {'AsBuilt': 210504, 'Energized': 9665, 'Not BSL Maintained': 1967, '(blank)': 1}
    assert lights_view.power_counts(counts) == {'Powered (city record)': 9665, 'Unknown': 212472}


def test_map_hover_says_unknown_power_for_asbuilt():
    points = pd.DataFrame({'SLID': ['1', '2'], 'lat': [34.05, 34.051], 'lon': [-118.25, -118.251],
                           'STATUS': ['AsBuilt', 'Energized'], 'LAMPA': ['55W LED', None]})
    cells = pd.DataFrame({'lat': [34.05], 'lon': [-118.25], 'offenses': [3], 'districts': [1],
                          'district_list': ['0182'], 'first_month': [pd.Timestamp('2025-01-01')],
                          'last_month': [pd.Timestamp('2025-03-01')]})
    from src.dashboard import mapping
    spec = mapping.map_figure(cells, 'Title', 'Period', lights=points).to_json()
    assert '"Unknown"' in spec and '"Powered (city record)"' in spec


def test_far_away_records_are_left_out_of_spots_as_location_errors():
    # Regression: two Downtown (0182) records geocoded near Santa Monica formed a false "spot 1".
    from src.analysis import load_processed, nighttime_offenses, Filters
    mapped = nighttime_offenses(load_processed(), Filters(start='2026-01-01', districts=('0182',)), mapped_only=True)
    misplaced = lights_view.likely_misplaced(mapped)
    assert mapped.loc[misplaced, 'LON'].min() < -118.4  # the Santa Monica-area records are caught
    assert misplaced.sum() < 0.02 * len(mapped)         # and almost nothing else
    spots = lights_view.assessment_spots(mapped, lights_view.load(), decimals=3)
    assert spots.empty or spots['lon'].between(-118.30, -118.22).all()
