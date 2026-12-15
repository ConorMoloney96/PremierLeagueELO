"""Paths, URLs and season helpers."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = REPO_ROOT / "data" / "premier_league.db"

BASE_URL = "https://www.football-data.co.uk"
DIVISION = "E0"  # Football-Data.co.uk code for the Premier League
FIRST_SEASON_START = 1993  # 1993-94 is the first season Football-Data.co.uk covers


def season_label(start_year: int) -> str:
    """1993 -> '1993-94'."""
    return f"{start_year}-{(start_year + 1) % 100:02d}"


def season_code(start_year: int) -> str:
    """1993 -> '9394', 2026 -> '2627' (the code used in Football-Data.co.uk URLs)."""
    return f"{start_year % 100:02d}{(start_year + 1) % 100:02d}"


def season_start_year(label: str) -> int:
    """'1993-94' -> 1993."""
    return int(label[:4])


def season_url(start_year: int) -> str:
    return f"{BASE_URL}/mmz4281/{season_code(start_year)}/{DIVISION}.csv"


FIXTURES_URL = f"{BASE_URL}/fixtures.csv"


def current_season_start(today: dt.date | None = None) -> int:
    """Seasons start in August; from July onward we treat the new season as current."""
    today = today or dt.date.today()
    return today.year if today.month >= 7 else today.year - 1


def all_season_starts(today: dt.date | None = None) -> list[int]:
    return list(range(FIRST_SEASON_START, current_season_start(today) + 1))
