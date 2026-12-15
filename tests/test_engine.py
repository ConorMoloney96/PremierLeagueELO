import math

import pytest

from elo import EloConfig, compute, expected_score, outcome_probabilities
from elo.backtest import backtest, score
from elo.engine import goal_diff_multiplier


def m(season, date, h, a, hg, ag):
    return {"season": season, "date": date, "home_team": h, "away_team": a,
            "home_goals": hg, "away_goals": ag}


def test_expected_score_symmetry():
    assert expected_score(1500, 1500) == pytest.approx(0.5)
    assert expected_score(1600, 1500) + expected_score(1500, 1600) == pytest.approx(1)
    assert expected_score(1500, 1500, advantage=400) == pytest.approx(10 / 11)


def test_goal_diff_multiplier():
    assert goal_diff_multiplier(0) == 1
    assert goal_diff_multiplier(-1) == 1
    assert goal_diff_multiplier(2) == 1.5
    assert goal_diff_multiplier(3) == pytest.approx(14 / 8)
    assert goal_diff_multiplier(5) == pytest.approx(2)


@pytest.mark.parametrize("diff", [-800, -200, 0, 65, 300, 1200])
def test_outcome_probabilities_consistent(diff):
    cfg = EloConfig()
    p = outcome_probabilities(diff, cfg)
    assert all(v >= 0 for v in p.values())
    assert sum(p.values()) == pytest.approx(1)
    e = 1 / (1 + 10 ** (-diff / 400))
    assert p["home"] + p["draw"] / 2 == pytest.approx(e)


def test_single_match_update_is_zero_sum():
    cfg = EloConfig(k=20, home_advantage=0)
    r = compute([m("2020-21", "2020-09-12", "A", "B", 1, 0)], cfg)
    assert r.ratings["A"] == pytest.approx(1510)
    assert r.ratings["B"] == pytest.approx(1490)
    assert len(r.history) == 2
    assert r.history[0]["rating_before"] == 1500 and r.history[0]["rating_after"] == pytest.approx(1510)


def test_home_advantage_reduces_gain_for_home_win():
    r = compute([m("s1", "2020-01-01", "A", "B", 1, 0)], EloConfig(k=20, home_advantage=100))
    assert 1500 < r.ratings["A"] < 1510


def test_goal_difference_scales_update():
    cfg = EloConfig(k=20, home_advantage=0)
    big = compute([m("s1", "2020-01-01", "A", "B", 4, 0)], cfg)
    assert big.ratings["A"] - 1500 == pytest.approx(10 * 15 / 8)
    flat = compute([m("s1", "2020-01-01", "A", "B", 4, 0)], EloConfig(k=20, home_advantage=0, goal_diff_multiplier=False))
    assert flat.ratings["A"] == pytest.approx(1510)


def test_unplayed_fixtures_ignored_and_order_by_date():
    rows = [
        m("s1", "2020-01-02", "A", "B", "", ""),
        m("s1", "2020-01-03", "B", "A", 2, 0),
        m("s1", "2020-01-01", "A", "B", 2, 0),
    ]
    r = compute(rows, EloConfig(home_advantage=0))
    assert [p["date"] for p in r.predictions] == ["2020-01-01", "2020-01-03"]


def test_season_regression_and_promotion():
    cfg = EloConfig(k=20, home_advantage=0, season_regression=0.5, goal_diff_multiplier=False)
    rows = [
        m("s1", "2020-01-01", "A", "B", 1, 0),   # A 1510, B 1490
        m("s1", "2020-01-02", "C", "D", 0, 1),   # C 1490, D 1510
        m("s2", "2020-08-01", "A", "C", 0, 0),   # B and D relegated, E and F promoted
        m("s2", "2020-08-01", "E", "F", 0, 0),
    ]
    r = compute(rows, cfg)
    start = r.season_start["s2"]
    assert start["A"] == pytest.approx(1505)
    assert start["C"] == pytest.approx(1495)
    # relegated B (1495 after regression) and D (1505) average 1500
    assert start["E"] == pytest.approx(1500)
    assert start["F"] == pytest.approx(1500)
    assert r.current_teams == ["A", "C", "E", "F"]
    assert [t for t, _ in r.table()][0] == "A"


def test_promoted_offset():
    cfg = EloConfig(home_advantage=0, promoted_offset=-40)
    rows = [m("s1", "2020-01-01", "A", "B", 1, 1), m("s2", "2020-08-01", "A", "C", 1, 1)]
    r = compute(rows, cfg)
    assert r.season_start["s2"]["C"] == pytest.approx(1500 - 40)


def test_league_total_conserved_across_seasons():
    rows = [m("s1", "2020-01-01", "A", "B", 3, 0), m("s1", "2020-01-02", "C", "D", 0, 2),
            m("s2", "2020-08-01", "A", "E", 1, 0), m("s2", "2020-08-02", "C", "F", 2, 2)]
    r = compute(rows)
    for season, ratings in r.season_start.items():
        assert sum(ratings.values()) == pytest.approx(1500 * len(ratings))


def test_predict_and_unknown_team():
    r = compute([m("s1", "2020-01-01", "A", "B", 3, 0)])
    p = r.predict("A", "B")
    assert p["home"] > p["away"]
    assert sum(p.values()) == pytest.approx(1)
    n = r.predict("A", "B", neutral=True)
    assert n["home"] < p["home"]
    with pytest.raises(KeyError):
        r.predict("A", "Z")


def test_score_perfect_and_uniform():
    perfect = score([({"home": 1, "draw": 0, "away": 0}, "home")])
    assert perfect["accuracy"] == 1 and perfect["brier"] == 0 and perfect["rps"] == 0
    uni = score([({"home": 1 / 3, "draw": 1 / 3, "away": 1 / 3}, "draw")])
    assert uni["log_loss"] == pytest.approx(math.log(3))


def test_backtest_skips_burn_in():
    rows = [m("s1", "2020-01-01", "A", "B", 1, 0), m("s2", "2020-08-01", "A", "B", 1, 0),
            m("s2", "2020-08-08", "B", "A", 0, 0)]
    rep = backtest(rows, burn_in=1)
    assert rep["seasons_scored"] == ["s2"]
    assert rep["elo"]["n"] == 2
