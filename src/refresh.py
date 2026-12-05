"""Monthly data refresh. Run with python -m src.refresh [--csv PATH] [--force].

Downloads the newest LAPD NIBRS file, checks it, and only then makes it the approved
source: it rewrites data/source_manifest.json, reruns src.clean_data and
src.validate_phase2 unchanged, compares the result with the previous month, and
updates the README's data-scope numbers. Any failed check restores every file it
touched and exits nonzero, so the app keeps the last good data.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from .analysis import Filters, count_nighttime_offenses, load_processed
from .clean_data import describe_source
from .config import MANIFEST, PROCESSED, REPORTS, ROOT, SOURCE_COLUMNS, START_DATE
from .outages import PROXIMITY as OUTAGE_PROXIMITY, QUALITY as OUTAGE_QUALITY, REPORTS_FILE as OUTAGE_REPORTS
from .streetlights import PROXIMITY, QUALITY as LIGHTS_QUALITY

PORTAL = 'https://data.lacity.org/api/views/{}'
USER_AGENT = 'community-safety-resource-planner-refresh'
README = ROOT / 'README.md'
SUMMARY = ROOT / 'reports/refresh/latest.md'
BLOCK_START, BLOCK_END = '<!-- data-scope:start -->', '<!-- data-scope:end -->'

# Pass/fail limits. A new month adds rows and late reports shift old months a little;
# anything beyond these limits needs a person to look before it reaches the live app.
MIN_ROW_RATIO = 0.98           # new file keeps at least 98% of the previous rows
MAX_BAD_DATE_SHARE = 0.001     # at most 0.1% of rows with unparseable occurrence dates
MAX_DISTRICT_CHANGE = 0.02     # ranked district count within +/-2%
MIN_MAPPED_PERCENT = 99.0      # mapped coverage of qualifying nighttime offenses
MAX_OVERLAP_CHANGE = 0.03      # nighttime count over last month's window within +/-3%

# Every file the cleaning and validation steps write, plus the README and summary.
TOUCHED = [MANIFEST, PROCESSED, PROXIMITY, LIGHTS_QUALITY, OUTAGE_REPORTS, OUTAGE_PROXIMITY, OUTAGE_QUALITY,
           README, SUMMARY] + [REPORTS / name for name in (
    'data_quality.json', 'data_dictionary.csv', 'backend_validation.json', 'district_ranking.csv',
    'example_comparison_monthly.csv', 'offense_summary.csv', 'premise_summary.csv')]


class RefreshError(RuntimeError):
    """A check failed; the previous data stays in place."""


def fetch_metadata(dataset_id):
    request = urllib.request.Request(PORTAL.format(dataset_id) + '.json', headers={'User-Agent': USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)


def download(dataset_id, dest):
    url = PORTAL.format(dataset_id) + '/rows.csv?accessType=DOWNLOAD'
    request = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
    dest.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(request, timeout=600) as response, dest.open('wb') as f:
        shutil.copyfileobj(response, f, length=1 << 20)
    return dest


def precheck(info, previous):
    """Problems with a downloaded file before it is cleaned (empty list means it may proceed)."""
    problems = []
    if info['columns'] != SOURCE_COLUMNS:
        problems.append(f"columns differ from the approved schema: {info['columns']}")
    if info['data_rows'] < MIN_ROW_RATIO * previous['rows']:
        problems.append(f"row count fell from {previous['rows']:,} to {info['data_rows']:,}")
    return problems


def drift_problems(old_quality, old_validation, quality, validation, overlap_nighttime):
    """Problems comparing the new cleaned results with last month's (empty list means pass)."""
    problems = []
    if pd.Timestamp(quality['maximum_offense_date']) < pd.Timestamp(old_quality['maximum_offense_date']):
        problems.append(f"data ends earlier than before ({quality['maximum_offense_date']} < "
                        f"{old_quality['maximum_offense_date']})")
    bad_dates = quality['invalid_or_missing_dates'] / max(quality['processed_rows'], 1)
    if bad_dates > MAX_BAD_DATE_SHARE:
        problems.append(f"{quality['invalid_or_missing_dates']:,} rows have unparseable occurrence dates "
                        f'({bad_dates:.1%}); the source date format may have changed')
    change = abs(validation['districts'] - old_validation['districts']) / old_validation['districts']
    if change > MAX_DISTRICT_CHANGE:
        problems.append(f"district count changed from {old_validation['districts']:,} to {validation['districts']:,}")
    if quality['qualifying_mapped_percentage'] < MIN_MAPPED_PERCENT:
        problems.append(f"mapped coverage fell to {quality['qualifying_mapped_percentage']:.2f}%")
    old_night = old_quality['qualifying_nighttime_records']
    if abs(overlap_nighttime - old_night) / old_night > MAX_OVERLAP_CHANGE:
        problems.append(f'nighttime offenses through {old_quality["maximum_offense_date"][:10]} changed from '
                        f'{old_night:,} to {overlap_nighttime:,} (more than {MAX_OVERLAP_CHANGE:.0%})')
    return problems


