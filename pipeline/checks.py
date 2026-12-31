"""Data quality checks, run on freshly downloaded data before it is saved.

Two levels:

* **Errors** block the refresh: nothing is written. They are for data that would
  put wrong results or ratings on the site.
* **Warnings** are reported but never block. They are for things that are unusual
  but can be real: postponements, long breaks, freak scores, odd match stats.

Row checks look only at rows that are new or differ from what is stored, so a row
that was accepted once (for example with ``--skip-checks``) is not flagged again.
Limits were set from every result since 1993-94; the records are noted beside them.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import os
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Any, Iterable

import elo
from pipeline import config, db

Match = dict[str, Any]

CLUBS = 20                  # clubs in a season
MAX_PROMOTED = 3            # clubs that were not in the previous season
MAX_GOALS = 10              # by one side; the record is 9
MAX_SCORE_CORRECTIONS = 3   # saved scores that may change in one refresh
MAX_MISSING_RESULTS = 5     # saved results that may vanish from the source file
OVERDUE_DAYS = 3            # results normally appear within two days
QUIET_DAYS = 21             # the longest ordinary break is 20 days
MAX_GAMES_BEHIND = 6        # most games in hand seen (January 2022)
MAX_MATCH_MOVE = 35.0       # rating points from one match; the record is 33.3
MAX_REFRESH_MOVE = 60.0     # rating points for one club in one refresh

# Highest believable value per side. These stats don't feed the ratings, so only warn.
_STAT_LIMITS = {
    "shots": 50, "shots_on_target": 30, "fouls": 40, "corners": 25,
    "yellows": 11, "reds": 5, "xg": 8,
}
_RESULT_COLUMNS = {"Div", "Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "FTR"}
_FIXTURE_COLUMNS = {"Div", "Date", "HomeTeam", "AwayTeam"}


@dataclass
class Report:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def publish(self) -> None:
        """Print the findings; on GitHub Actions also annotate the run and its summary."""
        for level, title, items in (
            ("error", "Data check failed", self.errors),
            ("warning", "Data check warning", self.warnings),
        ):
            if not items:
                continue
            # Messages quote downloaded text, so keep each one on a single line.
            items = [" ".join(i.split()) for i in items]
            for item in items:
                print(f"{title}: {item}")
            if os.environ.get("GITHUB_ACTIONS") == "true":
                body = "%0A".join(i.replace("%", "%25") for i in items)
                print(f"::{level} title={title}::{body}")
            if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
                with open(summary, "a", encoding="utf-8") as fh:
                    fh.write(f"### {title}\n\n" + "".join(f"- {i}\n" for i in items) + "\n")


class DataQualityError(Exception):
    """The downloaded data failed a blocking check; nothing was saved."""

    def __init__(self, report: Report):
        super().__init__("; ".join(report.errors))
        self.report = report


def _name(m: Match) -> str:
    return f"{m['home_team']} v {m['away_team']} ({m['date']})"


def _key(m: Match) -> tuple[str, str, str]:
    return m["season"], m["home_team"], m["away_team"]


def _clubs(matches: Iterable[Match]) -> set[str]:
    return {t for m in matches for t in (m["home_team"], m["away_team"])}


def _listed(items: Iterable[str], limit: int = 10) -> str:
    items = list(items)
    more = f" and {len(items) - limit} more" if len(items) > limit else ""
    return ", ".join(items[:limit]) + more


# --- The downloaded files ----------------------------------------------------

def check_results_file(text: str, report: Report) -> None:
    """Is this really the season's Premier League results file, with whole rows?"""
    reader = csv.DictReader(io.StringIO(text))
    if not _has_columns(reader, _RESULT_COLUMNS, "results", report):
        return
    unscored = []
    for row in reader:
        cell = {c: (row.get(c) or "").strip() for c in _RESULT_COLUMNS}
        if not any(v for c, v in cell.items() if c != "Div"):
            continue  # files can end with blank rows
        where = f"results file line {reader.line_num}"
        if cell["Div"] != config.DIVISION:
            report.errors.append(f"{where} is for division {cell['Div']!r}, not {config.DIVISION}")
            return  # the wrong file: one message is enough
        if not (cell["Date"] and cell["HomeTeam"] and cell["AwayTeam"]):
            report.errors.append(f"{where} has no date or club name")
        elif bool(cell["FTHG"]) != bool(cell["FTAG"]):
            report.errors.append(f"{where} has a score for only one side")
        elif not cell["FTHG"]:
            unscored.append(f"{cell['HomeTeam']} v {cell['AwayTeam']}")
    if unscored:
        report.warnings.append(f"no score yet in the results file for {_listed(unscored)}")


def check_fixtures_file(text: str, report: Report) -> None:
    # No Premier League rows is normal here: that happens in every break.
    _has_columns(csv.DictReader(io.StringIO(text)), _FIXTURE_COLUMNS, "fixtures", report)


