---
name: add-stat
description: Add a new stat to the Premier League ELO site (a table column, team-page tile, chart or JSON field), taking it from the data through engine.py, model.py and the templates to tests, docs and the static build. Use when asked to show, add or compute a new stat or metric on the site.
---

# Add a new stat to the site

A stat travels through these layers. Touch only the ones it needs, in this order:

```
Football-Data CSV -> pipeline/ (SQLite) -> webapp/engine.py -> webapp/model.py
  -> webapp/templates/*.html (+ webapp/static/*.js) -> render.py / build.py -> tests + README
```

Read `CLAUDE.md` first; its conventions apply throughout. The most important here:
`pipeline/` and `elo/` stay stdlib-only, `webapp/engine.py` is the only web module that
imports them, template paths stay relative, and charts are plain SVG with no third-party JS.

## 1. Decide where the stat comes from

Pick the first case that fits; it decides which steps below you need.

| The stat needs... | Example | Start at |
|---|---|---|
| Only scores, dates and teams | clean sheets, home/away record, biggest win | step 4 (model) |
| ELO history or predictions | rating volatility, biggest upset, average opponent rating | step 4 (history rows are already in `EngineOutput`) |
| A column already in the DB | shots, shots on target, corners, cards, xG, half-time score, referee, odds | step 3 (engine) |
| A Football-Data.co.uk column not yet stored | e.g. over/under 2.5 odds | step 2 (pipeline) |
| Data from another source | anything not on Football-Data.co.uk | Stop and ask the user. A new source affects licensing, the network allowlist and the daily job. |

Check what the DB already stores in `MATCH_COLUMNS` / `SCHEMA` in `pipeline/db.py`, and
check coverage before promising a stat for every season: 1993-94 and 1994-95 have
full-time scores only, half-time scores start in 1995-96, shots/corners/cards in
2000-01, kick-off times in 2019-20, and
xG (`HxG`/`AxG`) only from 2026-27 (see the docstring in `pipeline/sources.py`). Query
the real database to confirm, e.g.:

```bash
python -c "import sqlite3; c = sqlite3.connect('data/premier_league.db'); \
  [print(r) for r in c.execute('SELECT season, COUNT(*), COUNT(home_corners) FROM matches GROUP BY season')]"
```

Decide how the page shows a missing value (a dash, or hiding the tile) for seasons without it.

## 2. Pipeline: store a new column (only if needed)

1. Add the column to `MATCH_COLUMNS` and to the `CREATE TABLE matches` block in
   `pipeline/db.py`, with a short SQL comment saying what it is and from when.
2. Map it from the CSV header in `pipeline/sources.py`: add it to `_INT_FIELDS`,
   `_FLOAT_FIELDS` or `_TEXT_FIELDS` with the Football-Data.co.uk column name(s),
   first non-empty wins. Update the format notes in the module docstring if you learned
   something about which seasons have it.
3. Existing databases: `CREATE TABLE IF NOT EXISTS` does not add columns to a table
   that already exists. Either add a small migration in `connect()` (check
   `PRAGMA table_info(matches)` and `ALTER TABLE matches ADD COLUMN ...` only when it
   is missing, so a no-op run still leaves the file byte-for-byte identical), or
   rebuild with `python -m pipeline.build --fresh`.
4. Keep it idempotent: the upsert's `WHERE ... IS NOT excluded.<col>` guard is built
   from `MATCH_COLUMNS`, so a new column is covered automatically. If the stat should
   also update on unplayed fixtures, add it to `_FIXTURE_COLS`.
5. Tests in `tests/test_pipeline.py`: extend `test_parse_newest_format` (and the oldest
   format test if relevant) to assert the new field, using the sample CSVs in
   `tests/fixtures/`. If the sample lacks the column, add it to the sample CSV rather
   than downloading anything. `test_noop_upsert_leaves_file_unchanged` must still pass.
6. Club names: if the data brings a new spelling, add it to `ALIASES` in
   `pipeline/teams.py`, never inline.

Don't commit a regenerated `data/premier_league.db` in the feature PR; the daily
workflow refreshes it. The exception is a schema change the site needs straight away:
then say so explicitly in the PR description.

## 3. Engine adapter: get the data into the web app

