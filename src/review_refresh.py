"""Facts for a data-refresh review: python -m src.review_refresh [--base REV] [--head REV] [--json].

Compares the committed reports at two git revisions (default: HEAD~1 and HEAD, i.e. the
refresh commit and the one before it): overall totals, the top-10 list, rank moves, and the
districts whose nighttime counts changed most. Pure facts, no interpretation; the
refresh-reviewer agent (.claude/agents/refresh-reviewer.md) writes the judgment on top.

Counts cover each revision's full analysis window, so a newer file normally has more
offenses because it covers more months. Per-district growth is compared with the overall
growth to find districts that changed unusually.
"""
import argparse
import io
import json
import subprocess
import sys

import pandas as pd

from .config import ROOT

RANKING = 'reports/phase2/district_ranking.csv'
QUALITY = 'reports/phase2/data_quality.json'
TOP = 10
WATCH = 25          # rank moves are reported for districts in either top 25
UNUSUAL_RATIO = 1.5  # a district growing 1.5x faster (or shrinking) relative to the city is flagged
MIN_COUNT = 100      # ignore tiny districts when flagging growth


def show(rev, path):
    """File contents at a git revision."""
    return subprocess.run(['git', 'show', f'{rev}:{path}'], cwd=ROOT, capture_output=True, text=True,
                          check=True, encoding='utf-8').stdout


def load(rev):
    ranking = pd.read_csv(io.StringIO(show(rev, RANKING)), dtype={'RPT Dist No': 'string'})
    return ranking, json.loads(show(rev, QUALITY))


def compare(old_rank, new_rank, old_q, new_q, top=TOP, watch=WATCH):
    """Facts comparing two refreshes. All inputs are the committed report tables."""
    keys = ['processed_rows', 'qualifying_nighttime_records', 'qualifying_mapped_nighttime_records',
            'qualifying_mapped_percentage', 'maximum_offense_date', 'invalid_or_missing_dates']
    totals = {k: (old_q.get(k), new_q.get(k)) for k in keys}
    totals['districts'] = (len(old_rank), len(new_rank))
    old_top = list(old_rank['RPT Dist No'].head(top))
    new_top = list(new_rank['RPT Dist No'].head(top))

    cols = ['RPT Dist No', 'AREA NAME', 'Rank', 'Nighttime reported offenses', 'Active months', 'Eligible months']
    both = old_rank[cols].merge(new_rank[cols], on='RPT Dist No', how='outer', suffixes=('_old', '_new'))
    in_watch = both['Rank_old'].le(watch) | both['Rank_new'].le(watch)
    moves = both.loc[in_watch & both['Rank_old'].ne(both['Rank_new'])].copy()
    moves['change'] = moves['Rank_old'] - moves['Rank_new']  # positive = moved up
    moves = moves.sort_values('Rank_new')

    city_growth = new_q['qualifying_nighttime_records'] / max(old_q['qualifying_nighttime_records'], 1)
    counts = both.dropna(subset=['Nighttime reported offenses_old', 'Nighttime reported offenses_new']).copy()
    counts['growth'] = counts['Nighttime reported offenses_new'] / counts['Nighttime reported offenses_old'].clip(lower=1)
    counts['relative'] = counts['growth'] / city_growth
    big = counts.loc[counts['Nighttime reported offenses_old'].ge(MIN_COUNT)]
    unusual = big.loc[big['relative'].ge(UNUSUAL_RATIO) | big['growth'].lt(1)].sort_values('relative', ascending=False)

    return dict(
        totals=totals, city_growth=city_growth,
        top_old=old_top, top_new=new_top,
        entered_top=[d for d in new_top if d not in old_top], left_top=[d for d in old_top if d not in new_top],
        rank_moves=moves[['RPT Dist No', 'AREA NAME_new', 'Rank_old', 'Rank_new', 'change']].to_dict('records'),
        unusual_growth=unusual[['RPT Dist No', 'AREA NAME_new', 'Nighttime reported offenses_old',
                                'Nighttime reported offenses_new', 'growth', 'relative']].to_dict('records'),
        new_districts=list(both.loc[both['Rank_old'].isna(), 'RPT Dist No']),
        gone_districts=list(both.loc[both['Rank_new'].isna(), 'RPT Dist No']),
    )


def markdown(facts, base, head):
    t = facts['totals']
    rows = [('Rows', *t['processed_rows']), ('Data through', *t['maximum_offense_date']),
            ('Nighttime offenses', *t['qualifying_nighttime_records']),
            ('Mapped nighttime offenses', *t['qualifying_mapped_nighttime_records']),
            ('Mapped coverage %', *t['qualifying_mapped_percentage']), ('Ranked districts', *t['districts']),
            ('Unparseable dates', *t['invalid_or_missing_dates'])]
    fmt = lambda v: f'{v:,.2f}' if isinstance(v, float) else (f'{v:,}' if isinstance(v, int) else str(v)[:10])
    out = [f'## Refresh facts: `{base}` → `{head}`', '', '| Measure | Before | After |', '| --- | --- | --- |']
    out += [f'| {name} | {fmt(a)} | {fmt(b)} |' for name, a, b in rows]
    out += ['', f"Citywide nighttime offenses grew x{facts['city_growth']:.3f} (longer window plus late reports).", '',
            f"**Top {TOP} before:** {', '.join(facts['top_old'])}", f"**Top {TOP} after:** {', '.join(facts['top_new'])}",
            f"- Entered: {', '.join(facts['entered_top']) or 'none'}", f"- Left: {', '.join(facts['left_top']) or 'none'}", '']
    out += [f'**Rank moves within the top {WATCH}:**' if facts['rank_moves'] else f'**No rank moves within the top {WATCH}.**']
    out += [f"- {m['RPT Dist No']} ({m['AREA NAME_new']}): {m['Rank_old']:.0f} → {m['Rank_new']:.0f}" for m in facts['rank_moves']]
    out += ['', f'**Unusual changes** (districts with at least {MIN_COUNT} offenses that grew {UNUSUAL_RATIO}x faster '
                f'than the city, or shrank):' if facts['unusual_growth'] else '**No unusual district changes.**']
    out += [f"- {u['RPT Dist No']} ({u['AREA NAME_new']}): {u['Nighttime reported offenses_old']:,.0f} → "
            f"{u['Nighttime reported offenses_new']:,.0f} (x{u['growth']:.2f}; {u['relative']:.2f}x the city)"
            for u in facts['unusual_growth']]
    out += ['', f"New districts: {', '.join(facts['new_districts']) or 'none'}. "
                f"Districts no longer present: {', '.join(facts['gone_districts']) or 'none'}."]
    return '\n'.join(out) + '\n'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--base', default='HEAD~1', help='revision before the refresh (default HEAD~1)')
    parser.add_argument('--head', default='HEAD', help='revision with the refresh (default HEAD)')
    parser.add_argument('--json', action='store_true', help='print JSON instead of Markdown')
    args = parser.parse_args(argv)
    old_rank, old_q = load(args.base)
    new_rank, new_q = load(args.head)
    facts = compare(old_rank, new_rank, old_q, new_q)
    sys.stdout.reconfigure(encoding='utf-8')
    print(json.dumps(facts, indent=2, default=str) if args.json else markdown(facts, args.base, args.head))


if __name__ == '__main__':
    main()
