"""Premier League match data pipeline.

Loads results from Football-Data.co.uk season CSVs into SQLite.

    python -m pipeline.build    # (re)load every season from 1993-94 to now
    python -m pipeline.update   # refresh the current season + upcoming fixtures

Read the data back with :func:`pipeline.db.load_matches`.
"""

from pipeline.db import load_matches

__all__ = ["load_matches"]
