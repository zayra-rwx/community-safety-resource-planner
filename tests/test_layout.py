"""Product redesign: top navigation, filter toolbar, no sidebar, state kept across sections."""
from pathlib import Path

import pandas as pd
from streamlit.testing.v1 import AppTest

from src.config import REPORTS

APP = str(Path(__file__).resolve().parent.parent / 'app.py')
SECTIONS = ['Priority Overview', 'District Evidence', 'Compare Districts', 'Methods & Data Quality']


def app():
    at = AppTest.from_file(APP, default_timeout=300).run()
    assert not at.exception
    return at


def go(at, section):
    at.button_group(key='page').set_value(section).run()
    assert not at.exception
    return at


def test_there_is_no_sidebar_and_every_section_renders():
    at = app()
    assert len(at.sidebar.children) == 0
    for section in SECTIONS:
        go(at, section)
        assert at.title[0].value  # each section leads with its question
        assert any('Not a causal finding' in c.value for c in at.caption)  # required note on every section


def test_rankings_match_the_validated_backend_output():
    at = app()
    shown = at.dataframe[0].value['RPT Dist No'].str.split(' · ').str[0].tolist()
    ranking = pd.read_csv(REPORTS / 'district_ranking.csv', dtype={'RPT Dist No': 'string'})
    assert shown == ranking['RPT Dist No'].head(len(shown)).tolist()
    assert at.metric[0].value == f"{int(ranking['Nighttime reported offenses'].sum()):,}"


def test_selections_survive_switching_sections():
    at = app()
    at.selectbox(key='top_n').set_value('20').run()
    go(at, 'District Evidence')
    at.selectbox(key='evidence_select').select('1494').run()
    go(at, 'Compare Districts')
    at.multiselect(key='compare_select').set_value(['0182', '1494']).run()
    go(at, 'Methods & Data Quality')
    go(at, 'Compare Districts')
    assert at.multiselect(key='compare_select').value == ['0182', '1494']
    go(at, 'District Evidence')
    assert at.selectbox(key='evidence_select').value == '1494'
    go(at, 'Priority Overview')
    assert at.selectbox(key='top_n').value == '20'
    assert len(at.dataframe[0].value) == 20


def test_advanced_filters_keep_their_values_and_are_listed_as_active():
    at = app()
    baseline = at.metric[0].value
    at.checkbox(key='all_premises').uncheck().run()
    premise = at.multiselect(key='sel_premises').options[0]
    at.multiselect(key='sel_premises').set_value([premise]).run()
    filtered = at.metric[0].value
    assert filtered != baseline
    go(at, 'Methods & Data Quality')
    go(at, 'Priority Overview')
    assert at.checkbox(key='all_premises').value is False
    assert at.multiselect(key='sel_premises').value == [premise]
    assert at.metric[0].value == filtered
    assert any('premises: 1 chosen' in c.value for c in at.caption)


def test_open_evidence_button_goes_to_the_selected_district():
    at = app()
    at.session_state['active_district'] = '0182'
    at.session_state['evidence_select'] = '0182'
    at.run()
    at.button(key='open_evidence').click().run()
    assert not at.exception
    assert at.button_group(key='page').value == 'District Evidence'
    assert at.selectbox(key='evidence_select').value == '0182'
