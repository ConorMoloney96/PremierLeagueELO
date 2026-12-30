"""Gather the facts for a data quality review, without changing anything.

    python -m pipeline.review [--db PATH] [--days N]

Prints a Markdown report on the current season: what arrived recently, every check re-run
over the saved matches, and saved results compared with a fresh download and with a second
source. It never writes to the database and always exits normally, whatever it finds.

The second source is openfootball (public domain). Volunteers update it, so it can be weeks
behind; the report says how much of the season it covers.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path
from typing import Any

import elo
from pipeline import checks, config, db, sources
from pipeline.teams import canonical

Match = dict[str, Any]

OPENFOOTBALL_URL = "https://raw.githubusercontent.com/openfootball/football.json/master/{season}/en.1.json"
# Stats the site or a future page relies on; a gap in recent matches means the source changed.
_COVERAGE = ("ht_home_goals", "referee", "home_shots", "home_corners", "home_xg", "odds_home")


def openfootball_url(start_year: int) -> str:
    return OPENFOOTBALL_URL.format(season=config.season_label(start_year))


def parse_openfootball(text: str, season: str) -> list[Match]:
    """Played matches from an openfootball season file, with our club names."""
    matches = []
    for m in json.loads(text)["matches"]:
        score = m.get("score")
        full_time = score.get("ft") if isinstance(score, dict) else score
        if not full_time:
            continue
        home, away = (canonical(m[t].removesuffix(" AFC").removesuffix(" FC")) for t in ("team1", "team2"))
        matches.append({"season": season, "date": m["date"], "home_team": home, "away_team": away,
                        "home_goals": full_time[0], "away_goals": full_time[1]})
    return matches


def compare(saved: list[Match], other: list[Match]) -> list[str]:
    """Differences in played results between the database and another source."""
    ours = {(m["home_team"], m["away_team"]): m for m in saved if m["home_goals"] is not None}
    findings = []
    for m in other:
        name = f"{m['home_team']} v {m['away_team']}"
        mine = ours.get((m["home_team"], m["away_team"]))
        theirs = f"{m['home_goals']}-{m['away_goals']}"
        if mine is None:
            findings.append(f"{name} ({m['date']}): {theirs} there, but we have no result")
            continue
        score = f"{mine['home_goals']}-{mine['away_goals']}"
        if score != theirs:
            findings.append(f"{name} ({mine['date']}): we have {score}, they have {theirs}")
        if mine["date"] != m["date"]:
            findings.append(f"{name}: we have it on {mine['date']}, they have {m['date']}")
    return findings


def _section(title: str, lines: list[str], empty: str) -> str:
    # Lines quote downloaded text, so keep each one on a single line.
    body = "\n".join(f"- {' '.join(line.split())}" for line in lines) if lines else empty
    return f"## {title}\n\n{body}\n"


def _compare_section(title: str, saved: list[Match], fetch) -> str:
    try:
        other = fetch()
    except Exception as exc:  # any unreadable source is a finding, not a reason to stop
        return _section(title, [f"could not be read: {exc}"], "")
    played = sum(m["home_goals"] is not None for m in saved)
    latest = max((m["date"] for m in other), default="none")
    coverage = f"{len(other)} results there, latest {latest}; {played} saved here."
    return f"{_section(title, compare(saved, other), 'No differences.')}\n{coverage}\n"


def report(db_path: str | Path | None = None, days: int = 7, today: dt.date | None = None) -> str:
    today = today or dt.date.today()
    start = config.current_season_start(today)
    season = config.season_label(start)
    path = Path(db_path or config.DEFAULT_DB_PATH)
    if not path.exists():
        raise SystemExit(f"No database at {path}")
    conn = db.connect(path)
    try:
        stored = db.all_matches(conn)
    finally:
        conn.close()
    saved = [m for m in stored if m["season"] == season]
    played = [m for m in saved if m["home_goals"] is not None]
    since = (today - dt.timedelta(days=days)).isoformat()
    recent = [m for m in played if m["date"] >= since]
    waiting = len(saved) - len(played)
    upcoming = [m for m in saved if m["home_goals"] is None and m["date"] >= today.isoformat()]

    findings = checks.Report()
    checks.check_season(stored, start, today, findings)

    history = elo.compute([m for m in stored if m["home_goals"] is not None]).history
    moves = sorted((r for r in history if r["is_home"] and r["season"] == season and r["date"] >= since),
                   key=lambda r: -abs(r["rating_after"] - r["rating_before"]))[:5]

    gaps = []
    for column in _COVERAGE:
        missing = sum(m[column] is None for m in recent)
        if missing:
            gaps.append(f"{column}: empty in {missing} of {len(recent)} recent matches")

    return "\n".join([
        f"# Data review facts, {season}, {today}\n",
        f"- {len(played)} results saved, latest {max((m['date'] for m in played), default='none')}\n"
        f"- {len(recent)} of them from the last {days} days\n"
        f"- {len(upcoming)} upcoming fixtures, and {waiting - len(upcoming)} past ones "
        "waiting for a result\n",
        _section("Checks that would block a refresh", findings.errors, "None."),
        _section("Warnings", findings.warnings, "None."),
        _compare_section("Compared with a fresh Football-Data.co.uk download", saved,
                         lambda: sources.fetch_season(start)),
        _compare_section("Compared with openfootball", saved, lambda: parse_openfootball(
            sources.decode(sources.download(openfootball_url(start))), season)),
        _section(f"Biggest rating moves in the last {days} days", [
            f"{r['team']} v {r['opponent']} ({r['date']}): {r['rating_after'] - r['rating_before']:+.1f}"
            for r in moves], "No matches."),
        _section("Missing match stats", gaps, "None."),
    ])


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--db", help=f"SQLite path (default {config.DEFAULT_DB_PATH})")
    parser.add_argument("--days", type=int, default=7, help="how far back 'recent' goes (default 7)")
    args = parser.parse_args(argv)
    print(report(args.db, args.days))


if __name__ == "__main__":
    main()
