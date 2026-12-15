"""Download and parse Football-Data.co.uk CSVs.

Format notes (checked against every season 1993-94 to 2026-27):
* Dates are dd/mm/yy in older files and dd/mm/yyyy in newer ones; some seasons mix them.
* A kick-off ``Time`` column exists from 2019-20 onward.
* 1993-94 and 1994-95 have full-time scores only (no half-time or match stats).
* Most files are ASCII/UTF-8 (newer ones with a BOM); 2004-05 is Latin-1.
* Files can end with blank or comma-only rows, and old files have unnamed columns.
* ``HxG``/``AxG`` (expected goals) appear from 2026-27 onward.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import time
import urllib.error
import urllib.request
from typing import Any

from pipeline import config
from pipeline.teams import canonical

USER_AGENT = "PremierLeagueELO-pipeline/1.0"

# Our column name -> Football-Data.co.uk column(s), first non-empty wins.
_INT_FIELDS: dict[str, tuple[str, ...]] = {
    "home_goals": ("FTHG", "HG"),
    "away_goals": ("FTAG", "AG"),
    "ht_home_goals": ("HTHG",),
    "ht_away_goals": ("HTAG",),
    "home_shots": ("HS",),
    "away_shots": ("AS",),
    "home_shots_on_target": ("HST",),
    "away_shots_on_target": ("AST",),
    "home_fouls": ("HF",),
    "away_fouls": ("AF",),
    "home_corners": ("HC",),
    "away_corners": ("AC",),
    "home_yellows": ("HY",),
    "away_yellows": ("AY",),
    "home_reds": ("HR",),
    "away_reds": ("AR",),
}
_FLOAT_FIELDS: dict[str, tuple[str, ...]] = {
    "home_xg": ("HxG",),
    "away_xg": ("AxG",),
    # Market-average 1X2 odds where available (2005-06 on), else one bookmaker.
    "odds_home": ("AvgH", "BbAvH", "B365H", "WHH", "GBH"),
    "odds_draw": ("AvgD", "BbAvD", "B365D", "WHD", "GBD"),
    "odds_away": ("AvgA", "BbAvA", "B365A", "WHA", "GBA"),
}
_TEXT_FIELDS: dict[str, tuple[str, ...]] = {
    "result": ("FTR", "Res"),
    "ht_result": ("HTR",),
    "referee": ("Referee",),
}


def download(url: str, retries: int = 4, timeout: float = 30.0) -> bytes:
    """GET ``url`` with simple exponential backoff."""
    last_error: Exception | None = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except (urllib.error.URLError, TimeoutError) as exc:
            last_error = exc
            if attempt < retries - 1:
                time.sleep(2**attempt)
    raise RuntimeError(f"Failed to download {url}: {last_error}")


def decode(raw: bytes) -> str:
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def parse_date(value: str) -> str:
    """'14/08/93' or '14/08/1993' -> '1993-08-14'."""
    value = value.strip()
    fmt = "%d/%m/%Y" if len(value.split("/")[-1]) == 4 else "%d/%m/%y"
    parsed = dt.datetime.strptime(value, fmt).date()
    # strptime maps yy 69-99 to 19xx and 00-68 to 20xx, which is right for 1993+.
    return parsed.isoformat()


def _first(row: dict[str, str], keys: tuple[str, ...]) -> str | None:
    for key in keys:
        value = (row.get(key) or "").strip()
        if value:
            return value
    return None


def _to_int(value: str | None) -> int | None:
    return None if value is None else int(float(value))


def _to_float(value: str | None) -> float | None:
    return None if value is None else float(value)


def _parse_row(row: dict[str, str], season: str) -> dict[str, Any]:
    match: dict[str, Any] = {
        "season": season,
        "date": parse_date(row["Date"]),
        "kickoff_time": _first(row, ("Time",)),
        "home_team": canonical(row["HomeTeam"]),
        "away_team": canonical(row["AwayTeam"]),
    }
    for field, keys in _INT_FIELDS.items():
        match[field] = _to_int(_first(row, keys))
    for field, keys in _FLOAT_FIELDS.items():
        match[field] = _to_float(_first(row, keys))
    for field, keys in _TEXT_FIELDS.items():
        match[field] = _first(row, keys)
    return match


def _rows(text: str):
    for row in csv.DictReader(io.StringIO(text)):
        if (row.get("HomeTeam") or "").strip() and (row.get("Date") or "").strip():
            yield row


def parse_results(text: str, season: str) -> list[dict[str, Any]]:
    """Parse one season's E0.csv into match dicts (only rows with a full-time score)."""
    matches = []
    for row in _rows(text):
        match = _parse_row(row, season)
        if match["home_goals"] is None or match["away_goals"] is None:
            continue
        matches.append(match)
    return matches


def parse_fixtures(text: str, season: str) -> list[dict[str, Any]]:
    """Parse fixtures.csv (all leagues) into unplayed Premier League match dicts."""
    fixtures = []
    for row in _rows(text):
        if (row.get("Div") or "").strip() != config.DIVISION:
            continue
        match = _parse_row(row, season)
        # The fixtures file has no score columns; make that explicit.
        for field in ("home_goals", "away_goals", "ht_home_goals", "ht_away_goals", "result", "ht_result"):
            match[field] = None
        fixtures.append(match)
    return fixtures


def fetch_season(start_year: int) -> list[dict[str, Any]]:
    text = decode(download(config.season_url(start_year)))
    return parse_results(text, config.season_label(start_year))


def fetch_fixtures(start_year: int) -> list[dict[str, Any]]:
    text = decode(download(config.FIXTURES_URL))
    return parse_fixtures(text, config.season_label(start_year))
