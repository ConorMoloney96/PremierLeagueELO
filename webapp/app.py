"""FastAPI app: ``uvicorn webapp.app:app --reload``.

Data is loaded once at start-up. Set ``PL_ELO_DB`` to point at the pipeline's
SQLite database (default ``data/premier_league.db``).
"""
from __future__ import annotations

from typing import Callable

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

from webapp import render
from webapp.model import SiteData, load_site_data
from webapp.seo import SiteMeta


def create_app(loader: Callable[[], SiteData] = load_site_data, meta: SiteMeta | None = None) -> FastAPI:
    meta = meta or SiteMeta.from_env()
    app = FastAPI(title="Premier League ELO", docs_url="/api/docs")
    app.mount("/static", StaticFiles(directory=render.STATIC), name="static")
    state: dict[str, SiteData] = {}

    def data() -> SiteData:
        if "data" not in state:
            state["data"] = loader()
        return state["data"]

    @app.get("/", response_class=HTMLResponse)
    def index() -> str:
        return render.render_index(data(), meta)

    @app.get("/predictions/", response_class=HTMLResponse)
    def predictions() -> str:
        return render.render_predictions(data(), meta)

    @app.get("/teams/", response_class=HTMLResponse)
    def teams() -> str:
        return render.render_teams(data(), meta)

    @app.get("/feedback/", response_class=HTMLResponse)
    def feedback() -> str:
        return render.render_feedback(data(), meta)

    @app.get("/team/{slug}/", response_class=HTMLResponse)
    def team(slug: str) -> str:
        html = render.render_team(data(), slug, meta)
        if html is None:
            raise HTTPException(status_code=404)
        return html

    for path in ("/predictions", "/teams", "/feedback"):
        app.add_api_route(path, lambda p=path: RedirectResponse(p + "/"), include_in_schema=False)

    @app.get("/team/{slug}", include_in_schema=False)
    def team_redirect(slug: str) -> RedirectResponse:
        return RedirectResponse(f"/team/{slug}/")

    @app.get("/api/ratings.json")
    def ratings() -> Response:
        return Response(render.render_ratings_json(data()), media_type="application/json")

    @app.get("/robots.txt", include_in_schema=False)
    def robots() -> Response:
        return Response(render.render_robots(meta), media_type="text/plain")

    @app.get("/sitemap.xml", include_in_schema=False)
    def sitemap() -> Response:
        xml = render.render_sitemap(data(), meta)
        if xml is None:
            raise HTTPException(status_code=404)
        return Response(xml, media_type="application/xml")

    @app.exception_handler(404)
    def not_found(request, exc) -> HTMLResponse:
        return HTMLResponse(render.render_not_found(data(), meta=meta), status_code=404)

    return app


app = create_app()
