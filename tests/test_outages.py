"""MyLA311 open streetlight outage reports: parsing, counting by hand, and isolation from the score."""
from pathlib import Path

import pandas as pd
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from src import outages as og
from src import streetlights as sl
from src.dashboard import outages as outages_view

APP = str(Path(__file__).resolve().parent.parent / 'app.py')


def raw(rows):
    base = dict.fromkeys(og.SOURCE_COLUMNS, pd.NA)
    return pd.DataFrame([dict(base, **r) for r in rows], dtype='string')


def case(n, status='Workorder Created', lat='34.05', lon='-118.25', created='2026-05-01T10:00:00.000'):
    return {'casenumber': f'{n:08d}', 'status': status, 'createddate': created,
            'geolocation__latitude__s': lat, 'geolocation__longitude__s': lon}


def test_open_means_not_closed_or_cancelled_and_new_statuses_count_as_open():
    status = pd.Series(['Workorder Created', 'New', 'In Progress', 'Closed', 'Closed Ext-Referred', 'Cancelled',
                        'Some Future Status', None], dtype='string')
    assert og.is_open(status).tolist() == [True, True, True, False, False, False, True, True]


def test_parse_drops_unlocated_and_outside_cases_and_counts_them():
    reports, q = og.parse_reports(raw([
        case(1), case(2, status='Closed'), case(3, lat=pd.NA), case(4, lat='36.0', lon='-120.0')]))
    assert list(reports['casenumber']) == ['00000001', '00000002']
    assert reports['open'].tolist() == [True, False]
    assert (q['source_rows'], q['kept'], q['dropped_no_location'], q['dropped_outside_box'], q['open']) == (4, 2, 1, 1, 1)
    assert not {'address', 'locator_gis_returned_address'} & set(reports.columns)  # no addresses stored


def test_parse_rejects_repeated_case_numbers_and_schema_changes():
    with pytest.raises(ValueError, match='repeated case numbers'):
        og.parse_reports(raw([case(1), case(1)]))
    with pytest.raises(ValueError, match='schema'):
        og.parse_reports(raw([case(1)]).rename(columns={'status': 'Status'}))


def test_bulk_import_hour_is_flagged_only_when_it_is_large():
    bulk = [case(n, created='2026-03-25T11:05:00.000') for n in range(og.BULK_MIN_CASES)]
    normal = [case(10_000 + n, created='2026-03-25T15:00:00.000') for n in range(3)]
    reports, q = og.parse_reports(raw(bulk + normal))
    assert q['bulk_import_cases'] == og.BULK_MIN_CASES and not reports['bulk_import'].tail(3).any()
    _, q_small = og.parse_reports(raw(normal))
    assert q_small['bulk_import_cases'] == 0


def test_count_within_is_inclusive_at_150_ft_and_ignores_160_ft():
    lat, lon = 34.05, -118.25
    reports_lat = [lat + 149.9 / sl.FT_PER_DEG_LAT, lat + 160 / sl.FT_PER_DEG_LAT, lat]
    reports_lon = [lon, lon, lon + 100 / sl.FT_PER_DEG_LON]
    assert og.count_within([lat, lat + 0.05], [lon, lon], reports_lat, reports_lon).tolist() == [2, 0]
    assert og.count_within([lat], [lon], [], []).tolist() == [0]


def test_district_counts_match_a_hand_count():
    prox = pd.Series([3, 0, 1, 0], index=pd.Index(['a', 'b', 'c', 'd'], name='UniqueNIBRNo'))
    outages = outages_view.Outages(prox, {})
    mapped = pd.DataFrame({'UniqueNIBRNo': ['a', 'b', 'c', 'd', 'not measured'],
                           'RPT Dist No': ['0101', '0101', '0202', '0202', '0202']})
    assert outages_view.near_counts(mapped, outages).to_dict() == {'0101': 1, '0202': 1}
    assert outages_view.near_counts(mapped, None).empty


# ------------------------------------------------------------------ app: context only, never the score
def overview(monkeypatch=None):
    at = AppTest.from_file(APP, default_timeout=300).run()
    assert not at.exception
    return at, at.dataframe[0].value


def test_score_and_ranks_are_identical_without_outage_reports(monkeypatch):
    _, with_outages = overview()
    assert with_outages[outages_view.OUTAGE_COLUMN].notna().all()
    st.cache_resource.clear()
    monkeypatch.setattr(outages_view, 'load', lambda: None)
    at, without = overview()
    st.cache_resource.clear()
    context = [outages_view.OUTAGE_COLUMN]
    pd.testing.assert_frame_equal(with_outages.drop(columns=context), without.drop(columns=context))
    assert without[outages_view.OUTAGE_COLUMN].isna().all()


# ------------------------------------------------------------------ monthly refresh
def test_refresh_falls_back_to_the_saved_311_copy_when_the_download_fails(monkeypatch):
    from src import refresh
    calls = []

    def fake_run(module):
        calls.append(module)
        if module == 'src.outages --download':
            raise refresh.RefreshError('src.outages --download failed:\nHTTP 503')
    monkeypatch.setattr(refresh, 'run', fake_run)
    note = refresh.refresh_outages()
    assert calls == ['src.outages --download', 'src.outages --offenses-only']
    assert 'previous download' in note


def test_refresh_stops_when_the_311_recount_also_fails(monkeypatch):
    from src import refresh

    def always_fails(module):
        raise refresh.RefreshError(f'{module} failed')
    monkeypatch.setattr(refresh, 'run', always_fails)
    with pytest.raises(refresh.RefreshError, match='offenses-only'):
        refresh.refresh_outages()


def test_open_reports_are_a_map_layer_that_starts_visible():
    import json
    from src.dashboard import mapping
    at = AppTest.from_file(APP, default_timeout=300).run()
    assert not at.exception
    spec = next(c.proto.spec for c in at.get('plotly_chart')
                if '"scattermap"' in c.proto.spec and mapping.LEGEND_OFFENSES in c.proto.spec)
    fig = json.loads(spec)
    layers = {t.get('name'): t for t in fig['data']}
    assert layers[mapping.LEGEND_OUTAGES].get('visible', True) is True
    assert 'casenumber' not in spec and 'Open streetlight repair request' in spec
    assert fig['layout']['map']['domain']['x'] == [0, 1]  # colorbar sits under the map, not beside it
