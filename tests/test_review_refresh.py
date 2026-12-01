"""Refresh-review facts: hand-built before/after tables with known answers."""
import pandas as pd

from src.review_refresh import compare, markdown


def ranking(rows):
    return pd.DataFrame(rows, columns=['Rank', 'RPT Dist No', 'AREA NAME', 'Nighttime reported offenses',
                                       'Active months', 'Eligible months']).astype({'RPT Dist No': 'string'})


def quality(nighttime, through='2026-09-19 00:00:00'):
    return dict(processed_rows=nighttime * 3, qualifying_nighttime_records=nighttime,
                qualifying_mapped_nighttime_records=nighttime, qualifying_mapped_percentage=100.0,
                maximum_offense_date=through, invalid_or_missing_dates=0)


OLD = ranking([(1, 'A', 'Central', 1000, 21, 21), (2, 'B', 'Pacific', 900, 21, 21), (3, 'C', 'Hollywood', 500, 20, 21),
               (4, 'D', 'Harbor', 200, 18, 21)])
NEW = ranking([(1, 'A', 'Central', 1100, 23, 23), (2, 'C', 'Hollywood', 1050, 23, 23), (3, 'B', 'Pacific', 990, 23, 23),
               (4, 'E', 'Mission', 150, 10, 23)])


def facts(top=2):
    return compare(OLD, NEW, quality(2600), quality(3290, '2026-11-14 00:00:00'), top=top)


def test_top_list_changes_and_rank_moves():
    f = facts()
    assert f['top_old'] == ['A', 'B'] and f['top_new'] == ['A', 'C']
    assert f['entered_top'] == ['C'] and f['left_top'] == ['B']
    moves = {m['RPT Dist No']: (m['Rank_old'], m['Rank_new'], m['change']) for m in f['rank_moves']}
    assert moves['C'] == (3, 2, 1) and moves['B'] == (2, 3, -1)
    assert 'A' not in moves  # unchanged rank is not a move


def test_unusual_growth_is_relative_to_the_city():
    f = facts()
    assert round(f['city_growth'], 4) == round(3290 / 2600, 4)
    unusual = [u['RPT Dist No'] for u in f['unusual_growth']]
    assert unusual == ['C']  # 500 -> 1050 is x2.1, about 1.66x the city's x1.27
    assert 'A' not in unusual and 'B' not in unusual


def test_new_and_gone_districts_and_markdown():
    f = facts()
    assert f['new_districts'] == ['E'] and f['gone_districts'] == ['D']
    text = markdown(f, 'old', 'new')
    assert '| Data through | 2026-09-19 | 2026-11-14 |' in text
    assert '- Entered: C' in text and '- Left: B' in text
    assert 'C (Hollywood): 500 → 1,050' in text
