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


@pytest.mark.parametrize("path", ["/", "/predictions/", "/teams/", "/feedback/", "/team/arsenal/", "/team/nottm-forest/"])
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
    for rel in ("index.html", "predictions/index.html", "teams/index.html", "feedback/index.html", "404.html",
                "api/ratings.json", "static/style.css", ".nojekyll", "team/arsenal/index.html"):
        assert (out / rel).exists(), rel
    assert len(list((out / "team").iterdir())) == len(data.teams)
    assert 'href="../../static/style.css"' in (out / "team/arsenal/index.html").read_text()
    assert 'href="/PremierLeagueELO/static/style.css"' in (out / "404.html").read_text()
    json.loads((out / "api/ratings.json").read_text())


# --- SEO and analytics -------------------------------------------------------

from webapp.seo import SiteMeta, parse_analytics  # noqa: E402

META = SiteMeta.create("https://footballelostats.com", "goatcounter:footballelostats", "abcDEF123_-xyz")


def test_seo_tags_without_site_url(data):
    html = render.render_team(data, "arsenal", SiteMeta())
    assert "<title>Arsenal ELO Rating" in html
    assert '<meta name="description" content="Arsenal' in html
    assert 'rel="canonical"' not in html
    assert "og:image" not in html
    assert "goatcounter" not in html and "googletagmanager" not in html
    assert render.render_sitemap(data, SiteMeta()) is None


def test_seo_tags_with_site_url(data):
    html = render.render_team(data, "arsenal", META)
    assert '<link rel="canonical" href="https://footballelostats.com/team/arsenal/">' in html
    assert '<meta property="og:image" content="https://footballelostats.com/static/og-image.png">' in html
    assert '"@type":"BreadcrumbList"' in html
    assert 'name="google-site-verification" content="abcDEF123_-xyz"' in html
    assert 'data-goatcounter="https://footballelostats.goatcounter.com/count"' in html
    index = render.render_index(data, META)
    assert 'href="https://footballelostats.com/"' in index
    assert '"@type":"WebSite"' in index
    assert 'name="robots" content="noindex"' in render.render_not_found(data, meta=META)
    assert 'name="robots"' not in index


def test_every_page_has_unique_title_and_description(data):
    pages = [render.render_index(data, META), render.render_predictions(data, META),
             render.render_teams(data, META), render.render_feedback(data, META)] + [render.render_team(data, s, META) for s in data.teams]
    titles = [p.split("<title>")[1].split("</title>")[0] for p in pages]
    descs = [p.split('<meta name="description" content="')[1].split('"')[0] for p in pages]
    assert len(set(titles)) == len(pages)
    assert len(set(descs)) == len(pages)
    assert all(30 <= len(d) <= 300 for d in descs)


@pytest.mark.parametrize("value", ["matomo:1", "goatcounter:bad code", "ga4:UA-123",
                                   'plausible:x" onload="alert(1)'])
def test_bad_analytics_config_is_rejected(value):
    with pytest.raises(ValueError):
        parse_analytics(value)


def test_analytics_providers_render(data):
    for value, needle in [("plausible:footballelostats.com", 'data-domain="footballelostats.com"'),
                          ("ga4:G-ABC123XYZ", "gtag/js?id=G-ABC123XYZ"),
                          ("cloudflare:0123456789abcdef0123", '"token": "0123456789abcdef0123"')]:
        assert needle in render.render_index(data, SiteMeta.create(analytics=value))


def test_sitemap_and_robots(tmp_path, data):
    out = tmp_path / "site"
    build.build(data, out, meta=META)
    sitemap = (out / "sitemap.xml").read_text()
    assert "<loc>https://footballelostats.com/</loc>" in sitemap
    assert "<loc>https://footballelostats.com/team/arsenal/</loc>" in sitemap
    assert sitemap.count("<url>") == 4 + len(data.teams)
    assert f"<lastmod>{data.updated}</lastmod>" in sitemap
    robots = (out / "robots.txt").read_text()
    assert "Sitemap: https://footballelostats.com/sitemap.xml" in robots
    assert (out / "static/og-image.png").exists() and (out / "static/favicon.svg").exists()


def test_app_serves_robots_and_sitemap(data):
    seo_client = TestClient(create_app(lambda: data, META))
    assert "Sitemap:" in seo_client.get("/robots.txt").text
    resp = seo_client.get("/sitemap.xml")
    assert resp.status_code == 200 and "<urlset" in resp.text
    plain = TestClient(create_app(lambda: data, SiteMeta()))
    assert plain.get("/sitemap.xml").status_code == 404


# --- Feedback form -----------------------------------------------------------

def test_feedback_through_github_issues(data):
    html = render.render_feedback(data, SiteMeta.create(feedback="github:ConorMoloney96/PremierLeagueELO"))
    assert 'action="https://github.com/ConorMoloney96/PremierLeagueELO/issues/new" method="get"' in html
    assert 'name="title"' in html and 'name="body"' in html
    assert 'name="email"' not in html
    assert "will be public" in html


def test_feedback_defaults_to_formspree(data):
    html = render.render_feedback(data, SiteMeta())
    assert 'action="https://formspree.io/f/xgaydddw" method="post"' in html
    assert 'name="subject"' in html and 'name="message"' in html and 'name="email"' in html
    assert "GitHub" not in html


def test_feedback_is_linked_from_every_page(data):
    assert 'href="./feedback/"' in render.render_index(data, META)
    assert 'href="../../feedback/"' in render.render_team(data, "arsenal", META)


@pytest.mark.parametrize("value", ["mailto:a@example.com", "github:no-repo", "formspree:", 'formspree:x"><script>'])
def test_bad_feedback_config_is_rejected(value):
    with pytest.raises(ValueError):
        SiteMeta.create(feedback=value)
