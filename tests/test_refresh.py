"""Monthly refresh checks. No network: portal calls are replaced with fakes."""
import json
import shutil

import pandas as pd
import pytest

from src import config, refresh
from src.clean_data import clean_offenses, parse_dates
from src.config import MANIFEST, REPORTS, ROOT, SOURCE_COLUMNS


def quality():
    return json.loads((REPORTS / 'data_quality.json').read_text(encoding='utf-8'))


def validation():
    return json.loads((REPORTS / 'backend_validation.json').read_text(encoding='utf-8'))


# ------------------------------------------------------------------ date formats
def test_both_portal_date_formats_parse_to_the_same_timestamp():
    values = pd.Series(['2025 May 15 02:23:02 PM', '05/15/2025 02:23:02 PM', 'not a date', pd.NA], dtype='string')
    parsed = parse_dates(values)
    assert parsed[0] == parsed[1] == pd.Timestamp('2025-05-15 14:23:02')
    assert parsed[2:].isna().all()
    # Bug caught by the real Dec 1 download: the new format parsed at second precision, Parquet
    # stored it as ms and the dashboard's schema check refused to load. Both formats must give us.
    for one in (values[:1], values[1:2]):
        assert str(parse_dates(one).dtype) == 'datetime64[us]'


def test_new_export_format_cleans_like_the_original():
    def raw(date):
        row = dict.fromkeys(SOURCE_COLUMNS, pd.NA)
        row.update({'UniqueNIBRNo': '1', 'Date OCC': date, 'Date Rptd': date, 'Time OCC': '2200',
                    'RPT Dist No': '0182', 'LAT': '34.04', 'LON': '-118.26'})
        return pd.DataFrame([row], dtype='string')
    old, old_q = clean_offenses(raw('2025 Mar 02 12:00:00 AM'))
    new, new_q = clean_offenses(raw('03/02/2025 12:00:00 AM'))
    assert old['offense_date'][0] == new['offense_date'][0] == pd.Timestamp('2025-03-02')
    assert old_q['qualifying_nighttime_records'] == new_q['qualifying_nighttime_records'] == 1
    assert new_q['invalid_or_missing_dates'] == 0


# ------------------------------------------------------------------ manifest
def test_config_and_quality_report_follow_the_manifest():
    entry = json.loads(MANIFEST.read_text(encoding='utf-8'))['nibrs']
    assert config.EXPECTED_SHA256 == entry['sha256'] == quality()['source']['sha256']
    assert config.EXPECTED_ROWS == entry['rows'] == quality()['processed_rows']
    assert config.RAW.name == entry['filename'] == quality()['source']['filename']


# ------------------------------------------------------------------ pre-checks
PREVIOUS = {'rows': 1000}


def test_precheck_accepts_a_grown_file():
    assert refresh.precheck({'columns': list(SOURCE_COLUMNS), 'data_rows': 1050}, PREVIOUS) == []


def test_precheck_rejects_changed_columns_and_shrinking_files():
    renamed = ['date_occ' if c == 'Date OCC' else c for c in SOURCE_COLUMNS]
    problems = refresh.precheck({'columns': renamed, 'data_rows': 900}, PREVIOUS)
    assert len(problems) == 2
    assert 'columns differ' in problems[0] and 'row count fell' in problems[1]
    assert refresh.precheck({'columns': list(SOURCE_COLUMNS), 'data_rows': 980}, PREVIOUS) == []


# ------------------------------------------------------------------ drift checks
def drift(**changes):
    old_q, old_v = quality(), validation()
    later = pd.Timestamp(old_q['maximum_offense_date']) + pd.Timedelta(days=30)
    new_q = dict(old_q, maximum_offense_date=str(later))
    new_v = dict(old_v)
    overlap = old_q['qualifying_nighttime_records']
    for key, value in changes.items():
        if key == 'overlap':
            overlap = value
        elif key == 'districts':
            new_v['districts'] = value
        else:
            new_q[key] = value
    return refresh.drift_problems(old_q, old_v, new_q, new_v, overlap)


def test_drift_passes_a_normal_month_with_late_reports():
    assert drift(overlap=int(quality()['qualifying_nighttime_records'] * 1.02)) == []


