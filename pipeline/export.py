"""Export matches to CSV in the shared schema.

    python -m pipeline.export OUT.csv [--db PATH] [--include-unplayed] [--all-columns]

Default columns: season, date, home_team, away_team, home_goals, away_goals.
"""

from __future__ import annotations

import argparse
import csv

from pipeline import config
from pipeline.db import load_matches


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("out")
    parser.add_argument("--db", help=f"SQLite path (default {config.DEFAULT_DB_PATH})")
    parser.add_argument("--include-unplayed", action="store_true")
    parser.add_argument("--all-columns", action="store_true")
    args = parser.parse_args(argv)
    rows = load_matches(args.db, include_unplayed=args.include_unplayed, all_columns=args.all_columns)
    if not rows:
        raise SystemExit("No matches in the database; run `python -m pipeline.build` first.")
    with open(args.out, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows)} matches to {args.out}")


if __name__ == "__main__":
    main()
