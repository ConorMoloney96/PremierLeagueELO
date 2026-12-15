# ELO rating engine

Pure-Python (stdlib only) ELO engine for the Premier League. It replays every
match in date order and produces current ratings, a per-match rating history,
and home/draw/away forecasts.

## Input schema

One row per match, as CSV or a JSON list of objects:

| column       | type | example        |
|--------------|------|----------------|
| `season`     | str  | `2023-24`      |
| `date`       | str  | `2023-08-11`   |
| `home_team`  | str  | `Burnley`      |
| `away_team`  | str  | `Manchester City` |
| `home_goals` | int  | `0` (blank if unplayed) |
| `away_goals` | int  | `3` (blank if unplayed) |

Team names must be identical across seasons (one canonical name per club).

## API

```python
from elo import compute, load_matches, EloConfig

result = compute(load_matches("matches.csv"))        # or a list of dicts
result.ratings            # {team: rating} for every club ever seen
result.current_teams      # clubs in the latest season
result.table()            # [(team, rating), ...] current clubs, best first
result.history            # rows: date, season, team, opponent, is_home,
                          #       goals_for, goals_against, rating_before, rating_after
result.predictions        # per match: pre-match p_home/p_draw/p_away, ratings, score
result.season_start       # {season: {team: rating}} after regression + promotion
result.predict("Arsenal", "Chelsea")   # {"home": p, "draw": p, "away": p}
```

## Model

* Expected score `E = 1 / (1 + 10^(-(R_home + HFA - R_away) / 400))`.
* Update `±K × G × (S − E)`, zero-sum, where `G` is the goal-difference
  multiplier (1 for a draw or 1-goal win, 1.5 for 2 goals, (11+N)/8 for N ≥ 3).
* Each new season, ratings are pulled `season_regression` of the way back to 1500.
* Promoted clubs start at the mean (post-regression) rating of the clubs that went
  down, plus `promoted_offset`. This keeps the league total constant.
* Draw probability `draw_max × exp(−(Δ/draw_width)²)`, with home/away split so
  that `p_home + p_draw/2 = E`.

Defaults (`EloConfig`): K 20, home advantage 65, regression 0.15, promoted offset 0,
draw_max 0.29, draw_width 380.

## Back-test

```
python -m elo.backtest matches.csv            # score forecasts, first season is burn-in
python -m elo.backtest matches.csv --tune --tune-until 2019-20   # grid search, then hold-out
```

Every forecast uses only pre-match ratings, so the replay is out-of-sample.
Results on 2010-11 to 2025-26 (openfootball data, 2010-11 as burn-in):

| model           | matches | accuracy | Brier  | log loss | RPS    |
|-----------------|---------|----------|--------|----------|--------|
| ELO (defaults)  | 5673    | 0.538    | 0.5787 | 0.9755   | 0.2005 |
| Base rates      | 5673    | 0.448    | 0.6537 | 1.0828   | 0.2352 |
| Uniform 1/3     | 5673    | 0.448    | 0.6667 | 1.0986   | 0.2386 |

Tuning on 2011-12..2019-20 picks K 15, HFA 60, regression 0.10; on the
2020-21..2025-26 hold-out that scores log loss 0.9844 vs 0.9857 for the defaults,
i.e. within noise, so the defaults stay close to conventional values.

## Tests

```
python -m pytest tests
```