def _has_columns(reader: csv.DictReader, required: set[str], kind: str, report: Report) -> bool:
    missing = sorted(required - set(reader.fieldnames or ()))
    if missing:
        report.errors.append(f"the {kind} file is empty or not the expected CSV "
                             f"(missing columns: {', '.join(missing)})")
    return not missing


# --- The matches in them -----------------------------------------------------

def check_matches(stored: list[Match], results: list[Match], fixtures: list[Match],
                  start_year: int, today: dt.date, report: Report) -> None:
    """Check parsed matches against each other and against everything already stored."""
    season = config.season_label(start_year)
    saved = {_key(m): m for m in stored if m["season"] == season}
    saved_played = {k: m for k, m in saved.items() if m["home_goals"] is not None}
    incoming = {_key(m): m for m in results}

    new_results = [m for m in results if _differs(m, saved.get(_key(m)), db.MATCH_COLUMNS)]
    new_fixtures = [
        m for m in fixtures
        if _key(m) not in saved_played and _key(m) not in incoming
        and _differs(m, saved.get(_key(m)), db.FIXTURE_COLUMNS)
    ]
    # The season as it would look after saving.
    merged = {**saved, **{_key(m): m for m in new_fixtures}, **incoming}
    played = [m for m in merged.values() if m["home_goals"] is not None]

    for m in new_results + new_fixtures:
        _check_schedule(m, start_year, report)
    for m in new_results:
        _check_result(m, today, report)
    _check_repeats(results, new_results, played, report)
    _check_clubs(stored, saved, new_results + new_fixtures, start_year, report)
    _check_against_saved(saved_played, incoming, report)
    _check_progress(merged, played, today, report)
    if new_results and not report.errors:
        others = [m for m in stored if m["season"] != season]
        _check_ratings(others + played, {_key(m) for m in new_results}, report)


def check_season(stored: list[Match], start_year: int, today: dt.date, report: Report) -> None:
    """Re-check a whole season that is already saved, including rows accepted earlier.

    Unlike :func:`check_matches` nothing counts as already seen, so findings that were
    warned about (or skipped) at the time show up again. Rating moves are left out: their
    limits are per refresh.
    """
    season = config.season_label(start_year)
    matches = [m for m in stored if m["season"] == season]
    played = [m for m in matches if m["home_goals"] is not None]
    for m in matches:
        _check_schedule(m, start_year, report)
    for m in played:
        _check_result(m, today, report)
    _check_repeats(played, played, played, report)
    _check_clubs([m for m in stored if m["season"] != season], {}, matches, start_year, report)
    _check_progress({_key(m): m for m in matches}, played, today, report)


def _differs(new: Match, old: Match | None, columns: Iterable[str]) -> bool:
    return old is None or any(new[c] != old[c] for c in columns)


def _outcome(home: int, away: int) -> str:
    return "H" if home > away else "A" if away > home else "D"


def _check_schedule(m: Match, start_year: int, report: Report) -> None:
    if m["home_team"] == m["away_team"]:
        report.errors.append(f"{_name(m)}: a club can't play itself")
    # 2019-20 ran to 26 July, so allow the whole of that month.
    if not f"{start_year}-07-01" <= m["date"] <= f"{start_year + 1}-07-31":
        report.errors.append(f"{_name(m)}: date is outside the {m['season']} season")


def _check_result(m: Match, today: dt.date, report: Report) -> None:
    name, hg, ag = _name(m), m["home_goals"], m["away_goals"]
    if m["date"] > today.isoformat():
        report.errors.append(f"{name}: has a result but is dated in the future")
    if not (0 <= hg <= MAX_GOALS and 0 <= ag <= MAX_GOALS):
        report.errors.append(f"{name}: impossible score {hg}-{ag}")
    if m["result"] != _outcome(hg, ag):
        report.errors.append(f"{name}: score {hg}-{ag} contradicts the result {m['result']!r}")

    ht_h, ht_a = m["ht_home_goals"], m["ht_away_goals"]
    if ht_h is not None and ht_a is not None:
        if not (0 <= ht_h <= hg and 0 <= ht_a <= ag):
            report.errors.append(f"{name}: half-time score {ht_h}-{ht_a} doesn't fit full time {hg}-{ag}")
        elif m["ht_result"] and m["ht_result"] != _outcome(ht_h, ht_a):
            report.errors.append(f"{name}: half-time score {ht_h}-{ht_a} contradicts "
                                 f"the half-time result {m['ht_result']!r}")

    for side in ("home", "away"):
        for stat, limit in _STAT_LIMITS.items():
            value = m[f"{side}_{stat}"]
            if value is not None and not 0 <= value <= limit:
                report.warnings.append(f"{name}: unlikely {side} {stat.replace('_', ' ')} of {value}")
        shots, on_target = m[f"{side}_shots"], m[f"{side}_shots_on_target"]
        if shots is not None and on_target is not None and on_target > shots:
            report.warnings.append(f"{name}: {side} side has more shots on target ({on_target}) "
                                   f"than shots ({shots})")
    if any(m[f"odds_{o}"] is not None and not m[f"odds_{o}"] > 1 for o in ("home", "draw", "away")):
        report.warnings.append(f"{name}: betting odds of 1 or less")


