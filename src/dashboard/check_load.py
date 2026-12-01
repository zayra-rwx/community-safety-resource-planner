"""Run the dashboard's startup data checks without Streamlit: python -m src.dashboard.check_load.

Exits nonzero with the same named error the app would show, or if the streetlight
files fail to load or were built from a different NIBRS source than the one approved.
"""
import sys

from ..config import EXPECTED_SHA256
from . import streetlights
from .loading import load_bundle
from .validation import DataError


def main():
    try:
        bundle = load_bundle()
    except DataError as err:
        print(f'{err.title}: {err.public_message}', file=sys.stderr)
        sys.exit(1)
    lights = streetlights.load()
    if lights is None:
        print('Streetlight files could not be loaded (see log above).', file=sys.stderr)
        sys.exit(1)
    if lights.quality.get('nibrs_source_sha256') != EXPECTED_SHA256:
        print('Streetlight proximity was built from a different NIBRS source; rerun '
              'python -m src.streetlights --offenses-only.', file=sys.stderr)
        sys.exit(1)
    print(f"Dashboard data loads: {bundle.meta['rows']:,} rows, data through {bundle.meta['data_through']}; "
          f"{len(lights.points):,} streetlights, {len(lights.proximity):,} offenses measured.")


if __name__ == '__main__':
    main()
