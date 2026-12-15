"""Refresh the current season's results and upcoming Premier League fixtures.

    python -m pipeline.update [--db PATH] [--no-fixtures]

Idempotent: when Football-Data.co.uk has nothing new, the database file is not
modified at all, so a scheduled job can commit only when something changed.
"""

from __future__ import annotations

import argparse

from pipeline import config, db, sources


def update(db_path=None, fixtures: bool = True) -> int:
    start = config.current_season_start()
    label = config.season_label(start)
    conn = db.connect(db_path)
    try:
        results = sources.fetch_season(start)
        upcoming = sources.fetch_fixtures(start) if fixtures else []
        with conn:
            changed = db.upsert_results(conn, results)
            changed += db.upsert_fixtures(conn, upcoming)
            if changed:
                db.record_season(conn, label, config.season_url(start))
        print(f"{label}: {len(results)} played, {len(upcoming)} upcoming in fixtures file, "
              f"{changed} rows changed")
        return changed
    finally:
        conn.close()


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--db", help=f"SQLite path (default {config.DEFAULT_DB_PATH})")
    parser.add_argument("--no-fixtures", action="store_true", help="skip upcoming fixtures")
    args = parser.parse_args(argv)
    update(args.db, fixtures=not args.no_fixtures)


if __name__ == "__main__":
    main()
