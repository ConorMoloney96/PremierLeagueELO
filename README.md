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
python -m pipeline.review             # read-only data quality report on the current season
python -m pipeline.export matches.csv # CSV: season,date,home_team,away_team,home_goals,away_goals
python -m pytest                      # tests (needs pytest)
```

Both `build` and `update` are idempotent: if nothing changed upstream, the database file
is left byte-for-byte untouched, so a scheduled job can commit only when there is news.

### Data quality checks

`pipeline.update` checks the download before saving anything (`pipeline/checks.py`).

| Blocks the refresh (nothing is saved) | Warns only |
|---|---|
| Empty, truncated or wrong file | Match with no result more than 3 days after its date |
| Unreadable date, number or incomplete row | No results for more than 21 days mid-season |
| Score that is impossible or contradicts the result or half-time score | Club more than 6 games behind |
| Result dated in the future, or a date outside the season | Up to 5 saved results missing from the file, or up to 3 saved scores changed |
| Unknown club, or more than 3 clubs new to the league | Promoted club never seen before |
| Same match listed twice with different details, or a club playing twice in a day | Unlikely match stats or odds |
| More than 5 saved results missing, or more than 3 saved scores changed | Rating move over 35 points in a match or 60 in a refresh |

A blocked refresh fails the daily workflow, so the live site keeps the last good data.
Findings appear on the workflow run's page. If flagged data turns out to be right, run
the workflow by hand with "Save new data even if a quality check fails" ticked, or
`python -m pipeline.update --skip-checks` locally. Rows accepted that way are not flagged
again. `pipeline.build` does not run these checks.

### Data quality agent

Two Claude scheduled tasks look after the data. Both follow
[`.claude/skills/data-quality/SKILL.md`](.claude/skills/data-quality/SKILL.md), and neither
merges, edits the database or skips a check.

* **Investigate data check failure** starts when the fetch step of the daily workflow fails.
  It finds the cause, opens a pull request if code needs fixing, and reports back.
* **Weekly data review** runs on Wednesday mornings. It checks the week's
  refreshes, warnings and results, including against a second source, and writes a one-page summary.

The workflow needs a token to start the first task. In Claude, edit the task, add an **API**
trigger and generate its token, then save it as a repository secret named `DATA_AGENT_TOKEN`
(Settings > Secrets and variables > Actions). Without it, a failed run just isn't investigated
until the weekly review.

`python -m pipeline.review` prints the facts both tasks start from. It is read-only: it re-runs
the checks over the saved season and compares it with a fresh download and with
[openfootball](https://github.com/openfootball/football.json) (public domain).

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
