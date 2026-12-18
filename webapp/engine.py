"""Adapter between the web app and the data pipeline / ELO engine.

This is the only module that imports ``pipeline`` or ``elo``. Everything else
in the web app works on the plain data structures defined here, so a change in
either package's API only needs a change in this file.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Callable, Protocol


# A match row, as agreed with the pipeline and engine:
#   season "2024-25", date "YYYY-MM-DD", home_team, away_team,
#   home_goals / away_goals (int, or None for a fixture not yet played).
Match = dict

# A rating-history row, one per team per played match:
#   date, season, team, opponent, is_home, goals_for, goals_against,
#   rating_before, rating_after.
HistoryRow = dict

Probabilities = dict  # {"home": p, "draw": p, "away": p}


class Engine(Protocol):
    ratings: dict[str, float]
    history: list[HistoryRow]

    def predict(self, home_team: str, away_team: str) -> Probabilities: ...


@dataclass
class EngineOutput:
    ratings: dict[str, float]
    history: list[HistoryRow]
    predict: Callable[[str, str], Probabilities]


def default_db_path() -> str:
    return os.environ.get("PL_ELO_DB", "data/premier_league.db")


def load_matches(db_path: str | None = None) -> list[Match]:
    """All matches (played and, if the pipeline has them, upcoming)."""
    from pipeline import load_matches as _load  # type: ignore[import-not-found]

    return list(_load(db_path or default_db_path(), include_unplayed=True))


def run_engine(matches: list[Match]) -> EngineOutput:
    """Run the ELO engine over played matches."""
    import elo  # type: ignore[import-not-found]

    played = [m for m in matches if m.get("home_goals") is not None]
    result = elo.compute(played)
    return EngineOutput(
        ratings=dict(result.ratings),
        history=list(result.history),
        predict=result.predict,
    )
