"""SQLite schema, writes and reads.

One row per Premier League match in ``matches``, unique on
(season, home_team, away_team) since each pairing is played once per season.
Unplayed fixtures have NULL goals.
"""

from __future__ import annotations

import datetime as dt
import sqlite3
from pathlib import Path
from typing import Any, Iterable

from pipeline.config import DEFAULT_DB_PATH

MATCH_COLUMNS: tuple[str, ...] = (
    "season", "date", "kickoff_time", "home_team", "away_team",
    "home_goals", "away_goals", "result",
    "ht_home_goals", "ht_away_goals", "ht_result", "referee",
    "home_shots", "away_shots", "home_shots_on_target", "away_shots_on_target",
    "home_fouls", "away_fouls", "home_corners", "away_corners",
    "home_yellows", "away_yellows", "home_reds", "away_reds",
    "home_xg", "away_xg", "odds_home", "odds_draw", "odds_away",
)
_KEY = ("season", "home_team", "away_team")

SCHEMA = """
CREATE TABLE IF NOT EXISTS matches (
    id                   INTEGER PRIMARY KEY,
    season               TEXT    NOT NULL,  -- '1993-94'
    date                 TEXT    NOT NULL,  -- ISO 'YYYY-MM-DD'
    kickoff_time         TEXT,              -- 'HH:MM' UK time, 2019-20 onward
    home_team            TEXT    NOT NULL,
    away_team            TEXT    NOT NULL,
    home_goals           INTEGER,           -- NULL = not played yet
    away_goals           INTEGER,
    result               TEXT CHECK (result IN ('H', 'D', 'A')),
    ht_home_goals        INTEGER,
    ht_away_goals        INTEGER,
    ht_result            TEXT,
    referee              TEXT,
    home_shots           INTEGER,
    away_shots           INTEGER,
    home_shots_on_target INTEGER,
    away_shots_on_target INTEGER,
    home_fouls           INTEGER,
    away_fouls           INTEGER,
    home_corners         INTEGER,
    away_corners         INTEGER,
    home_yellows         INTEGER,
    away_yellows         INTEGER,
    home_reds            INTEGER,
    away_reds            INTEGER,
    home_xg              REAL,
    away_xg              REAL,
    odds_home            REAL,              -- 1X2 odds: market average, else a single bookmaker (from 2000-01)
    odds_draw            REAL,
    odds_away            REAL,
    UNIQUE (season, home_team, away_team)
);
CREATE INDEX IF NOT EXISTS idx_matches_date ON matches (date);
CREATE INDEX IF NOT EXISTS idx_matches_home ON matches (home_team);
CREATE INDEX IF NOT EXISTS idx_matches_away ON matches (away_team);

CREATE TABLE IF NOT EXISTS seasons (
    season         TEXT PRIMARY KEY,
    source_url     TEXT NOT NULL,
    matches_played INTEGER NOT NULL,
    updated_at     TEXT NOT NULL            -- UTC time the season's data last changed
);

CREATE VIEW IF NOT EXISTS played_matches AS
    SELECT season, date, home_team, away_team, home_goals, away_goals
    FROM matches
    WHERE home_goals IS NOT NULL AND away_goals IS NOT NULL
    ORDER BY date, kickoff_time, id;
"""


def connect(db_path: str | Path | None = None) -> sqlite3.Connection:
    path = Path(db_path or DEFAULT_DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def _changed(cols: Iterable[str]) -> str:
    return " OR ".join(f"matches.{c} IS NOT excluded.{c}" for c in cols)


_NON_KEY = tuple(c for c in MATCH_COLUMNS if c not in _KEY)
_INSERT = (
    f"INSERT INTO matches ({', '.join(MATCH_COLUMNS)}) "
    f"VALUES ({', '.join(':' + c for c in MATCH_COLUMNS)}) "
    f"ON CONFLICT ({', '.join(_KEY)}) DO UPDATE SET "
)
# Results overwrite everything, but only when something differs, so a no-op
# refresh leaves the database file byte-for-byte unchanged.
_UPSERT_RESULT = (
    _INSERT
    + ", ".join(f"{c} = excluded.{c}" for c in _NON_KEY)
    + f" WHERE {_changed(_NON_KEY)}"
)
# Fixtures only refresh scheduling info, and never touch a match already played.
FIXTURE_COLUMNS = ("date", "kickoff_time", "referee", "odds_home", "odds_draw", "odds_away")
_UPSERT_FIXTURE = (
    _INSERT
    + ", ".join(f"{c} = excluded.{c}" for c in FIXTURE_COLUMNS)
    + f" WHERE matches.home_goals IS NULL AND ({_changed(FIXTURE_COLUMNS)})"
)


def upsert_results(conn: sqlite3.Connection, matches: list[dict[str, Any]]) -> int:
    """Insert or update played matches. Returns the number of rows changed."""
    before = conn.total_changes
    conn.executemany(_UPSERT_RESULT, matches)
    return conn.total_changes - before


def upsert_fixtures(conn: sqlite3.Connection, fixtures: list[dict[str, Any]]) -> int:
    """Insert or reschedule unplayed fixtures. Returns the number of rows changed."""
    before = conn.total_changes
    conn.executemany(_UPSERT_FIXTURE, fixtures)
    return conn.total_changes - before


def all_matches(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Every stored match, played or not, with the ``MATCH_COLUMNS``."""
    return [dict(r) for r in conn.execute(f"SELECT {', '.join(MATCH_COLUMNS)} FROM matches")]


def record_season(conn: sqlite3.Connection, season: str, source_url: str) -> None:
    played = conn.execute(
        "SELECT COUNT(*) FROM matches WHERE season = ? AND home_goals IS NOT NULL", (season,)
    ).fetchone()[0]
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    conn.execute(
        "INSERT INTO seasons (season, source_url, matches_played, updated_at) VALUES (?, ?, ?, ?) "
        "ON CONFLICT (season) DO UPDATE SET source_url = excluded.source_url, "
        "matches_played = excluded.matches_played, updated_at = excluded.updated_at",
        (season, source_url, played, now),
    )


def load_matches(
    db_path: str | Path | None = None,
    *,
    season: str | None = None,
    include_unplayed: bool = False,
    all_columns: bool = False,
) -> list[dict[str, Any]]:
    """Return matches in chronological order as dicts.

    By default each dict has: season, date, home_team, away_team, home_goals, away_goals,
    and only played matches are returned. ``include_unplayed`` adds upcoming fixtures
    (goals None); ``all_columns`` returns every column in the ``matches`` table.
    """
    cols = "*" if all_columns else "season, date, home_team, away_team, home_goals, away_goals"
    sql = f"SELECT {cols} FROM matches"
    where, params = [], []
    if not include_unplayed:
        where.append("home_goals IS NOT NULL AND away_goals IS NOT NULL")
    if season:
        where.append("season = ?")
        params.append(season)
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY date, kickoff_time, id"
    conn = connect(db_path)
    try:
        return [dict(r) for r in conn.execute(sql, params)]
    finally:
        conn.close()
