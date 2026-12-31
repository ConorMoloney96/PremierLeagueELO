# CLAUDE.md

Premier League ELO: a web app with up-to-date English Premier League results, stats,
ELO ratings and match predictions. Python 3.10+, deployed as a static site on GitHub Pages.

## Layout

| Path | What it is |
|---|---|
| `pipeline/` | Downloads Football-Data.co.uk season CSVs into SQLite. **Standard library only.** |
| `data/premier_league.db` | The match database (committed, ~2.5 MB). Written only by the pipeline. |
| `elo/` | ELO rating engine and back-test. **Standard library only.** Model details in `elo/README.md`. |
| `webapp/` | FastAPI app and static-site builder (Jinja templates, plain-SVG charts). See `webapp/README.md`. |
| `tests/` | pytest suite: `test_pipeline.py`, `test_checks.py`, `test_review.py`, `test_engine.py`, `webapp/`. Fixtures in `tests/fixtures/`. |
| `.claude/skills/` | Project skills for Claude Code, e.g. `add-stat` (adding a new stat to the site), `data-quality` (failed checks, weekly review). |
| `.github/workflows/daily-refresh.yml` | Daily 06:30 UTC job: update data, commit it, test, build, deploy to Pages. |

## Commands

```bash
pip install -r webapp/requirements.txt   # fastapi, uvicorn, jinja2, httpx, pytest
python -m pytest -q                      # full test suite (fast, no network)

python -m pipeline.update                # check + refresh current season and fixtures
python -m pipeline.review                # read-only data quality report (current season)
python -m pipeline.build                 # rebuild every season 1993-94 -> now (~40 s)
python -m pipeline.export matches.csv    # export played matches to CSV

python -m elo.backtest matches.csv       # score forecasts out-of-sample
uvicorn webapp.app:app --reload          # live server at http://127.0.0.1:8000
python -m webapp.build --out site        # freeze the site to static HTML
```

`PL_ELO_DB` overrides the database path (default `data/premier_league.db`).
`PL_ELO_SITE_URL`, `PL_ELO_ANALYTICS`, `PL_ELO_GOOGLE_VERIFICATION` and `PL_ELO_FEEDBACK`
set SEO, analytics and feedback-form options for the site (see `webapp/README.md`).

## Conventions

- **Keep `pipeline/` and `elo/` dependency-free** (stdlib only). Third-party packages
  belong to `webapp/` and go in `webapp/requirements.txt`.
- **`webapp/engine.py` is the only web module that imports `pipeline` or `elo`.** If either
  package's API changes, adapt it there; the rest of `webapp/` works on plain dicts.
- **Match rows** everywhere use: `season` (`"2024-25"`), `date` (ISO `YYYY-MM-DD`),
  `home_team`, `away_team`, `home_goals`, `away_goals` (`None` for unplayed fixtures).
- **Club names** have one canonical spelling, Football-Data.co.uk's (e.g. `"Man United"`,
  `"Nott'm Forest"`). New spellings go in `ALIASES` in `pipeline/teams.py`, never inline.
- **Pipeline runs are idempotent**: if nothing changed upstream the DB file stays
  byte-for-byte identical, so the daily job only commits when there is news. Preserve this.
- **New data is checked before it is saved** (`pipeline/checks.py`). Block only on data that
  must be wrong; anything that can really happen (postponements, breaks, shocks) just warns.
- **ELO forecasts must only use pre-match ratings** so back-tests stay out-of-sample.
- **Static-site paths are relative**: pages must work both under FastAPI at `/` and under
  GitHub Pages at `/<repo>/`. Don't hard-code absolute URLs in templates.
- Charts are plain SVG in `webapp/static/chart.js`; don't add third-party JS or CDNs.
- Tests must not hit the network. Use the sample CSVs in `tests/fixtures/` instead.

## Working on the repo

- Don't hand-edit `data/premier_league.db`, and don't commit a regenerated DB in a
  feature PR unless the change is about the data itself; the daily workflow updates it.
- Every push to `main` triggers the refresh workflow and a Pages deploy, so run
  `python -m pytest -q` before merging.
- Update the relevant README (`README.md`, `elo/README.md`, `webapp/README.md`) when
  you change commands, the data schema, model defaults or pages.
- Data comes from Football-Data.co.uk, free for non-commercial use; keep the attribution.
