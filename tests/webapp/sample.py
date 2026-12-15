"""Synthetic matches and a minimal stand-in ELO engine for web app tests.

Not real data and not the real engine: just enough to exercise the pages.
"""
from __future__ import annotations

import random
from datetime import date, timedelta

from webapp.engine import EngineOutput

TEAMS = [
    "Arsenal", "Aston Villa", "Brighton", "Chelsea", "Everton", "Liverpool",
    "Man City", "Man United", "Newcastle", "Nott'm Forest", "Tottenham", "West Ham",
]
PROMOTED = ["Ipswich", "Leicester"]


def sample_matches(seasons: int = 4, seed: int = 1) -> list[dict]:
    rng = random.Random(seed)
    strength = {t: rng.uniform(-0.6, 0.8) for t in TEAMS + PROMOTED}
    matches: list[dict] = []
    start_year = 2022
    for s in range(seasons):
        year = start_year + s
        season = f"{year}-{str(year + 1)[-2:]}"
        teams = TEAMS[:-2] + (PROMOTED if s % 2 else TEAMS[-2:])
        day = date(year, 8, 10)
        pairs = [(h, a) for h in teams for a in teams if h != a]
        rng.shuffle(pairs)
        final = s == seasons - 1
        for i, (h, a) in enumerate(pairs):
            when = day + timedelta(days=(i // 6) * 3)
            played = not (final and i >= len(pairs) * 2 // 3)
            hg = ag = None
            if played:
                hg = max(0, round(rng.gauss(1.5 + strength[h] - strength[a] / 2, 1.1)))
                ag = max(0, round(rng.gauss(1.1 + strength[a] - strength[h] / 2, 1.0)))
            matches.append({"season": season, "date": when.isoformat(), "home_team": h,
                            "away_team": a, "home_goals": hg, "away_goals": ag})
    return matches


def simple_engine(matches: list[dict], k: float = 20, home_adv: float = 60) -> EngineOutput:
    ratings: dict[str, float] = {}
    history: list[dict] = []
    for m in sorted(matches, key=lambda m: m["date"]):
        if m["home_goals"] is None:
            continue
        h, a = m["home_team"], m["away_team"]
        rh, ra = ratings.setdefault(h, 1500.0), ratings.setdefault(a, 1500.0)
        exp = 1 / (1 + 10 ** ((ra - rh - home_adv) / 400))
        hg, ag = m["home_goals"], m["away_goals"]
        score = 1.0 if hg > ag else 0.5 if hg == ag else 0.0
        delta = k * (score - exp)
        ratings[h], ratings[a] = rh + delta, ra - delta
        for team, opp, home, gf, ga, before in ((h, a, True, hg, ag, rh), (a, h, False, ag, hg, ra)):
            history.append({"date": m["date"], "season": m["season"], "team": team, "opponent": opp,
                            "is_home": home, "goals_for": gf, "goals_against": ga,
                            "rating_before": before, "rating_after": ratings[team]})

    def predict(home: str, away: str) -> dict:
        exp = 1 / (1 + 10 ** ((ratings[away] - ratings[home] - home_adv) / 400))
        draw = 0.28 * (1 - abs(exp - 0.5) * 1.2)
        return {"home": exp - draw / 2, "draw": draw, "away": 1 - exp - draw / 2}

    return EngineOutput(ratings=dict(ratings), history=history, predict=predict)
