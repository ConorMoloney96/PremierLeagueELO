"""Freeze the site to static files: ``python -m webapp.build --out site``."""
from __future__ import annotations

import argparse
import os
import shutil
from pathlib import Path

from webapp import render
from webapp.model import SiteData, load_site_data
from webapp.seo import SiteMeta


def build(data: SiteData, out: Path, base_path: str = "/", meta: SiteMeta | None = None) -> list[Path]:
    meta = meta or SiteMeta.from_env()
    if out.exists():
        shutil.rmtree(out)
    pages = {
        "index.html": render.render_index(data, meta),
        "predictions/index.html": render.render_predictions(data, meta),
        "teams/index.html": render.render_teams(data, meta),
        "feedback/index.html": render.render_feedback(data, meta),
        "404.html": render.render_not_found(data, root=base_path, meta=meta),
        "api/ratings.json": render.render_ratings_json(data),
        "robots.txt": render.render_robots(meta),
    }
    for slug in data.teams:
        pages[f"team/{slug}/index.html"] = render.render_team(data, slug, meta)
    sitemap = render.render_sitemap(data, meta)
    if sitemap:
        pages["sitemap.xml"] = sitemap
    written = []
    for rel, content in pages.items():
        path = out / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        written.append(path)
    shutil.copytree(render.STATIC, out / "static")
    (out / ".nojekyll").touch()
    return written


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="site", type=Path)
    parser.add_argument(
        "--base-path",
        default="/",
        help="URL path the site is served under, e.g. /PremierLeagueELO/ on GitHub Pages "
        "(only used by the 404 page, which can be served at any depth)",
    )
    parser.add_argument(
        "--site-url",
        default=os.environ.get("PL_ELO_SITE_URL", ""),
        help="public address for canonical links, social tags and sitemap.xml, "
        "e.g. https://footballelostats.com/ (default: $PL_ELO_SITE_URL)",
    )
    parser.add_argument(
        "--analytics",
        default=os.environ.get("PL_ELO_ANALYTICS", ""),
        help="page-view analytics as provider:id, e.g. goatcounter:footballelostats "
        "(default: $PL_ELO_ANALYTICS; empty for none)",
    )
    parser.add_argument(
        "--google-verification",
        default=os.environ.get("PL_ELO_GOOGLE_VERIFICATION", ""),
        help="Google Search Console HTML-tag token (default: $PL_ELO_GOOGLE_VERIFICATION)",
    )
    parser.add_argument(
        "--feedback",
        default=os.environ.get("PL_ELO_FEEDBACK", ""),
        help="where the feedback form sends messages: github:<owner>/<repo> or formspree:<form id> "
        "(default: $PL_ELO_FEEDBACK, else this project's Formspree form)",
    )
    args = parser.parse_args(argv)
    base = "/" + args.base_path.strip("/") + "/" if args.base_path.strip("/") else "/"
    meta = SiteMeta.create(args.site_url, args.analytics, args.google_verification, args.feedback)
    written = build(load_site_data(), args.out, base, meta)
    print(f"Wrote {len(written)} pages to {args.out}/")


if __name__ == "__main__":
    main()
