"""Football ELO rating engine.

Replays Premier League matches in date order and maintains a rating per club.

Model
-----
* Expected score for the home side::

      E_home = 1 / (1 + 10 ** (-(R_home + HFA - R_away) / 400))

* After a match each side moves by ``K * G * (S - E)`` where ``S`` is 1 / 0.5 / 0
  for a win / draw / loss and ``G`` is a goal-difference multiplier
  (eloratings.net style: 1 for a draw or one-goal win, 1.5 for two goals,
  ``(11 + N) / 8`` for N >= 3). Updates are zero-sum.
* At the start of each new season every carried-over rating is regressed a
  fraction of the way back to the league mean.
* Promoted clubs (anyone not in the previous season) enter at the average
  end-of-season rating of the clubs that went down, plus an optional offset.
* Three-way H/D/A probabilities come from the expected score plus a draw model
  whose draw probability peaks for evenly matched sides and decays as the
  rating gap grows. The probabilities always satisfy
  ``p_home + p_draw / 2 == E_home``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, asdict
from typing import Iterable, Mapping


@dataclass(frozen=True)
class EloConfig:
    k: float = 20.0
    """Base K-factor."""
    home_advantage: float = 65.0
    """Rating points added to the home side when computing expectations."""
    initial_rating: float = 1500.0
    """Rating for every club in the first season replayed (and the league mean)."""
    season_regression: float = 0.15
    """Fraction of the distance to the mean removed at each season boundary."""
    promoted_offset: float = 0.0
    """Points added to the relegated-clubs average when seeding promoted clubs."""
    goal_diff_multiplier: bool = True
    """Scale K by the margin of victory."""
    draw_max: float = 0.29
    """Draw probability for two evenly matched sides (after home advantage)."""
    draw_width: float = 380.0
    """Rating gap at which the draw probability has fallen by a factor of e."""


@dataclass(frozen=True)
class Match:
    season: str
    date: str
    home_team: str
    away_team: str
    home_goals: int
    away_goals: int

    @classmethod
    def from_mapping(cls, row: Mapping) -> "Match | None":
        """Build a Match from a dict in the shared schema; None if unplayed."""
        hg, ag = row.get("home_goals"), row.get("away_goals")
        if hg in (None, "") or ag in (None, ""):
            return None
        return cls(
            season=str(row["season"]),
            date=str(row["date"])[:10],
            home_team=str(row["home_team"]).strip(),
            away_team=str(row["away_team"]).strip(),
            home_goals=int(hg),
            away_goals=int(ag),
        )


def expected_score(rating_a: float, rating_b: float, advantage: float = 0.0) -> float:
    """Expected score for side A against side B."""
    return 1.0 / (1.0 + 10 ** (-(rating_a + advantage - rating_b) / 400.0))


def goal_diff_multiplier(goal_diff: int) -> float:
    n = abs(goal_diff)
    if n <= 1:
        return 1.0
    if n == 2:
        return 1.5
    return (11.0 + n) / 8.0


def outcome_probabilities(diff: float, config: EloConfig) -> dict[str, float]:
    """Home/draw/away probabilities given ``diff`` = home rating + HFA - away rating."""
    e = 1.0 / (1.0 + 10 ** (-diff / 400.0))
    p_draw = config.draw_max * math.exp(-((diff / config.draw_width) ** 2))
    p_draw = min(p_draw, 2 * min(e, 1 - e))
    return {"home": e - p_draw / 2, "draw": p_draw, "away": 1 - e - p_draw / 2}


@dataclass
class EloResult:
    config: EloConfig
    ratings: dict[str, float]
    """Current rating of every club seen, including clubs no longer in the league."""
    current_teams: list[str]
    """Clubs in the most recent season replayed."""
    history: list[dict] = field(default_factory=list)
    """Two rows per match, one from each club's perspective."""
    predictions: list[dict] = field(default_factory=list)
    """One row per match: the pre-match H/D/A forecast and the actual result."""
    season_start: dict[str, dict[str, float]] = field(default_factory=dict)
    """Ratings of that season's clubs after regression and promotion seeding."""

    def predict(self, home_team: str, away_team: str, neutral: bool = False) -> dict[str, float]:
        """Forecast a match between two clubs using current ratings."""
        for t in (home_team, away_team):
            if t not in self.ratings:
                raise KeyError(f"No rating for team {t!r}")
        hfa = 0.0 if neutral else self.config.home_advantage
        return outcome_probabilities(self.ratings[home_team] + hfa - self.ratings[away_team], self.config)

    def table(self) -> list[tuple[str, float]]:
        """Current-season clubs sorted by rating, best first."""
        return sorted(((t, self.ratings[t]) for t in self.current_teams), key=lambda x: -x[1])


