"""Render pages to HTML strings. Shared by the FastAPI app and the static build.

Every page links with paths relative to itself (``root``), so the same HTML
works under FastAPI at ``/`` and on GitHub Pages under ``/<repo>/``.
"""
from __future__ import annotations

import json
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from webapp.model import SiteData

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


def _render(template: str, data: SiteData, root: str, **ctx) -> str:
    return _env.get_template(template).render(data=data, root=root, **ctx)


def render_index(data: SiteData) -> str:
    return _render("index.html", data, "./", active="ratings")


def render_predictions(data: SiteData) -> str:
    return _render("predictions.html", data, "../", active="predictions")


def render_teams(data: SiteData) -> str:
    teams = sorted(data.teams.values(), key=lambda t: t.name)
    return _render("teams.html", data, "../", active="teams", teams=teams)


def render_team(data: SiteData, slug: str) -> str | None:
    team = data.teams.get(slug)
    if team is None:
        return None
    return _render("team.html", data, "../../", active="teams", team=team)


def render_not_found(data: SiteData, root: str = "/") -> str:
    return _render("404.html", data, root, active="")


def render_ratings_json(data: SiteData) -> str:
    return json.dumps(data.ratings_json(), indent=2)