def _check_repeats(results: list[Match], new_results: list[Match], played: list[Match],
                   report: Report) -> None:
    first: dict[tuple, Match] = {}
    for m in results:
        if first.setdefault(_key(m), m) != m:
            report.errors.append(f"{_name(m)}: listed twice with different details")

    on_day: dict[tuple[str, str], set[tuple]] = defaultdict(set)
    for m in played:
        for club in (m["home_team"], m["away_team"]):
            on_day[club, m["date"]].add(_key(m))
    clashes = {(club, m["date"]) for m in new_results for club in (m["home_team"], m["away_team"])
               if len(on_day[club, m["date"]]) > 1}
    for club, date in sorted(clashes):
        report.errors.append(f"{club} have more than one result on {date}")


def _check_clubs(stored: list[Match], saved: dict, changed: list[Match], start_year: int,
                 report: Report) -> None:
    current = _clubs(saved.values())
    new = _clubs(changed) - current
    if not new:
        return
    everyone = current | new
    last_season = _clubs(m for m in stored if m["season"] == config.season_label(start_year - 1))
    promoted = everyone - last_season
    hint = "if this is a new spelling, add it to ALIASES in pipeline/teams.py"
    if len(everyone) > CLUBS:
        report.errors.append(f"unexpected club {_listed(sorted(new))}: that would make "
                             f"{len(everyone)} clubs this season; {hint}")
    elif last_season and len(promoted) > MAX_PROMOTED:
        report.errors.append(f"{len(promoted)} clubs weren't in last season's league "
                             f"({_listed(sorted(promoted))}), but only {MAX_PROMOTED} are promoted; {hint}")
    elif stored and (unseen := new - _clubs(stored)):
        report.warnings.append(f"first Premier League match on record for {_listed(sorted(unseen))}; {hint}")


def _check_against_saved(saved_played: dict, incoming: dict, report: Report) -> None:
    missing = [m for k, m in saved_played.items() if k not in incoming]
    if missing:
        level = (report.errors if len(missing) > MAX_MISSING_RESULTS or not incoming
                 else report.warnings)
        level.append(f"{len(missing)} saved results are missing from the results file: "
                     f"{_listed(map(_name, missing), 5)}")

    corrected = []
    for k, old in saved_played.items():
        new = incoming.get(k, old)
        before, after = ((m["home_goals"], m["away_goals"]) for m in (old, new))
        if before != after:
            corrected.append(f"{_name(new)} from {before[0]}-{before[1]} to {after[0]}-{after[1]}")
    if corrected:
        level = report.errors if len(corrected) > MAX_SCORE_CORRECTIONS else report.warnings
        level.append(f"{len(corrected)} saved scores changed: {_listed(corrected, 5)}")


def _check_progress(merged: dict, played: list[Match], today: dt.date, report: Report) -> None:
    """Missing and overdue matches. Postponements and breaks are real, so only warn."""
    cutoff = (today - dt.timedelta(days=OVERDUE_DAYS)).isoformat()
    overdue = [m for m in merged.values() if m["home_goals"] is None and m["date"] < cutoff]
    if overdue:
        report.warnings.append(f"{len(overdue)} matches still have no result more than {OVERDUE_DAYS} "
                               f"days after their date (postponed?): {_listed(map(_name, overdue))}")
    if not played:
        return

    latest = max(m["date"] for m in played)
    quiet = (today - dt.date.fromisoformat(latest)).days
    if quiet > QUIET_DAYS and len(played) < CLUBS * (CLUBS - 1):
        report.warnings.append(f"no results for {quiet} days (latest is {latest}) "
                               "and the season isn't finished")

    games = Counter(t for m in played for t in (m["home_team"], m["away_team"]))
    most = max(games.values())
    behind = sorted(t for t in _clubs(merged.values()) if most - games[t] > MAX_GAMES_BEHIND)
    if behind:
        report.warnings.append(f"more than {MAX_GAMES_BEHIND} games behind the club with most played, "
                               f"so results may be missing: {_listed(behind)}")


def _check_ratings(matches: list[Match], new: set[tuple], report: Report) -> None:
    """Odd ELO jumps caused by the new results. Shock results are real, so only warn."""
    total: Counter[str] = Counter()
    for row in elo.compute(matches).history:
        home, away = row["team"], row["opponent"]
        if not row["is_home"]:
            home, away = away, home
        if (row["season"], home, away) not in new:
            continue
        move = row["rating_after"] - row["rating_before"]
        total[row["team"]] += move
        if row["is_home"] and abs(move) > MAX_MATCH_MOVE:
            report.warnings.append(f"{home} v {away} ({row['date']}): moves ratings by "
                                   f"{abs(move):.0f} points, more than any match on record")
    for team, move in sorted(total.items()):
        if abs(move) > MAX_REFRESH_MOVE:
            report.warnings.append(f"{team}: rating moves {move:+.0f} points in one refresh")
