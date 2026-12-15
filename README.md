# PremierLeagueELO
Web app showing English Premier League stats, analytics and ELO ratings

## Match data pipeline

Premier League results from 1993-94 to today come from
[Football-Data.co.uk](https://www.football-data.co.uk/englandm.php) season CSVs and are
stored in SQLite at `data/premier_league.db` (committed, about 2.5 MB). Python 3.10+,
standard library only.

```bash
python -m pipeline.build              # load every season 1993-94 -> current (about 40 s)
python -m pipeline.update             # refresh current season + upcoming fixtures
python -m pipeline.export matches.csv # CSV: season,date,home_team,away_team,home_goals,away_goals
python -m pytest                      # tests (needs pytest)
```

Both `build` and `update` are idempotent: if nothing changed upstream, the database file
is left byte-for-byte untouched, so a scheduled job can commit only when there is news.

Reading matches from Python:

```python
from pipeline import load_matches

played = load_matches()                          # played matches, oldest first
everything = load_matches(include_unplayed=True) # plus upcoming fixtures (goals None)
season = load_matches(season="2025-26", all_columns=True)
```

Each row has `season` ("2023-24"), `date` (ISO), `home_team`, `away_team`, `home_goals`,
`away_goals`. Club names use one canonical spelling across all seasons (Football-Data's,
e.g. "Man United", "Nott'm Forest"); see `pipeline/teams.py`.

### Tables

* `matches`: one row per match, unique on (season, home_team, away_team). Besides the
  score it holds half-time score (from 1995-96), referee, shots, shots on target, fouls,
  corners and cards (from 2000-01), kick-off time (from 2019-20), xG (from 2026-27) and 1X2 odds (from
  2000-01). Unplayed fixtures have NULL goals.
* `played_matches`: view of the six core columns for played matches, in date order.
* `seasons`: source URL, matches played and last-changed time for each season.

Data: Football-Data.co.uk, free for non-commercial use.