def long_date(value):
    t = pd.Timestamp(value)
    return f'{t:%B} {t.day}, {t.year}'


def readme_block(quality, active_districts):
    in_scope = quality['processed_rows'] - quality['records_before_2025'] - quality['invalid_or_missing_dates']
    start = long_date(START_DATE)
    return (
        f"- **No random sample or row limit.** The app loads all {quality['processed_rows']:,} cleaned offense rows.\n"
        f"- **Date subset:** metrics use offenses that occurred from {start} through\n"
        f"  {long_date(quality['maximum_offense_date'])} ({in_scope:,} rows). Older records stay in the file but never\n"
        f"  enter the metrics or the app's date range.\n"
        f"- **Default results:** {quality['qualifying_nighttime_records']:,} nighttime offenses (18:00 through 05:59) "
        f"across {active_districts:,}\n"
        f"  reporting districts. Of those offenses, {quality['qualifying_mapped_nighttime_records']:,} have valid map "
        f"coordinates.\n")


def replace_block(text, block):
    head, start, rest = text.partition(BLOCK_START)
    _, end, tail = rest.partition(BLOCK_END)
    if not start or not end:
        raise RefreshError('README is missing the data-scope markers')
    return f'{head}{BLOCK_START}\n{block}{BLOCK_END}{tail}'


def top_districts(n=10):
    ranking = pd.read_csv(REPORTS / 'district_ranking.csv', dtype={'RPT Dist No': 'string'})
    return ranking, list(ranking['RPT Dist No'].head(n))


def summary(old, new, old_top, new_top, streetlight_note, outage_note=''):
    rows = [('Source file', old['source']['filename'], new['source']['filename']),
            ('Rows', f"{old['processed_rows']:,}", f"{new['processed_rows']:,}"),
            ('Data through', old['maximum_offense_date'][:10], new['maximum_offense_date'][:10]),
            ('Nighttime offenses', f"{old['qualifying_nighttime_records']:,}", f"{new['qualifying_nighttime_records']:,}"),
            ('Mapped nighttime offenses', f"{old['qualifying_mapped_nighttime_records']:,}",
             f"{new['qualifying_mapped_nighttime_records']:,}"),
            ('Mapped coverage', f"{old['qualifying_mapped_percentage']:.2f}%", f"{new['qualifying_mapped_percentage']:.2f}%")]
    table = '\n'.join(f'| {a} | {b} | {c} |' for a, b, c in rows)
    entered = [code for code in new_top if code not in old_top]
    left = [code for code in old_top if code not in new_top]
    return (f"# Monthly data refresh, {datetime.now(timezone.utc):%Y-%m-%d}\n\n"
            'Automatic update of the LAPD NIBRS source. Every check in `src/refresh.py` and the cleaning '
            'validation passed. The monthly workflow merges this only if the test suite also passes; a '
            'local run is not merged.\n\n'
            f'| | Before | After |\n| --- | --- | --- |\n{table}\n\n'
            f"**Top 10 districts now:** {', '.join(new_top)}\n\n"
            f"- Entered the top 10: {', '.join(entered) or 'none'}\n"
            f"- Left the top 10: {', '.join(left) or 'none'}\n\n"
            f'**Streetlights:** {streetlight_note}\n'
            + (f'\n**311 outage reports:** {outage_note}\n' if outage_note else ''))


def streetlight_status(manifest):
    entry = manifest['streetlights']
    try:
        updated = fetch_metadata(entry['dataset_id']).get('rowsUpdatedAt')
    except Exception as exc:  # noqa: BLE001 - a streetlight check never blocks the NIBRS refresh
        return f'could not check the streetlight dataset ({exc}).'
    if updated == entry['source_rows_updated_at']:
        return f"no change to the city streetlight dataset ({entry['dataset_id']})."
    when = datetime.fromtimestamp(updated, timezone.utc).date() if updated else 'unknown date'
    return (f"the city published a newer streetlight dataset ({entry['dataset_id']}, updated {when}). "
            'Review it before updating any streetlight layer.')


def refresh_outages():
    """Download current 311 outage reports; if that fails, recount from the saved copy.

    Offense IDs change with each NIBRS file, so the counts are always recomputed. A failed
    download never blocks the refresh; a failed recount does, like the streetlight step.
    """
    try:
        run('src.outages --download')
        q = json.loads(OUTAGE_QUALITY.read_text(encoding='utf-8'))
        return f"downloaded {q['kept']:,} streetlight repair requests ({q['open']:,} open) from MyLA311."
    except RefreshError as exc:
        run('src.outages --offenses-only')
        first = str(exc).splitlines()[0]
        return f'could not download new 311 data ({first}); counts use the previous download.'


def github_output(**values):
    path = os.environ.get('GITHUB_OUTPUT')
    if path:
        with open(path, 'a', encoding='utf-8') as f:
            f.writelines(f'{k}={v}\n' for k, v in values.items())


