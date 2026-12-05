"""Presentation adapters: build U/E/T scopes, KPIs, compositions and evidence.

Every metric comes from ``src.analysis``. These functions only select, reorder,
sum or label rows returned by the backend; they never rescore or rerank.

Scope order (BUILD_SPEC section 9):
  U = ranked_districts(full data, F with districts=None)
  E = U restricted to the district selection D, then Active months >= threshold
  T = top N of E by original rank, then reordered by the user's table sort
"""
from dataclasses import replace

import pandas as pd

from ..analysis import (category_summary, compare_districts, eligible_months, monthly_counts, nighttime_offenses, ranked_districts, recent_period)
from ..config import FREQUENCY_WEIGHT, PERSISTENCE_WEIGHT
from . import settings


# ---------------------------------------------------------------- scopes
def scoring_universe(d, filters):
    """U: complete ranked return for F (district selection removed)."""
    return ranked_districts(d, replace(filters, districts=None))


def eligible_scope(universe, districts, min_active_months):
    """E: rows of U for D (None = all, () = none) with Active months >= threshold.

    Scores and ranks are carried over unchanged from U.
    """
    rows = universe if districts is None else universe.loc[universe['RPT Dist No'].isin(districts)]
    return rows.loc[rows['Active months'] >= int(min_active_months)].reset_index(drop=True)


def top_n_value(top_n):
    return None if str(top_n) == 'All' else int(top_n)


def district_sort_key(series):
    """Numeric district ascending, nonnumeric last, then source string (backend convention)."""
    numeric = pd.to_numeric(series, errors='coerce')
    return numeric.fillna(float('inf'))


def overview_rows(eligible, top_n, sort_label=settings.DEFAULT_SORT):
    """T: top N of E by original rank, then reordered by the user's sort only."""
    n = top_n_value(top_n)
    members = eligible.sort_values('Rank', kind='stable')
    members = members if n is None else members.head(n)
    column, ascending = settings.SORT_OPTIONS[sort_label]
    if column == 'RPT Dist No':
        ordered = members.assign(_num=district_sort_key(members['RPT Dist No'])).sort_values(
            ['_num', 'RPT Dist No'], kind='stable').drop(columns='_num')
    else:
        ordered = members.sort_values([column, 'Rank'], ascending=[ascending, True], kind='stable')
    return ordered.reset_index(drop=True)


def scope_ids(frame):
    """Explicit district ID tuple for record calls (``()`` when empty)."""
    return tuple(frame['RPT Dist No'].astype(str))


# ---------------------------------------------------------------- KPIs
def coverage(mapped, total):
    """Mapped / total, or None (display N/A) when there is no denominator."""
    return None if not total else mapped / total


def kpi_summary(eligible):
    """KPIs over E (before top-N): sums, row count, unweighted mean persistence."""
    total = int(eligible['Nighttime reported offenses'].sum()) if len(eligible) else 0
    mapped = int(eligible['Valid mapped nighttime offenses'].sum()) if len(eligible) else 0
    return dict(nighttime=total, districts=int(len(eligible)),
                mean_persistence=float(eligible['Persistence rate'].mean()) if len(eligible) else 0.0,
                mapped=mapped, coverage=coverage(mapped, total))


def headline(eligible, top_n):
    """The header's conclusions over E: how concentrated the top of the list is, how many are active every month.

    Sums and counts of returned rows only; ``top`` follows the table's Show setting (membership by rank).
    """
    total = int(eligible['Nighttime reported offenses'].sum()) if len(eligible) else 0
    n = top_n_value(top_n)
    members = eligible.sort_values('Rank', kind='stable')
    members = members if n is None else members.head(n)
    every = int((eligible['Active months'] == eligible['Eligible months']).sum()) if len(eligible) else 0
    return dict(top=len(members), top_share=coverage(int(members['Nighttime reported offenses'].sum()), total),
                every_month=every)


# ---------------------------------------------------------------- labels
def area_label(value):
    return 'Unknown' if value is None or pd.isna(value) or str(value).strip() == '' else str(value)


def district_label(code, area, rank=None, street=None):
    """'0182 · Central · near S Figueroa St (rank 1)'; two-digit codes are flagged as area-level (AUDIT-ZAYRA-02)."""
    level = ' · area-level code' if len(str(code)) < 4 else ''
    place = settings.PLACE_NAMES.get(str(code)) or (f'near {street}' if street else '')
    near = f' · {place}' if place else ''
    ranked = f' (rank {int(rank):,})' if rank is not None and not pd.isna(rank) else ''
    return f'{code} · {area_label(area)}{level}{near}{ranked}'


