"""Freeze the site to static files: ``python -m webapp.build --out site``."""
from __future__ import annotations

import argparse
import shutil
from pathlib import Path

from webapp import render
from webapp.model import SiteData, load_site_data


def build(data: SiteData, out: Path, base_path: str = "/") -> list[Path]:
    if out.exists():
        shutil.rmtree(out)
    pages = {
        "index.html": render.render_index(data),
        "predictions/index.html": render.render_predictions(data),
        "teams/index.html": render.render_teams(data),
        "404.html": render.render_not_found(data, root=base_path),
        "api/ratings.json": render.render_ratings_json(data),
    }
    for slug in data.teams:
        pages[f"team/{slug}/index.html"] = render.render_team(data, slug)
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
    args = parser.parse_args(argv)
    base = "/" + args.base_path.strip("/") + "/" if args.base_path.strip("/") else "/"
    written = build(load_site_data(), args.out, base)
    print(f"Wrote {len(written)} pages to {args.out}/")


if __name__ == "__main__":
    main()
