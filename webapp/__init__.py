"""Web front end for Premier League ELO ratings.

The app is rendered from one in-memory ``SiteData`` object, built by
``webapp.model.build_site_data``. It can be served live with FastAPI
(``uvicorn webapp.app:app``) or frozen to static HTML for GitHub Pages
(``python -m webapp.build``).
"""
