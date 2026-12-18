import json
from datetime import date

import pytest
from fastapi.testclient import TestClient

from tests.webapp.sample import sample_matches, simple_engine
from webapp import build, render
from webapp.app import create_app
from webapp.model import build_site_data, slugify

@pytest.fixture(scope="module")
def matches():
    return sample_matches()


@pytest.fixture(scope="module")
def data(matches):
    return build_site_data(matches, simple_engine(matches), today=date(2025, 8, 1))


def test_slugify():
    assert slugify("Nott'm Forest") == "nottm-forest"
    assert slugify("Man United") == "man-united"
    assert slugify("Brighton & Hove Albion") == "brighton-hove-albion"


def test_table_is_current_season_ranked_by_rating(data, matches):
    assert data.current_season == "2025-26"
    teams = {r.name for r in data.table}
    current = {m["home_team"] for m in matches if m["season"] == "2025-26"}
    assert teams == current
    ratings = [r.rating for r in data.table]
    assert ratings == sorted(ratings, reverse=True)
    assert [r.rank for r in data.table] == list(range(1, len(teams) + 1))
    assert sorted(r.league_position for r in data.table) == list(range(1, len(teams) + 1))


def test_season_record_matches_results(data, matches):
    row = data.table[0]
    played = [m for m in matches if m["season"] == "2025-26" and m["home_goals"] is not None
              and row.name in (m["home_team"], m["away_team"])]
    assert row.record.played == len(played)
    assert row.record.won + row.record.drawn + row.record.lost == len(played)
    assert len(row.form) == 5


def test_relegated_team_has_page_but_not_in_table(data):
    # West Ham sits out odd-numbered sample seasons, including 2025-26.
    assert "west-ham" in data.teams
    assert data.teams["west-ham"].rank is None
    assert data.teams["west-ham"].record is None
    assert "West Ham" not in {r.name for r in data.table}


def test_upcoming_fixtures_have_probabilities(data):
    assert data.fixtures
    for f in data.fixtures:
        assert f.p_home + f.p_draw + f.p_away == pytest.approx(1.0)
    dates = [f.date for f in data.fixtures]
    assert dates == sorted(dates)


def test_matrix_covers_all_pairs(data):
    n = len(data.current_teams)
    assert sum(len(v) for v in data.matrix.values()) == n * (n - 1)


@pytest.fixture(scope="module")
def client(data):
    return TestClient(create_app(lambda: data))


@pytest.mark.parametrize("path", ["/", "/predictions/", "/teams/", "/team/arsenal/", "/team/nottm-forest/"])
def test_pages_render(client, path):
    resp = client.get(path)
    assert resp.status_code == 200
    assert "<html" in resp.text
    assert "static/style.css" in resp.text


def test_team_page_content(client, data):
    html = client.get("/team/arsenal/").text
    assert "Arsenal" in html
    assert 'id="chart-data"' in html
    assert "Recent matches" in html


def test_unknown_team_404(client):
    resp = client.get("/team/not-a-team/")
    assert resp.status_code == 404
    assert "Page not found" in resp.text


def test_ratings_json(client, data):
    payload = client.get("/api/ratings.json").json()
    assert payload["season"] == data.current_season
    assert len(payload["ratings"]) == len(data.table)


def test_static_assets_served(client):
    for asset in ("style.css", "chart.js", "predictor.js", "sort.js"):
        assert client.get(f"/static/{asset}").status_code == 200


def test_names_are_escaped(matches):
    evil = [dict(m) for m in matches]
    for m in evil:
        if m["home_team"] == "Arsenal":
            m["home_team"] = "<script>x</script>"
        if m["away_team"] == "Arsenal":
            m["away_team"] = "<script>x</script>"
    d = build_site_data(evil, simple_engine(evil), today=date(2025, 8, 1))
    html = render.render_index(d)
    assert "<script>x</script>" not in html
    pred = render.render_predictions(d)
    assert "</script>x" not in pred.split('id="matrix">')[1].split("</script>")[0]


def test_static_build(tmp_path, data):
    out = tmp_path / "site"
    build.build(data, out, base_path="/PremierLeagueELO/")
    for rel in ("index.html", "predictions/index.html", "teams/index.html", "404.html",
                "api/ratings.json", "static/style.css", ".nojekyll", "team/arsenal/index.html"):
        assert (out / rel).exists(), rel
    assert len(list((out / "team").iterdir())) == len(data.teams)
    assert 'href="../../static/style.css"' in (out / "team/arsenal/index.html").read_text()
    assert 'href="/PremierLeagueELO/static/style.css"' in (out / "404.html").read_text()
    json.loads((out / "api/ratings.json").read_text())
