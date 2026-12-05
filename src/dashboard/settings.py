"""Display labels, defaults and fixed text for the Phase 3 dashboard.

Paths, the analysis start date, coordinate bounds and score weights are reused
from ``src.config``; they are not redefined here.
"""
from ..config import (FREQUENCY_WEIGHT, LAT_BOUNDS, LON_BOUNDS, PERSISTENCE_WEIGHT,
                      PROCESSED, REPORTS, ROOT, START_DATE)

APP_TITLE = 'Community Safety Resource Planner: Streetlight Assessment'
APP_EYEBROW, APP_HEADLINE = APP_TITLE.split(': ')
HERO_QUESTION = 'Which districts get a lighting assessment first?'
APP_VERSION = '0.3.0-mvp'
PURPOSE = ('Compare recurring nighttime reported-offense patterns across LAPD reporting '
           'districts to decide which districts should receive on-site lighting assessments first.')
WARNING_TEXT = ('Reported-offense patterns and mapped streetlights identify places for further '
                'assessment. They do not establish that lighting conditions caused offenses or that '
                'additional lighting will reduce them.')
STREETLIGHT_TEXT = ('Listed streetlights (City of LA) and open 311 outage reports are shown beside the score, '
                    'never in it. The light list says where lights are, not whether they work.')
NIGHT_DEFINITION = ('Nighttime = recorded occurrence time 18:00 through 05:59 (valid HHMM only). '
                    'Recorded midnight (0000) is included and flagged separately.')

# Launch-required files (exactly these three).
QUALITY_PATH = REPORTS / 'data_quality.json'
DICTIONARY_PATH = REPORTS / 'data_dictionary.csv'
LAUNCH_FILES = (PROCESSED, QUALITY_PATH, DICTIONARY_PATH)

# Ranked-table contract (exact backend names).
DISPLAY_COLUMNS = ['Rank', 'RPT Dist No', 'AREA NAME', 'Priority score', 'Nighttime reported offenses',
                   'Active months', 'Eligible months', 'Persistence rate',
                   'Average monthly nighttime offenses', 'Recent nighttime offenses',
                   'Valid mapped nighttime offenses']
# Shown by default (hallmark-streamlit audit A3); "Show all columns" switches to DISPLAY_COLUMNS.
# Months active moved behind "All columns" (team, 2026-12) to make room for the streetlight context columns.
COMPACT_COLUMNS = ['Rank', 'RPT Dist No', 'Priority score', 'Nighttime reported offenses']
RANKED_COLUMNS = DISPLAY_COLUMNS + ['Frequency percentile', 'Persistence percentile',
                                    'Recent period start', 'Recent period end']
# Well-known places shown instead of 'near <street>' in district labels (display only).
PLACE_NAMES = {'1494': 'LAX and surroundings'}
COLUMN_LABELS = {'RPT Dist No': 'Reporting district', 'AREA NAME': 'Area'}

# Categorical filters: (Filters attribute, source column, sidebar label).
CATEGORY_FILTERS = [
    ('areas', 'AREA NAME', 'Areas'),
    ('districts', 'RPT Dist No', 'Reporting districts'),
    ('codes', 'NIBR Code', 'Offense codes'),
    ('descriptions', 'NIBR Description', 'Offense descriptions'),
    ('crime_against', 'Crime Against', 'Crime against (person, property or society)'),
    ('premises', 'Premise Desc', 'Premises'),
]

TOP_N_OPTIONS = ['5', '10', '20', 'All']
DEFAULT_TOP_N = '10'
DEFAULT_MIN_ACTIVE = 1

# Table sorts reorder T only; they never change membership, scores or ranks.
# Labels use the same words as the table's column headers.
SORT_OPTIONS = {
    'Rank (default)': ('Rank', True),
    'Score, high to low': ('Priority score', False),
    'Nighttime offenses, high to low': ('Nighttime reported offenses', False),
    '% of months with offenses, high to low': ('Persistence rate', False),
    'Recent offenses, high to low': ('Recent nighttime offenses', False),
    'Mapped offenses, high to low': ('Valid mapped nighttime offenses', False),
    'No listed light, high to low': ('Offenses with no listed light', False),
    'Open outage, high to low': ('Offenses near an open outage report', False),
    'Reporting district, ascending': ('RPT Dist No', True),
}
DEFAULT_SORT = 'Rank (default)'

COMPARE_MIN, COMPARE_MAX = 2, 5
TOP_CATEGORIES = 10
OTHER_LABEL = 'Other (remaining categories)'

# Map generalization: display-only rounding of valid coordinates.
MAP_DECIMALS = 3
MAP_MAX_CELLS = 25000
MAP_VIEW_SHARE = 0.98  # share of offenses the opening map view is fitted to