def district_names(frame, with_rank=False, streets=None):
    """District key -> display label for every row of a ranked frame."""
    ranks = frame['Rank'] if with_rank else [None] * len(frame)
    return {code: district_label(code, area, rank, (streets or {}).get(code))
            for code, area, rank in zip(frame['RPT Dist No'], frame['AREA NAME'], ranks)}


def district_streets(d):
    """Four-digit district key -> its most common recorded street, 2025 onward, for display labels.

    A recognition aid, not an official name. Block numbers are removed and
    intersections skipped; ties go to the alphabetically first street. Keep this
    out of map hover/custom data and exports.
    """
    scope = d.loc[d['in_analysis_scope'].fillna(False) & d['LOCATION'].notna() & d['RPT Dist No'].notna(),
                  ['RPT Dist No', 'LOCATION']]
    streets = scope['LOCATION'].astype(str).str.replace(r'^\d+(\s+\d+/\d+)?\s+', '', regex=True).str.strip()
    usable = (streets.str.contains('[A-Za-z]') & ~streets.str.contains('&')
              & scope['RPT Dist No'].astype(str).str.len().eq(4))
    counts = (pd.DataFrame({'district': scope['RPT Dist No'], 'street': streets})[usable]
              .groupby(['district', 'street']).size().rename('n').reset_index()
              .sort_values(['district', 'n', 'street'], ascending=[True, False, True])
              .drop_duplicates('district'))
    return dict(zip(counts['district'], counts['street']))


def zero_night_districts(universe):
    """Districts in U with no nighttime reported offenses: scored 0 and never in E (0 active months)."""
    return int(universe['Nighttime reported offenses'].eq(0).sum()) if len(universe) else 0


def recent_label(start, end):
    if start is None or pd.isna(start):
        return 'No complete months'
    return f'{pd.Timestamp(start):%b %d, %Y} - {pd.Timestamp(end):%b %d, %Y}'


def period_label(start, end):
    if start is None or end is None or pd.isna(start) or pd.isna(end) or pd.Timestamp(end) < pd.Timestamp(start):
        return 'No valid period'
    return f'{pd.Timestamp(start):%b %d, %Y} - {pd.Timestamp(end):%b %d, %Y}'


def partial_months(start, end):
    """Month starts only partly inside the selected dates (they still count as eligible months)."""
    if start is None or end is None or pd.isna(start) or pd.isna(end):
        return []
    start, end = pd.Timestamp(start).normalize(), pd.Timestamp(end).normalize()
    return [m for m in eligible_months(start, end) if m < start or m + pd.offsets.MonthEnd(0) > end]


def recent_for(d, filters):
    """Recent-period endpoints from dates/full-data availability only."""
    return recent_period(d, filters)


# ---------------------------------------------------------------- selection state
def reconcile(selected, choices):
    """Keep only selections still present in the current choices (order preserved)."""
    allowed = set(choices)
    return [s for s in selected if s in allowed]


def clamp_min_active(value, eligible_month_count):
    """Clamp the threshold to [1, eligible months]; None when the control must be disabled."""
    if not eligible_month_count:
        return None
    return max(1, min(int(value or 1), int(eligible_month_count)))


# ---------------------------------------------------------------- composition
def top_categories(summary, column, n=settings.TOP_CATEGORIES):
    """Top n rows in backend order plus one summed remainder row, with shares.

    The remainder label is distinct from any literal source label.
    """
    total = int(summary['nighttime_offenses'].sum()) if len(summary) else 0
    top = summary.head(n).copy()
    rest = summary.iloc[n:]
    top['is_remainder'] = False
    if len(rest):
        top = pd.concat([top, pd.DataFrame({column: [settings.OTHER_LABEL],
                                            'nighttime_offenses': [int(rest['nighttime_offenses'].sum())],
                                            'is_remainder': [True]})], ignore_index=True)
    top['share'] = top['nighttime_offenses'] / total if total else 0.0
    top['remaining_categories'] = [len(rest) if r else 0 for r in top['is_remainder']]
    return top.reset_index(drop=True)


