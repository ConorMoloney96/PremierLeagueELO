"""Turn matches plus ELO output into the view models the pages render."""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date

from webapp.engine import EngineOutput, HistoryRow, Match

FORM_LENGTH = 5
RECENT_MATCHES = 10
UPCOMING_FIXTURES = 20


def slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower().replace("'", "")).strip("-")
    return slug or "team"


def result_letter(goals_for: int, goals_against: int) -> str:
    if goals_for > goals_against:
        return "W"
    if goals_for < goals_against:
        return "L"
    return "D"


@dataclass
class SeasonRecord:
    played: int = 0
    won: int = 0
    drawn: int = 0
    lost: int = 0
    goals_for: int = 0
    goals_against: int = 0

    @property
    def goal_difference(self) -> int:
        return self.goals_for - self.goals_against

    @property
    def points(self) -> int:
        return 3 * self.won + self.drawn

    def add(self, gf: int, ga: int) -> None:
        self.played += 1
        self.goals_for += gf
        self.goals_against += ga
        letter = result_letter(gf, ga)
        if letter == "W":
            self.won += 1
        elif letter == "D":
            self.drawn += 1
        else:
            self.lost += 1


@dataclass
class MatchRow:
    date: str
    season: str
    opponent: str
    opponent_slug: str
    is_home: bool
    goals_for: int
    goals_against: int
    rating_before: float
    rating_after: float

    @property
    def result(self) -> str:
        return result_letter(self.goals_for, self.goals_against)

    @property
    def rating_change(self) -> float:
        return self.rating_after - self.rating_before


@dataclass
class Prediction:
    date: str
    home: str
    away: str
    home_slug: str
    away_slug: str
    home_rating: float
    away_rating: float
    p_home: float
    p_draw: float
    p_away: float


@dataclass
class TeamRow:
    """One row of the current-season ratings table."""

    rank: int
    name: str
    slug: str
    rating: float
    change: float  # rating change over the last FORM_LENGTH matches
    form: list[str]
    record: SeasonRecord
    league_position: int = 0


@dataclass
class TeamPage:
    name: str
    slug: str
    rating: float
    rank: int | None  # None if not in the current season
    peak_rating: float
    peak_date: str
    low_rating: float
    low_date: str
    seasons: list[str]
    record: SeasonRecord | None
    recent: list[MatchRow]
    chart: list[dict]  # [{"d": date, "r": rating, "s": season}]
    next_fixture: Prediction | None = None


@dataclass
class SiteData:
    updated: str  # date of the latest played match
    current_season: str
    table: list[TeamRow]
    teams: dict[str, TeamPage]
    fixtures: list[Prediction]
    current_teams: list[str]
    matrix: dict[str, dict[str, list[float]]] = field(default_factory=dict)

    def ratings_json(self) -> dict:
        return {
            "updated": self.updated,
            "season": self.current_season,
            "ratings": [
                {
                    "rank": r.rank,
                    "team": r.name,
                    "rating": round(r.rating, 1),
                    "change_last_5": round(r.change, 1),
                    "form": "".join(r.form),
                    "played": r.record.played,
                    "points": r.record.points,
                    "goal_difference": r.record.goal_difference,
                }
                for r in self.table
            ],
            "fixtures": [
                {
                    "date": f.date,
                    "home": f.home,
                    "away": f.away,
                    "p_home": round(f.p_home, 4),
                    "p_draw": round(f.p_draw, 4),
                    "p_away": round(f.p_away, 4),
                }
                for f in self.fixtures
            ],
        }


def _season_key(season: str) -> str:
    return season  # "1993-94" style strings sort chronologically