def _coerce(matches: Iterable[Match | Mapping]) -> list[Match]:
    out = []
    for m in matches:
        if not isinstance(m, Match):
            m = Match.from_mapping(m)
        if m is not None:
            out.append(m)
    # Stable sort keeps same-day ordering from the source.
    out.sort(key=lambda m: m.date)
    return out


def compute(matches: Iterable[Match | Mapping], config: EloConfig | None = None) -> EloResult:
    """Replay ``matches`` in date order and return ratings, history and forecasts.

    ``matches`` may be :class:`Match` objects or dicts in the shared schema
    (season, date, home_team, away_team, home_goals, away_goals). Unplayed
    fixtures (blank goals) are ignored.
    """
    cfg = config or EloConfig()
    games = _coerce(matches)

    # Teams per season, in the order seasons first appear by date.
    season_order: list[str] = []
    season_teams: dict[str, set[str]] = {}
    for m in games:
        if m.season not in season_teams:
            season_order.append(m.season)
            season_teams[m.season] = set()
        season_teams[m.season].update((m.home_team, m.away_team))

    ratings: dict[str, float] = {}
    result = EloResult(config=cfg, ratings=ratings, current_teams=[])
    current: str | None = None

    for m in games:
        if m.season != current:
            prev_teams = season_teams[current] if current is not None else set()
            _start_season(ratings, prev_teams, season_teams[m.season], cfg)
            current = m.season
            result.season_start[current] = {t: ratings[t] for t in sorted(season_teams[current])}

        rh, ra = ratings[m.home_team], ratings[m.away_team]
        diff = rh + cfg.home_advantage - ra
        probs = outcome_probabilities(diff, cfg)
        e_home = probs["home"] + probs["draw"] / 2

        gd = m.home_goals - m.away_goals
        s_home = 1.0 if gd > 0 else 0.5 if gd == 0 else 0.0
        mult = goal_diff_multiplier(gd) if cfg.goal_diff_multiplier else 1.0
        delta = cfg.k * mult * (s_home - e_home)
        ratings[m.home_team] = rh + delta
        ratings[m.away_team] = ra - delta

        result.predictions.append({
            "season": m.season, "date": m.date,
            "home_team": m.home_team, "away_team": m.away_team,
            "home_goals": m.home_goals, "away_goals": m.away_goals,
            "home_rating": rh, "away_rating": ra,
            "p_home": probs["home"], "p_draw": probs["draw"], "p_away": probs["away"],
        })
        for team, opp, is_home, gf, ga, before, after in (
            (m.home_team, m.away_team, True, m.home_goals, m.away_goals, rh, rh + delta),
            (m.away_team, m.home_team, False, m.away_goals, m.home_goals, ra, ra - delta),
        ):
            result.history.append({
                "date": m.date, "season": m.season, "team": team, "opponent": opp,
                "is_home": is_home, "goals_for": gf, "goals_against": ga,
                "rating_before": before, "rating_after": after,
            })

    if current is not None:
        result.current_teams = sorted(season_teams[current])
    return result


def _start_season(ratings: dict[str, float], prev: set[str], now: set[str], cfg: EloConfig) -> None:
    """Regress carried-over ratings and seed promoted clubs, in place."""
    if not prev:
        for t in now:
            ratings[t] = cfg.initial_rating
        return

    mean = cfg.initial_rating
    for t in prev:
        ratings[t] = mean + (1 - cfg.season_regression) * (ratings[t] - mean)

    relegated = prev - now
    promoted = now - prev
    if relegated:
        seed = sum(ratings[t] for t in relegated) / len(relegated)
    else:
        seed = mean
    for t in promoted:
        ratings[t] = seed + cfg.promoted_offset


def config_dict(cfg: EloConfig) -> dict:
    return asdict(cfg)
