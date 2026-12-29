"""Render pages to HTML strings. Shared by the FastAPI app and the static build.

Every page links with paths relative to itself (``root``), so the same HTML
works under FastAPI at ``/`` and on GitHub Pages under ``/<repo>/``.
"""
from __future__ import annotations

import json
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from webapp import seo
from webapp.model import SiteData
from webapp.seo import SiteMeta

TEMPLATES = Path(__file__).parent / "templates"
STATIC = Path(__file__).parent / "static"

_env = Environment(
    loader=FileSystemLoader(TEMPLATES),
    autoescape=select_autoescape(["html"]),
    trim_blocks=True,
    lstrip_blocks=True,
)


def _signed(value: float) -> str:
    return f"{value:+.0f}" if round(value) != 0 else "0"


def _pct(value: float) -> str:
    return f"{value * 100:.0f}%"


def _tojson_script(value) -> str:
    # Safe to embed inside <script type="application/json">.
    return json.dumps(value, separators=(",", ":")).replace("</", "<\\/")


_env.filters["signed"] = _signed
_env.filters["pct"] = _pct
_env.filters["json_script"] = _tojson_script


def _render(template: str, data: SiteData, root: str, path: str | None,
            meta: SiteMeta | None, **ctx) -> str:
    meta = meta or SiteMeta.from_env()
    return _env.get_template(template).render(
        data=data, root=root, meta=meta, site_name=seo.SITE_NAME,
        canonical=meta.url(path) if path is not None else "", **ctx)


def render_index(data: SiteData, meta: SiteMeta | None = None) -> str:
    return _render("index.html", data, "./", "", meta, active="ratings")


def render_predictions(data: SiteData, meta: SiteMeta | None = None) -> str:
    return _render("predictions.html", data, "../", "predictions/", meta, active="predictions")


def render_teams(data: SiteData, meta: SiteMeta | None = None) -> str:
    teams = sorted(data.teams.values(), key=lambda t: t.name)
    return _render("teams.html", data, "../", "teams/", meta, active="teams", teams=teams)


def render_team(data: SiteData, slug: str, meta: SiteMeta | None = None) -> str | None:
    team = data.teams.get(slug)
    if team is None:
        return None
    return _render("team.html", data, "../../", f"team/{slug}/", meta, active="teams", team=team)


def render_feedback(data: SiteData, meta: SiteMeta | None = None) -> str:
    return _render("feedback.html", data, "../", "feedback/", meta, active="feedback")


def render_not_found(data: SiteData, root: str = "/", meta: SiteMeta | None = None) -> str:
    return _render("404.html", data, root, None, meta, active="", noindex=True)


def page_paths(data: SiteData) -> list[str]:
    """Paths of every indexable page, relative to the site root, for the sitemap."""
    return ["", "predictions/", "teams/", "feedback/"] + [f"team/{slug}/" for slug in sorted(data.teams)]


def render_sitemap(data: SiteData, meta: SiteMeta | None = None) -> str | None:
    meta = meta or SiteMeta.from_env()
    if not meta.site_url:
        return None
    return seo.sitemap_xml(meta, page_paths(data), data.updated)


def render_robots(meta: SiteMeta | None = None) -> str:
    return seo.robots_txt(meta or SiteMeta.from_env())


def render_ratings_json(data: SiteData) -> str:
    return json.dumps(data.ratings_json(), indent=2)