`webapp/engine.py` is the only bridge. By default `load_matches()` returns just the six
standard match-row keys (`season, date, home_team, away_team, home_goals, away_goals`).
To use another DB column, have it ask the pipeline for it, e.g. pass
`all_columns=True` to `pipeline.load_matches`, and document the extra keys in the
`Match` comment at the top of the file. Code downstream must treat the extra keys as
optional (`m.get("home_corners")`) because they are `None` for old seasons and absent
in the test sample.

If the stat comes from the ELO engine (`elo/`), expose it through `EngineOutput` /
`run_engine()` here rather than importing `elo` anywhere else. Any stat that is a
forecast must use pre-match ratings only (`rating_before`), never `rating_after` of the
same match.

## 4. View model: compute the stat

All computation lives in `webapp/model.py`, inside `build_site_data()`, working on plain
dicts. Put it where the page will read it:

- Ratings table (`/`): a field on `TeamRow` (or `SeasonRecord`, if it is a per-season
  tally; add a `@property` for derived values like `goal_difference`).
- Team page (`/team/<slug>/`): a field on `TeamPage`.
- Site-wide (a new leaderboard or summary): a field on `SiteData`.
- API: if the stat belongs in `/api/ratings.json`, add it in `SiteData.ratings_json()`,
  rounded, with a clear snake_case key. Adding keys is fine; don't rename existing ones.

Give new dataclass fields a default when that keeps existing constructors working, and
put constants (window sizes etc.) next to `FORM_LENGTH` at the top of the module.

## 5. Display it

- Tables: add a `<th>` and `<td>` in the template (`index.html` for the ratings table,
  `team.html` for team pages). For a sortable column, give the `<th>` `data-sort="num"`
  or `"text"` and put the raw number in the cell's `data-value`, as the existing columns
  do; `static/sort.js` handles the rest. Use `class="hide-sm"` on low-priority columns
  so the table still fits on a phone, and a `title=` on the header to explain an
  abbreviation.
- Formatting: use the existing filters (`signed`, `pct`) and macros in
  `_macros.html`; add a filter in `render.py` rather than formatting in the template.
- Charts: data goes to the page as JSON in a
  `<script type="application/json" id="...">{{ value|json_script|safe }}</script>`
  block and is drawn by plain SVG code in `static/chart.js` (or a new file in
  `static/`, loaded from the page's `{% block scripts %}` with `{{ root }}static/...`).
  No CDNs, chart libraries or other third-party JS. Never build HTML from data with
  string concatenation in JS; set `textContent`.
- Links and assets must stay relative to `{{ root }}`; never write `/static/...` or an
  absolute URL in a template.
- A new page also needs a `render_*` function in `render.py`, a route in `app.py`
  (with the trailing-slash redirect), an entry in `build.py`'s `pages` dict and a nav
  link in `base.html`.
- Update the explanatory text on the page (the `lede`, or a footnote) when a column's
  meaning isn't obvious, and keep the Football-Data.co.uk attribution in the footer.

## 6. Tests

All tests run offline. In `tests/webapp/`:

- If the stat needs columns beyond the six standard keys, extend `sample_matches()` in
  `tests/webapp/sample.py` to generate them (deterministically, from the seeded `rng`),
  and leave some matches with `None` to cover seasons without the data.
- In `tests/webapp/test_webapp.py`, add a test that checks the computed value against
  the sample matches by recomputing it independently (see
  `test_season_record_matches_results`), and assert the stat's header or label appears
  in the rendered page via the `client` fixture.
- If you added a page or a JSON key, extend `test_pages_render`, `test_ratings_json`
  and `test_static_build` accordingly.

Then run:

```bash
python -m pytest -q
```

## 7. Check it in the real site

```bash
python -m webapp.build --out site          # must succeed against the real DB
uvicorn webapp.app:app --reload            # look at the page(s) at http://127.0.0.1:8000
```

Look at the affected page with real data, including a team that was promoted or
relegated (partial seasons) and, for historical stats, an old season with missing
data. Check the table still fits on a narrow screen. A screenshot of the new column or
tile is useful in the PR.

## 8. Docs and PR

- Update `webapp/README.md` (the pages table) if a page or the JSON changed,
  `README.md` if the data schema changed, and `elo/README.md` if the model changed.
- One stat per PR, on a feature branch. Every push to `main` triggers the daily refresh
  and a Pages deploy, so tests must pass before merging.