@pytest.mark.parametrize('change,message', [
    ({'maximum_offense_date': '2020-01-01 00:00:00'}, 'ends earlier'),
    ({'invalid_or_missing_dates': 10_000}, 'date format may have changed'),
    ({'districts': 1000}, 'district count changed'),
    ({'qualifying_mapped_percentage': 95.0}, 'mapped coverage fell'),
    ({'overlap': 150_000}, 'nighttime offenses through'),
])
def test_drift_blocks_each_failure(change, message):
    problems = drift(**change)
    assert len(problems) == 1 and message in problems[0]


# ------------------------------------------------------------------ README block
def test_readme_block_reproduces_the_committed_numbers():
    ranking = pd.read_csv(REPORTS / 'district_ranking.csv', dtype={'RPT Dist No': 'string'})
    block = refresh.readme_block(quality(), int(ranking['Nighttime reported offenses'].gt(0).sum()))
    text = (ROOT / 'README.md').read_text(encoding='utf-8')
    assert f'{refresh.BLOCK_START}\n{block}{refresh.BLOCK_END}' in text


def test_replace_block_only_touches_the_marked_lines():
    text = f'intro\n{refresh.BLOCK_START}\nold\n{refresh.BLOCK_END}\noutro\n'
    assert refresh.replace_block(text, 'new\n') == f'intro\n{refresh.BLOCK_START}\nnew\n{refresh.BLOCK_END}\noutro\n'
    with pytest.raises(refresh.RefreshError):
        refresh.replace_block('no markers here', 'new\n')


# ------------------------------------------------------------------ main and rollback
def test_no_update_when_the_portal_has_not_changed(monkeypatch, tmp_path, capsys):
    entry = json.loads(MANIFEST.read_text(encoding='utf-8'))['nibrs']
    monkeypatch.setattr(refresh, 'fetch_metadata', lambda _id: {'rowsUpdatedAt': entry['source_rows_updated_at']})
    monkeypatch.setattr(refresh, 'download', lambda *a: pytest.fail('should not download'))
    out = tmp_path / 'github_output'
    monkeypatch.setenv('GITHUB_OUTPUT', str(out))
    refresh.main([])
    assert 'No update' in capsys.readouterr().out
    assert out.read_text() == 'changed=false\n'


def test_identical_file_is_not_a_change(monkeypatch, tmp_path, capsys):
    entry = json.loads(MANIFEST.read_text(encoding='utf-8'))['nibrs']
    monkeypatch.setattr(refresh, 'describe_source', lambda _p: {'sha256': entry['sha256']})
    refresh.main(['--csv', str(tmp_path / 'same.csv')])
    assert 'No change' in capsys.readouterr().out


def test_failed_rebuild_restores_every_file(monkeypatch, tmp_path):
    # Point the refresh at a copy of the repo's data files, then fail mid-rebuild.
    reports = tmp_path / 'reports'
    shutil.copytree(REPORTS, reports)
    manifest, readme = tmp_path / 'source_manifest.json', tmp_path / 'README.md'
    shutil.copy2(MANIFEST, manifest)
    shutil.copy2(ROOT / 'README.md', readme)
    touched = [manifest, readme, tmp_path / 'latest.md', reports / 'data_quality.json']
    monkeypatch.setattr(refresh, 'MANIFEST', manifest)
    monkeypatch.setattr(refresh, 'REPORTS', reports)
    monkeypatch.setattr(refresh, 'TOUCHED', touched)
    before = {p: p.read_bytes() for p in touched if p.exists()}

    def broken_clean(_module):
        (reports / 'data_quality.json').write_text('{"half": "written"}')
        raise refresh.RefreshError('src.clean_data failed')
    monkeypatch.setattr(refresh, 'run', broken_clean)

    info = {'filename': 'new.csv', 'bytes': 1, 'sha256': 'abc', 'data_rows': 1}
    with pytest.raises(refresh.RefreshError):
        refresh.apply(tmp_path / 'new.csv', info, json.loads(manifest.read_text()), 123)
    assert {p: p.read_bytes() for p in touched if p.exists()} == before
    assert not (tmp_path / 'latest.md').exists()
