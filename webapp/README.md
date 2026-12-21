# Web app

Ratings table, team pages with rating-history charts, and match predictions,
built from the data pipeline (`pipeline/`) and the ELO engine (`elo/`).

| Page | URL |
|---|---|
| Ratings table for the current season, sortable, with form and league record | `/` |
| Upcoming fixtures with win/draw/loss odds, plus a head-to-head predictor | `/predictions/` |
| Every club that has played in the Premier League | `/teams/` |
| Team page: rating tiles, rating-history chart, next fixture, recent matches | `/team/<slug>/` |
| Machine-readable ratings and fixture odds | `/api/ratings.json` |

## Run it

```bash
pip install -r webapp/requirements.txt
uvicorn webapp.app:app --reload        # live server at http://127.0.0.1:8000
python -m webapp.build --out site      # or freeze to static HTML in site/
```

Set `PL_ELO_DB` if the pipeline's database is not at `data/premier_league.db`.

## How it fits together

- `engine.py` is the only file that imports `pipeline` or `elo`. If either API
  changes, change it there.
- `model.py` turns matches plus ELO output into page view models (`SiteData`).
- `render.py` renders the Jinja templates. Pages link relative to themselves, so
  the same HTML works under FastAPI and under GitHub Pages' `/<repo>/` path.
- `app.py` serves the pages with FastAPI; `build.py` writes them to disk.
- Charts are plain SVG drawn by `static/chart.js`, with no third-party scripts.

## Daily refresh

`.github/workflows/daily-refresh.yml` runs at 06:30 UTC every day, on every push
to `main`, and on demand. It fetches new results with the pipeline, commits
the updated data, runs the tests, builds the site and deploys it to GitHub
Pages. One-time setup: in the repository's Settings > Pages, set Source to
**GitHub Actions**.

The same job also builds a copy of the site for the domain root (`--base-path /`,
plus an `.htaccess` that serves `404.html`) and pushes it to the `hostinger`
branch, only when the HTML changed. Hostinger deploys that branch to the website
on every push (set up once in hPanel under the website's Git deployment, with the
GitHub account connected).