def build_site_data(
    matches: list[Match], engine: EngineOutput, today: date | None = None
) -> SiteData:
    played = [m for m in matches if m.get("home_goals") is not None]
    if not played:
        raise ValueError("No played matches to build the site from")
    current_season = max((m["season"] for m in played), key=_season_key)
    current_matches = [m for m in played if m["season"] == current_season]
    current_teams = sorted(
        {m["home_team"] for m in current_matches} | {m["away_team"] for m in current_matches}
    )
    updated = max(m["date"] for m in played)

    # Season records for the current season.
    records: dict[str, SeasonRecord] = defaultdict(SeasonRecord)
    for m in current_matches:
        hg, ag = int(m["home_goals"]), int(m["away_goals"])
        records[m["home_team"]].add(hg, ag)
        records[m["away_team"]].add(ag, hg)

    # Per-team history, in date order.
    history: dict[str, list[HistoryRow]] = defaultdict(list)
    for row in sorted(engine.history, key=lambda r: r["date"]):
        history[row["team"]].append(row)

    def match_row(h: HistoryRow) -> MatchRow:
        return MatchRow(
            date=h["date"],
            season=h["season"],
            opponent=h["opponent"],
            opponent_slug=slugify(h["opponent"]),
            is_home=bool(h["is_home"]),
            goals_for=int(h["goals_for"]),
            goals_against=int(h["goals_against"]),
            rating_before=float(h["rating_before"]),
            rating_after=float(h["rating_after"]),
        )

    # Ratings table: current-season teams ranked by rating.
    league_order = sorted(
        current_teams,
        key=lambda t: (-records[t].points, -records[t].goal_difference, -records[t].goals_for, t),
    )
    league_pos = {t: i + 1 for i, t in enumerate(league_order)}
    ranked = sorted(current_teams, key=lambda t: -engine.ratings.get(t, 0.0))
    table: list[TeamRow] = []
    rank_of: dict[str, int] = {}
    for i, team in enumerate(ranked, start=1):
        rows = history.get(team, [])
        last = rows[-FORM_LENGTH:]
        change = (float(last[-1]["rating_after"]) - float(last[0]["rating_before"])) if last else 0.0
        table.append(
            TeamRow(
                rank=i,
                name=team,
                slug=slugify(team),
                rating=float(engine.ratings.get(team, 0.0)),
                change=change,
                form=[result_letter(int(r["goals_for"]), int(r["goals_against"])) for r in last],
                record=records[team],
                league_position=league_pos[team],
            )
        )
        rank_of[team] = i

    # Upcoming fixtures with predictions.
    today_s = (today or date.today()).isoformat()
    upcoming = sorted(
        (m for m in matches if m.get("home_goals") is None and m["date"] >= today_s),
        key=lambda m: (m["date"], m["home_team"]),
    )[:UPCOMING_FIXTURES]

    def predict(home: str, away: str, when: str) -> Prediction:
        p = engine.predict(home, away)
        return Prediction(
            date=when,
            home=home,
            away=away,
            home_slug=slugify(home),
            away_slug=slugify(away),
            home_rating=float(engine.ratings.get(home, 0.0)),
            away_rating=float(engine.ratings.get(away, 0.0)),
            p_home=float(p["home"]),
            p_draw=float(p["draw"]),
            p_away=float(p["away"]),
        )

    fixtures = [predict(m["home_team"], m["away_team"], m["date"]) for m in upcoming]
    next_fixture: dict[str, Prediction] = {}
    for f in fixtures:
        next_fixture.setdefault(f.home, f)
        next_fixture.setdefault(f.away, f)

    # Team pages for every team with any history.
    teams: dict[str, TeamPage] = {}
    for team, rows in history.items():
        if not rows:
            continue
        peak = max(rows, key=lambda r: float(r["rating_after"]))
        low = min(rows, key=lambda r: float(r["rating_after"]))
        slug = slugify(team)
        teams[slug] = TeamPage(
            name=team,
            slug=slug,
            rating=float(engine.ratings.get(team, rows[-1]["rating_after"])),
            rank=rank_of.get(team),
            peak_rating=float(peak["rating_after"]),
            peak_date=peak["date"],
            low_rating=float(low["rating_after"]),
            low_date=low["date"],
            seasons=sorted({r["season"] for r in rows}),
            record=records[team] if team in current_teams else None,
            recent=[match_row(r) for r in reversed(rows[-RECENT_MATCHES:])],
            chart=[
                {"d": r["date"], "r": round(float(r["rating_after"]), 1), "s": r["season"]}
                for r in rows
            ],
            next_fixture=next_fixture.get(team),
        )

    # Head-to-head matrix for the interactive predictor (current teams only).
    matrix: dict[str, dict[str, list[float]]] = {}
    for home in current_teams:
        matrix[home] = {}
        for away in current_teams:
            if home == away:
                continue
            p = engine.predict(home, away)
            matrix[home][away] = [round(float(p["home"]), 4), round(float(p["draw"]), 4), round(float(p["away"]), 4)]

    return SiteData(
        updated=updated,
        current_season=current_season,
        table=table,
        teams=teams,
        fixtures=fixtures,
        current_teams=current_teams,
        matrix=matrix,
    )


def load_site_data() -> SiteData:
    """Load matches from the pipeline, run the engine and build the site data."""
    from webapp.engine import load_matches, run_engine

    matches = load_matches()
    return build_site_data(matches, run_engine(matches))
