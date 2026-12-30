"""Refresh the current season's results and upcoming Premier League fixtures.

    python -m pipeline.update [--db PATH] [--no-fixtures] [--skip-checks]

The download is checked before anything is saved (see :mod:`pipeline.checks`). If a
blocking check fails the command exits with an error and the database is not modified.

Idempotent: when Football-Data.co.uk has nothing new, the database file is not
modified at all, so a scheduled job can commit only when something changed.
"""

from __future__ import annotations

import argparse
import datetime as dt

from pipeline import checks, config, db, sources


def update(db_path=None, fixtures: bool = True, skip_checks: bool = False,
           today: dt.date | None = None) -> int:
    """Refresh the database. Raises :class:`checks.DataQualityError` if the data looks wrong."""
    today = today or dt.date.today()
    start = config.current_season_start(today)
    label = config.season_label(start)
    report = checks.Report()

    def stop_on_errors() -> None:
        if report.errors and not skip_checks:
            raise checks.DataQualityError(report)

    results_text = sources.decode(sources.download(config.season_url(start)))
    checks.check_results_file(results_text, report)
    fixtures_text = ""
    if fixtures:
        fixtures_text = sources.decode(sources.download(config.FIXTURES_URL))
        checks.check_fixtures_file(fixtures_text, report)
    stop_on_errors()

    try:
        results = sources.parse_results(results_text, label)
        upcoming = sources.parse_fixtures(fixtures_text, label)
    except ValueError as exc:  # an unreadable date or number can't be saved, even with skip_checks
        report.errors.append(f"unreadable value in the downloaded data: {exc}")
        raise checks.DataQualityError(report) from exc

    conn = db.connect(db_path)
    try:
        checks.check_matches(db.all_matches(conn), results, upcoming, start, today, report)
        stop_on_errors()
        with conn:
            changed = db.upsert_results(conn, results)
            changed += db.upsert_fixtures(conn, upcoming)
            if changed:
                db.record_season(conn, label, config.season_url(start))
    finally:
        conn.close()
    report.publish()
    if report.errors:
        print("Checks failed but were skipped, so the data was saved anyway.")
    print(f"{label}: {len(results)} played, {len(upcoming)} upcoming in fixtures file, "
          f"{changed} rows changed")
    return changed


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--db", help=f"SQLite path (default {config.DEFAULT_DB_PATH})")
    parser.add_argument("--no-fixtures", action="store_true", help="skip upcoming fixtures")
    parser.add_argument("--skip-checks", action="store_true",
                        help="save the data even if a quality check fails")
    args = parser.parse_args(argv)
    try:
        update(args.db, fixtures=not args.no_fixtures, skip_checks=args.skip_checks)
    except checks.DataQualityError as exc:
        exc.report.publish()
        raise SystemExit("Nothing was saved. If the data is right, re-run with --skip-checks.")


if __name__ == "__main__":
    main()
