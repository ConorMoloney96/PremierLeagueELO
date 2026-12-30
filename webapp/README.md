# Web app

Ratings table, team pages with rating-history charts, and match predictions,
built from the data pipeline (`pipeline/`) and the ELO engine (`elo/`).

| Page | URL |
|---|---|
| Ratings table for the current season, sortable, with form and league record | `/` |
| Upcoming fixtures with win/draw/loss odds, plus a head-to-head predictor | `/predictions/` |
| Every club that has played in the Premier League | `/teams/` |
| Team page: rating tiles, rating-history chart, next fixture, recent matches | `/team/<slug>/` |
| Feedback form | `/feedback/` |
| Machine-readable ratings and fixture odds | `/api/ratings.json` |
| Search-engine files (sitemap only when a site URL is set) | `/robots.txt`, `/sitemap.xml` |

## Run it

```bash
pip install -r webapp/requirements.txt
uvicorn webapp.app:app --reload        # live server at http://127.0.0.1:8000
python -m webapp.build --out site      # or freeze to static HTML in site/
```

Set `PL_ELO_DB` if the pipeline's database is not at `data/premier_league.db`.

## SEO and analytics

Every page has its own title and description, a canonical link, Open Graph and
Twitter preview tags (with `static/og-image.png`) and, on the home and team
pages, schema.org structured data. Three settings control the parts that need
outside details; each is an environment variable or a `webapp.build` flag:

| Setting | Flag | What it does |
|---|---|---|
| `PL_ELO_SITE_URL` | `--site-url` | Public address, e.g. `https://footballelostats.com/`. Turns on canonical links, absolute preview-image URLs and `sitemap.xml`. |
| `PL_ELO_ANALYTICS` | `--analytics` | `goatcounter:<code>`, `plausible:<domain>`, `cloudflare:<token>` or `ga4:<G-id>`. Unset means no analytics script. |
| `PL_ELO_GOOGLE_VERIFICATION` | `--google-verification` | Token from Google Search Console's "HTML tag" verification method. |

The daily workflow reads them from repository variables (Settings > Secrets and
variables > Actions > Variables): `SITE_URL` (defaults to
`https://footballelostats.com/`), `ANALYTICS`, `GOOGLE_SITE_VERIFICATION` and
`FEEDBACK`.
Both the GitHub Pages and the Hostinger builds use the same site URL, so the
Pages copy points search engines at the main domain. Values are validated, so a
typo fails the build instead of producing broken HTML.

`static/og-image.png` is a fixed 1200x630 social preview image; replace the file
to change it.

## Feedback form

The site is static, so `/feedback/` is a plain HTML form that posts to an outside
service. `PL_ELO_FEEDBACK` (or `--feedback`, or the `FEEDBACK` repository variable
in the daily workflow) picks which one:

| Value | What visitors get |
|---|---|
| `github:<owner>/<repo>` | A pre-filled GitHub issue to review and post. Public, and needs a GitHub account. |
| `formspree:<form id>` | The default, using this project's form. Emails the form's owner, with no account needed. If you fork the site, create your own: make a form at formspree.io; the ID is the last part of its `https://formspree.io/f/<id>` address. |

## How it fits together

- `engine.py` is the only file that imports `pipeline` or `elo`. If either API
  changes, change it there.
- `model.py` turns matches plus ELO output into page view models (`SiteData`).
- `seo.py` holds the SEO, analytics and feedback settings and writes `sitemap.xml` and `robots.txt`.
- `render.py` renders the Jinja templates. Pages link relative to themselves, so
  the same HTML works under FastAPI and under GitHub Pages' `/<repo>/` path.
- `app.py` serves the pages with FastAPI; `build.py` writes them to disk.
- Charts are plain SVG drawn by `static/chart.js`, with no third-party scripts.

## Daily refresh

`.github/workflows/daily-refresh.yml` runs at 06:30 UTC every day, on every push
to `main`, and on demand. It fetches new results with the pipeline, checks
them (see "Data quality checks" in the main README; a failed check stops the job
before anything is saved or published), commits the updated data, runs the tests, builds the site and deploys it to GitHub
Pages. One-time setup: in the repository's Settings > Pages, set Source to
**GitHub Actions**.

The same job also builds a copy of the site for the domain root (`--base-path /`,
plus an `.htaccess` that serves `404.html`) and pushes it to the `hostinger`
branch, only when the HTML changed. Hostinger deploys that branch to the website
on every push (set up once in hPanel under the website's Git deployment, with the
GitHub account connected).
