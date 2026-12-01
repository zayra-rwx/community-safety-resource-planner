"""Run the dashboard's startup data checks without Streamlit: python -m src.dashboard.check_load.

Exits nonzero with the same named error the app would show.
"""
import sys

from .loading import load_bundle
from .validation import DataError


def main():
    try:
        bundle = load_bundle()
    except DataError as err:
        print(f'{err.title}: {err.public_message}', file=sys.stderr)
        sys.exit(1)
    print(f"Dashboard data loads: {bundle.meta['rows']:,} rows, data through {bundle.meta['data_through']}.")


if __name__ == '__main__':
    main()