# ---------------------------------------------------------------- evidence
def evidence(d, filters, district, universe):
    """All District Evidence inputs for one E district, from backend calls with F + (district,)."""
    f = replace(filters, districts=(district,))
    row = universe.loc[universe['RPT Dist No'].eq(district)]
    if row.empty:
        return None
    row = row.iloc[0]
    offenses = category_summary(d, 'NIBR Description', f)
    premises = category_summary(d, 'Premise Desc', f)
    return dict(
        row=row,
        monthly=monthly_counts(d, f),
        offenses=top_categories(offenses, 'NIBR Description'),
        premises=top_categories(premises, 'Premise Desc'),
        offense_categories=len(offenses),
        premise_categories=len(premises),
        coverage=coverage(int(row['Valid mapped nighttime offenses']), int(row['Nighttime reported offenses'])),
    )


def score_parts(row):
    """Split a returned priority score into its two weighted parts (display only; never rescored).

    volume + persistence equals the backend's Priority score, except that a district with zero
    nighttime offenses scores 0 by rule, so both parts are 0 there.
    """
    if int(row['Nighttime reported offenses']) == 0:
        volume = persistence = 0.0
    else:
        volume = 100 * FREQUENCY_WEIGHT * float(row['Frequency percentile'])
        persistence = 100 * PERSISTENCE_WEIGHT * float(row['Persistence percentile'])
    return dict(volume=volume, volume_max=100 * FREQUENCY_WEIGHT, persistence=persistence,
                persistence_max=100 * PERSISTENCE_WEIGHT, score=float(row['Priority score']),
                frequency_pct=float(row['Frequency percentile']), persistence_pct=float(row['Persistence percentile']))


def score_sentence(row):
    """Plain-language reading of score_parts for one district."""
    p = score_parts(row)
    if p['score'] == 0:
        return 'Score 0: no nighttime reported offenses in this selection, so the district is not prioritized.'
    active, eligible = int(row['Active months']), int(row['Eligible months'])
    text = (f"**Score {p['score']:.1f}** = **{p['volume']:.1f}** of {p['volume_max']:.0f} points for nighttime "
            f"volume (percentile {p['frequency_pct']:.0%}; 100% is the busiest) + **{p['persistence']:.1f}** of "
            f"{p['persistence_max']:.0f} points for persistence (percentile {p['persistence_pct']:.0%}; active "
            f"{active} of {eligible} months).")
    if active == eligible and p['persistence_pct'] < 0.99:
        text += (' Many districts are also active every month and they share the top persistence rank, so a '
                 'perfect record earns only part of the 40 points.')
    return text


def evidence_sentence(row, period, label=None):
    """Deterministic, non-causal summary sentence built from returned values."""
    count = int(row['Nighttime reported offenses'])
    active, eligible = int(row['Active months']), int(row['Eligible months'])
    noun = 'offense' if count == 1 else 'offenses'
    label = label or f"{row['RPT Dist No']} ({area_label(row['AREA NAME'])})"
    return (f"Reporting district {label} had {count:,} "
            f"nighttime reported {noun} during {period}, with at least one in {active} of {eligible} "
            f"eligible calendar months. It holds original rank {int(row['Rank']):,} among all districts "
            "after non-district filters. This describes reported-offense patterns only, not lighting conditions.")


# ---------------------------------------------------------------- comparison
def comparison(d, filters, chosen, eligible):
    """compare_districts for 2-5 chosen E districts; raises ValueError otherwise."""
    chosen = list(dict.fromkeys(chosen))
    if not settings.COMPARE_MIN <= len(chosen) <= settings.COMPARE_MAX:
        raise ValueError(f'Choose {settings.COMPARE_MIN} to {settings.COMPARE_MAX} districts.')
    outside = set(chosen) - set(eligible['RPT Dist No'])
    if outside:
        raise ValueError('Comparison districts must come from the eligible display scope.')
    return compare_districts(d, chosen, filters)


# ---------------------------------------------------------------- map
def mapped_records(d, filters, district_ids):
    """Qualifying mapped nighttime records for an explicit district tuple (backend call)."""
    return nighttime_offenses(d, replace(filters, districts=tuple(district_ids)), mapped_only=True)


def worklist_monthly(d, filters, district_ids):
    """Monthly nighttime counts, zero months included, for the table's trend lines (backend call)."""
    if not district_ids:
        return pd.DataFrame(columns=['RPT Dist No', 'offense_month', 'nighttime_offenses'])
    return monthly_counts(d, replace(filters, districts=tuple(district_ids)))
