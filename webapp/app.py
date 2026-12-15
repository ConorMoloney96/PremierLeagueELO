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


def create_app(loader: Callable[[], SiteData] = load_site_data) -> FastAPI:
    app = FastAPI(title="Premier League ELO", docs_url="/api/docs")
    app.mount("/static", StaticFiles(directory=render.STATIC), name="static")
    state: dict[str, SiteData] = {}

    def data() -> SiteData:
        if "data" not in state:
            state["data"] = loader()
        return state["data"]

    @app.get("/", response_class=HTMLResponse)
    def index() -> str:
        return render.render_index(data())

    @app.get("/predictions/", response_class=HTMLResponse)
    def predictions() -> str:
        return render.render_predictions(data())

    @app.get("/teams/", response_class=HTMLResponse)
    def teams() -> str:
        return render.render_teams(data())

    @app.get("/team/{slug}/", response_class=HTMLResponse)
    def team(slug: str) -> str:
        html = render.render_team(data(), slug)
        if html is None:
            raise HTTPException(status_code=404)
        return html

    for path in ("/predictions", "/teams"):
        app.add_api_route(path, lambda p=path: RedirectResponse(p + "/"), include_in_schema=False)

    @app.get("/team/{slug}", include_in_schema=False)
    def team_redirect(slug: str) -> RedirectResponse:
        return RedirectResponse(f"/team/{slug}/")

    @app.get("/api/ratings.json")
    def ratings() -> Response:
        return Response(render.render_ratings_json(data()), media_type="application/json")

    @app.exception_handler(404)
    def not_found(request, exc) -> HTMLResponse:
        return HTMLResponse(render.render_not_found(data()), status_code=404)

    return app


app = create_app()
