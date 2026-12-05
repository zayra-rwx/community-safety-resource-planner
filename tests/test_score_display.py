"""Score breakdown and the less dense layout (hallmark-streamlit audit fixes A1 to A4)."""
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from src.config import REPORTS
from src.dashboard import adapters, settings

APP = str(Path(__file__).resolve().parent.parent / 'app.py')


def row(**values):
    base = {'Nighttime reported offenses': 10, 'Frequency percentile': 0.5, 'Persistence percentile': 0.5,
            'Priority score': 50.0, 'Active months': 10, 'Eligible months': 21}
    return pd.Series({**base, **values})


def test_parts_add_up_to_every_committed_score():
    ranking = pd.read_csv(REPORTS / 'district_ranking.csv', dtype={'RPT Dist No': 'string'})
    parts = ranking.apply(adapters.score_parts, axis=1, result_type='expand')
    assert (parts['volume'] + parts['persistence'] - ranking['Priority score']).abs().max() < 1e-9
    assert parts['volume'].max() <= 60 + 1e-9 and parts['persistence'].max() <= 40 + 1e-9


def test_zero_offense_district_has_no_points():
    p = adapters.score_parts(row(**{'Nighttime reported offenses': 0, 'Frequency percentile': 0.2,
                                    'Persistence percentile': 0.1, 'Priority score': 0.0}))
    assert (p['volume'], p['persistence'], p['score']) == (0.0, 0.0, 0.0)
    assert 'not prioritized' in adapters.score_sentence(row(**{'Nighttime reported offenses': 0, 'Priority score': 0.0}))


def test_sentence_explains_shared_top_persistence_rank():
    r = row(**{'Frequency percentile': 1.0, 'Persistence percentile': 0.692, 'Priority score': 87.68,
               'Active months': 21, 'Eligible months': 21})
    text = adapters.score_sentence(r)
    assert '**Score 87.68**' in text and '**60.00** of 60' in text and '**27.68** of 40' in text
    assert 'tie on regularity' in text
    assert 'tie on regularity' not in adapters.score_sentence(row())


@pytest.fixture(scope='module')
def evidence_app():
    at = AppTest.from_file(APP, default_timeout=300).run()
    code = at.dataframe[0].value['RPT Dist No'].iloc[0].split(' · ')[0]
    at.selectbox(key='evidence_select').select(code).run()
    assert not at.exception
    return at


def test_overview_table_is_compact_until_all_columns_is_on():
    at = AppTest.from_file(APP, default_timeout=300).run()
    extra = ['Trend', 'Offenses with no listed light', 'Offenses near an open outage report']  # display-only context columns

    def shown():  # the data columns must still match
        columns = list(at.dataframe[0].value.columns)
        assert all(c in columns for c in extra)
        return [c for c in columns if c not in extra]
    assert shown() == settings.COMPACT_COLUMNS
    at.toggle(key='show_all_columns').set_value(True).run()
    assert not at.exception
    assert shown() == settings.DISPLAY_COLUMNS


def test_evidence_leads_with_four_figures_and_a_score_breakdown(evidence_app):
    labels = [m.label for m in evidence_app.metric]
    assert labels[3:7] == ['Rank', 'Priority score', 'Nighttime reported offenses', 'Months with offenses']
    assert any(m.value.startswith('**Score ') for m in evidence_app.markdown)
    assert any('Regularity' in c.proto.spec for c in evidence_app.get('plotly_chart'))


def test_percent_never_rounds_to_a_false_100_and_dates_have_one_format():
    from src.dashboard import charts
    assert charts.percent(0.9997) == '99.97%' and charts.percent(1.0) == '100.0%' and charts.percent(0.5) == '50.0%'
    assert charts.percent(0.0003) == '0.03%' and charts.percent(None) == 'N/A'
    assert adapters.fmt_date('2025-11-01') == 'Nov 1, 2025'
    assert adapters.period_label(pd.Timestamp('2025-11-01'), pd.Timestamp('2026-10-31')) == 'Nov 1, 2025 to Oct 31, 2026'


def test_evidence_shows_open_outages_and_compare_matches_the_overview_columns(evidence_app):
    assert any(m.label == 'Open outage within 150 ft' for m in evidence_app.metric)
    compare = next(df.value for df in evidence_app.dataframe
                   if 'Active months' in df.value.columns and 'Offenses near an open outage report' in df.value.columns)
    assert list(compare.columns) == settings.COMPACT_COLUMNS + ['Active months', 'Offenses with no listed light',
                                                                'Offenses near an open outage report']