SCORE_FORMULA = (f'Priority score = ({FREQUENCY_WEIGHT:.2f} x frequency percentile + '
                 f'{PERSISTENCE_WEIGHT:.2f} x persistence percentile) x 100; zero when a district has '
                 'zero nighttime reported offenses')
PERCENTILE_METHOD = ("Ascending average rank divided by the number of districts in the scoring universe "
                     "(pandas rank(method='average', pct=True))")
COORDINATE_RULE = (f'Valid coordinates: latitude {LAT_BOUNDS[0]} to {LAT_BOUNDS[1]} and longitude '
                   f'{LON_BOUNDS[0]} to {LON_BOUNDS[1]} inclusive (a broad LA-region screen, not a verified '
                   'city boundary). Missing, nonnumeric, zero or outside-box coordinates are invalid; those '
                   f'offenses still count in district metrics but never enter the map. Map cells round '
                   f'valid coordinates to {MAP_DECIMALS} decimal places for display only.')

DISTRICT_CODE_SHORT = ('First two digits of a district code are the LAPD area. "Near" is the most common street '
                       'recorded there, not an official name.')
ELIGIBLE_HELP = ('Totals count the districts that match your filters and minimum months. "Months in the period" '
                 'are the calendar months in the selected dates; "% of months with offenses" is the share of '
                 'them with at least one nighttime reported offense.')
DISTRICT_CODE_HELP = ('Reporting districts are numbered LAPD map units and have no names in the source data. '
                      'The first two digits are the LAPD area (0182 is in area 01, Central); the last two '
                      'identify a unit within it. Two-digit codes such as 06 are area-level entries. '
                      '"Near" in a district label is the most common street recorded for that district: a '
                      'landmark to help recognize it, not an official name or its full extent.')

# How zero counts and zero denominators are treated (rendered in Methods).
ZERO_RULES = [
    '**Months with no nighttime reports count as zero, not as missing.** Every calendar month in the selected '
    'period is kept for every district, so a quiet month lowers the % of months with offenses instead of being skipped.',
    '**Districts with zero nighttime reports stay in the ranking pool.** A district that only has daytime '
    'records still counts toward everyone else\'s percentiles, but its own priority score is 0. Because it has '
    'no months with offenses, the minimum-months setting (lowest value 1) keeps it out of the table, totals and '
    'district choices.',
    '**Zero denominators never divide.** With no months in the period, % of months with offenses and Avg/mo are '
    '0; mapped coverage with no nighttime offenses shows N/A instead of a percentage.',
    '**Recent offenses can be 0 for two reasons:** the district had none in the latest complete months, or the '
    'selected dates contain no complete month (shown as "No complete months").',
    '**Zero coordinates are invalid.** A latitude or longitude of 0 is treated like a missing location: the '
    'offense still counts for its district but never appears on the map.',
    '**An empty filter selection means zero records, not everything.** Untick "All" and choose nothing, and '
    'results show 0 rather than silently returning to the full data.',
    '**Source count columns are not used.** `TotalOffenseCount` and `TotalVictimCount` (which can be 0) are '
    'never summed; every count is distinct offense IDs.',
]

LIMITATIONS = [
    'The priority score separates the busiest districts mainly by nighttime volume: most of them had offenses '
    'every month, so they tie on regularity and earn nearly the same regularity points. Scores a point or '
    'less apart should be read as close to tied.',
    'Reported offenses are not the same as actual incidents; some offenses are never reported.',
    'Historical date anomalies (records back to 1800), reporting-system changes and reporting delays '
    'limit comparisons; the newest month may be partial and complete months may still receive late reports.',
    'The data refreshes on the 1st of each month when LAPD has published a newer file and every check '
    'passes, so counts and ranks can shift between months as new and late reports arrive.',
    'Locations are approximate source values. The coordinate box is only a broad screen, not a '
    'jurisdiction or geocoding check; some "valid" points lie far from their district (known issue, '
    'documented in the team audit). Spots to check leave those points out.',
    'Some reporting-district keys are two-digit area-level codes (01-21) with little or no mapped '
    'location; they are ranked as recorded (known issue, documented in the team audit).',
    'Recorded midnight (0000) may reflect a source convention for unknown times; it is kept as recorded '
    'and flagged, not inferred.',
    'Streetlights are listed assets from the city STLIGHT file, which has no outage, brightness or condition '
    'data. Open outage reports come from MyLA311 (2026 requests only; late-March to December 2025 requests are '
    'published without a location) and show where people reported a problem, not every outage. Distances are '
    'from hundred-block offense locations. Streetlight and outage figures are context only and never enter the '
    'priority score.',
    'No verified reporting-district population denominator exists, so no population-adjusted rates are shown.',
    'Rankings support assessment prioritization only. They are not predictions, danger labels or '
    'enforcement recommendations.',
]


def relative(path):
    """Repository-relative POSIX path for public messages (never a machine path)."""
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return path.name
