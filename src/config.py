import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# The approved source file's identity. The monthly refresh (src/refresh.py) rewrites
# this manifest only after a new download passes every check.
MANIFEST = ROOT / 'data/source_manifest.json'
_SOURCE = json.loads(MANIFEST.read_text(encoding='utf-8'))['nibrs']
RAW = ROOT / 'data/raw' / _SOURCE['filename']
PROCESSED = ROOT / 'data/processed/lapd_nibrs_offenses.parquet'
REPORTS = ROOT / 'reports/phase2'
START_DATE = '2025-01-01'
EXPECTED_BYTES = _SOURCE['bytes']
EXPECTED_SHA256 = _SOURCE['sha256']
EXPECTED_ROWS = _SOURCE['rows']
SOURCE_COLUMNS = [
    'CaseNo', 'UniqueNIBRNo', 'Date Rptd', 'Date OCC', 'Time OCC', 'AREA',
    'AREA NAME', 'RPT Dist No', 'TotalOffenseCount', 'Group', 'NIBR Code',
    'NIBR Description', 'Crime Against', 'Premise Cd', 'Premise Desc',
    'Weapon Used Cd', 'Weapon Desc', 'Status', 'Status Desc', 'TotalVictimCount',
    'Victim Shot', 'Domestic Violence Crime', 'Hate Crime', 'Gang-related Crime',
    'Transit-related Crime', 'Homeless-Victim Crime', 'Homeless-Suspect Crime',
    'Homeless-Arrestee Crime', 'LOCATION', 'LAT', 'LON',
]
DATE_FORMAT = '%Y %b %d %I:%M:%S %p'
# The portal's current CSV export writes 05/15/2025 02:23:02 PM; tried only where DATE_FORMAT fails.
DATE_FORMATS = (DATE_FORMAT, '%m/%d/%Y %I:%M:%S %p')
# Broad screening box, not an administrative boundary or geocoding verification.
LAT_BOUNDS = (33.5, 34.9)
LON_BOUNDS = (-118.9, -117.5)
FREQUENCY_WEIGHT = 0.60
PERSISTENCE_WEIGHT = 0.40