def run(module):
    """Run a step in a fresh interpreter so it reads the updated manifest."""
    result = subprocess.run([sys.executable, '-m', *module.split()], cwd=ROOT, capture_output=True, text=True)
    if result.returncode:
        raise RefreshError(f'{module} failed:\n{result.stdout[-2000:]}\n{result.stderr[-4000:]}')


# The dashboard's own startup check (schema, types, invariants, hash). Cleaning and validation
# can pass while the app still refuses to load, as the first real refresh showed.
DASHBOARD_CHECK = 'src.dashboard.check_load'


def apply(csv_path, info, manifest, source_updated):
    """Make csv_path the approved source and rebuild; restore everything if any check fails."""
    old_quality = json.loads((REPORTS / 'data_quality.json').read_text(encoding='utf-8'))
    old_validation = json.loads((REPORTS / 'backend_validation.json').read_text(encoding='utf-8'))
    _, old_top = top_districts()
    backup = Path(tempfile.mkdtemp(prefix='refresh-backup-'))
    saved = {path: backup / str(i) for i, path in enumerate(TOUCHED) if path.exists()}
    for path, copy in saved.items():
        shutil.copy2(path, copy)
    try:
        manifest['nibrs'].update(filename=info['filename'], bytes=info['bytes'], sha256=info['sha256'],
                                 rows=info['data_rows'], source_rows_updated_at=source_updated,
                                 downloaded_at=f'{datetime.now(timezone.utc):%Y-%m-%d}')
        MANIFEST.write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
        run('src.clean_data')
        run('src.validate_phase2')
        run('src.streetlights --offenses-only')
        outage_note = refresh_outages()
        run(DASHBOARD_CHECK)
        quality =json.loads((REPORTS / 'data_quality.json').read_text(encoding='utf-8'))
        validation = json.loads((REPORTS / 'backend_validation.json').read_text(encoding='utf-8'))
        overlap = count_nighttime_offenses(load_processed(), Filters(end=old_quality['maximum_offense_date'][:10]))
        problems = drift_problems(old_quality, old_validation, quality, validation, overlap)
        if problems:
            raise RefreshError('Drift checks failed:\n- ' + '\n- '.join(problems))
        ranking, new_top = top_districts()
        active = int(ranking['Nighttime reported offenses'].gt(0).sum())
        README.write_text(replace_block(README.read_text(encoding='utf-8'), readme_block(quality, active)),
                          encoding='utf-8')
        SUMMARY.parent.mkdir(parents=True, exist_ok=True)
        SUMMARY.write_text(summary(old_quality, quality, old_top, new_top, streetlight_status(manifest),
                                   outage_note),
                           encoding='utf-8')
        return quality
    except BaseException:
        for path, copy in saved.items():
            shutil.copy2(copy, path)
        for path in TOUCHED:
            if path not in saved and path.exists():
                path.unlink()
        raise
    finally:
        shutil.rmtree(backup, ignore_errors=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--csv', type=Path, help='use this local CSV instead of downloading')
    parser.add_argument('--force', action='store_true', help='download even if the portal shows no update')
    args = parser.parse_args(argv)
    manifest = json.loads(MANIFEST.read_text(encoding='utf-8'))
    previous = manifest['nibrs']
    source_updated = previous['source_rows_updated_at']
    if args.csv:
        csv_path = args.csv
    else:
        source_updated = fetch_metadata(previous['dataset_id']).get('rowsUpdatedAt')
        if source_updated == previous['source_rows_updated_at'] and not args.force:
            print('No update: the portal shows no new NIBRS data since the last refresh.')
            return github_output(changed='false')
        name = f"LAPD_NIBRS_Offenses_Dataset_{datetime.now(timezone.utc):%Y%m%d}.csv"
        print(f'Downloading {previous["dataset_id"]} to data/raw/{name} ...', flush=True)
        csv_path = download(previous['dataset_id'], ROOT / 'data/raw' / name)
    info = describe_source(csv_path)
    if info['sha256'] == previous['sha256']:
        print('No change: the downloaded file is identical to the approved source.')
        return github_output(changed='false')
    problems = precheck(info, previous)
    if problems:
        raise RefreshError('Pre-checks failed:\n- ' + '\n- '.join(problems))
    if csv_path.resolve().parent != (ROOT / 'data/raw').resolve():
        shutil.copy2(csv_path, ROOT / 'data/raw' / info['filename'])
    quality = apply(csv_path, info, manifest, source_updated)
    through = quality['maximum_offense_date'][:10]
    print(f'Refreshed: {quality["processed_rows"]:,} rows, data through {through}. Summary: '
          f'{SUMMARY.relative_to(ROOT).as_posix()}')
    github_output(changed='true', data_through=through, label=f'{datetime.now(timezone.utc):%Y-%m-%d}')


if __name__ == '__main__':
    try:
        main()
    except RefreshError as exc:
        print(f'Refresh stopped; the previous data is unchanged.\n{exc}', file=sys.stderr)
        sys.exit(1)
