"""Loaders for the shared match schema.

Schema (one row per match): season, date (YYYY-MM-DD), home_team, away_team,
home_goals, away_goals. Blank goals mean the fixture is unplayed.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

FIELDS = ("season", "date", "home_team", "away_team", "home_goals", "away_goals")


def load_matches(path: str | Path) -> list[dict]:
    """Read matches from a .csv or .json file (a JSON list of row objects)."""
    path = Path(path)
    if path.suffix.lower() == ".json":
        with path.open(encoding="utf-8") as fh:
            rows = json.load(fh)
        if isinstance(rows, dict) and "matches" in rows:
            rows = rows["matches"]
    else:
        with path.open(newline="", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
    missing = [f for f in FIELDS if rows and f not in rows[0]]
    if missing:
        raise ValueError(f"{path}: missing columns {missing}; expected {list(FIELDS)}")
    return rows
