"""Load every Premier League season from 1993-94 to the current one.

    python -m pipeline.build [--db PATH] [--from-season 1993] [--fresh]

Safe to re-run: rows are upserted, and unchanged rows are not rewritten.
"""

from __future__ import annotations

import argparse
import time

from pipeline import config, db, sources


def build(db_path=None, first_season: int = config.FIRST_SEASON_START, fresh: bool = False,
          pause: float = 1.0) -> None:
    if fresh and db_path is None:
        config.DEFAULT_DB_PATH.unlink(missing_ok=True)
    elif fresh:
        from pathlib import Path
        Path(db_path).unlink(missing_ok=True)

    conn = db.connect(db_path)
    try:
        seasons = [s for s in config.all_season_starts() if s >= first_season]
        total_changed = 0
        for i, start in enumerate(seasons):
            label = config.season_label(start)
            matches = sources.fetch_season(start)
            with conn:
                changed = db.upsert_results(conn, matches)
                if changed or not _season_recorded(conn, label):
                    db.record_season(conn, label, config.season_url(start))
            total_changed += changed
            print(f"{label}: {len(matches)} matches, {changed} rows changed")
            if pause and i < len(seasons) - 1:
                time.sleep(pause)  # be polite to football-data.co.uk
        if total_changed:
            conn.execute("VACUUM")  # compact; skipped on a no-op run so the file is untouched
    finally:
        conn.close()


def _season_recorded(conn, label: str) -> bool:
    return conn.execute("SELECT 1 FROM seasons WHERE season = ?", (label,)).fetchone() is not None


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--db", help=f"SQLite path (default {config.DEFAULT_DB_PATH})")
    parser.add_argument("--from-season", type=int, default=config.FIRST_SEASON_START,
                        help="first season's start year, e.g. 1993 for 1993-94")
    parser.add_argument("--fresh", action="store_true", help="delete the database first")
    args = parser.parse_args(argv)
    build(args.db, args.from_season, args.fresh)


if __name__ == "__main__":
    main()
