"""Site-wide SEO, analytics and feedback settings, plus sitemap.xml and robots.txt.

Settings come from environment variables (or ``webapp.build`` flags):

- ``PL_ELO_SITE_URL``: the public address, e.g. ``https://footballelostats.com/``.
  Used for canonical links, social preview tags and the sitemap. Leave unset for
  local runs: pages then carry no absolute URLs and no sitemap is written.
- ``PL_ELO_ANALYTICS``: ``<provider>:<id>``, one of ``goatcounter:<code>``,
  ``plausible:<domain>``, ``cloudflare:<token>`` or ``ga4:<G-measurement id>``.
  Unset means no analytics script at all.
- ``PL_ELO_GOOGLE_VERIFICATION``: the ``content`` value of Google Search
  Console's HTML-tag verification method.
- ``PL_ELO_FEEDBACK``: where the feedback form sends messages, either
  ``github:<owner>/<repo>`` (opens a pre-filled public issue) or
  ``formspree:<form id>`` (emails the form's owner). Unset means this
  project's GitHub issues.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from xml.sax.saxutils import escape

SITE_NAME = "Football ELO Stats"
ANALYTICS_PROVIDERS = ("goatcounter", "plausible", "cloudflare", "ga4")

# IDs end up inside <script> tags and URLs, so only allow characters real IDs use.
_ID_PATTERN = {
    "goatcounter": r"[a-z0-9-]{1,63}",
    "plausible": r"[a-z0-9.-]{1,253}",
    "cloudflare": r"[A-Za-z0-9]{16,64}",
    "ga4": r"G-[A-Z0-9]{4,20}",
}

FEEDBACK_PROVIDERS = ("github", "formspree")
DEFAULT_FEEDBACK = "github:ConorMoloney96/PremierLeagueELO"
_FEEDBACK_PATTERN = {
    "github": r"[A-Za-z0-9-]{1,39}/[A-Za-z0-9._-]{1,100}",
    "formspree": r"[A-Za-z0-9]{4,32}",
}


def normalise_site_url(url: str) -> str:
    url = (url or "").strip()
    if not url:
        return ""
    if not re.fullmatch(r"https?://[A-Za-z0-9.-]+(:\d+)?(/[A-Za-z0-9._~/-]*)?", url):
        raise ValueError(f"site URL must look like https://example.com/, got {url!r}")
    return url.rstrip("/") + "/"


def parse_analytics(value: str) -> tuple[str, str] | None:
    value = (value or "").strip()
    if not value:
        return None
    provider, _, ident = value.partition(":")
    provider = provider.strip().lower()
    ident = ident.strip()
    if provider not in ANALYTICS_PROVIDERS:
        raise ValueError(f"analytics provider must be one of {', '.join(ANALYTICS_PROVIDERS)}, got {provider!r}")
    if not re.fullmatch(_ID_PATTERN[provider], ident):
        raise ValueError(f"invalid {provider} id {ident!r}")
    return provider, ident


def parse_feedback(value: str) -> tuple[str, str]:
    """``(provider, form action URL)`` for a ``PL_ELO_FEEDBACK`` value."""
    provider, _, ident = ((value or "").strip() or DEFAULT_FEEDBACK).partition(":")
    provider = provider.strip().lower()
    ident = ident.strip()
    if provider not in FEEDBACK_PROVIDERS:
        raise ValueError(f"feedback provider must be one of {', '.join(FEEDBACK_PROVIDERS)}, got {provider!r}")
    if not re.fullmatch(_FEEDBACK_PATTERN[provider], ident):
        raise ValueError(f"invalid {provider} feedback id {ident!r}")
    if provider == "github":
        return provider, f"https://github.com/{ident}/issues/new"
    return provider, f"https://formspree.io/f/{ident}"


@dataclass(frozen=True)
class SiteMeta:
    site_url: str = ""  # absolute, ends with "/"; "" when unknown
    analytics: tuple[str, str] | None = None
    google_verification: str = ""
    feedback: tuple[str, str] = parse_feedback("")  # (provider, form action URL)

    @classmethod
    def create(cls, site_url: str = "", analytics: str = "", google_verification: str = "",
               feedback: str = "") -> "SiteMeta":
        token = (google_verification or "").strip()
        if token and not re.fullmatch(r"[A-Za-z0-9_-]{10,100}", token):
            raise ValueError(f"invalid Google verification token {token!r}")
        return cls(normalise_site_url(site_url), parse_analytics(analytics), token,
                   parse_feedback(feedback))

    @classmethod
    def from_env(cls) -> "SiteMeta":
        return cls.create(
            os.environ.get("PL_ELO_SITE_URL", ""),
            os.environ.get("PL_ELO_ANALYTICS", ""),
            os.environ.get("PL_ELO_GOOGLE_VERIFICATION", ""),
            os.environ.get("PL_ELO_FEEDBACK", ""),
        )

    def url(self, path: str = "") -> str:
        """Absolute URL of a page path such as ``team/arsenal/``; "" if no site URL."""
        return self.site_url + path.lstrip("/") if self.site_url else ""


def sitemap_xml(meta: SiteMeta, paths: list[str], lastmod: str) -> str:
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for path in paths:
        lines.append(f"  <url><loc>{escape(meta.url(path))}</loc><lastmod>{escape(lastmod)}</lastmod></url>")
    lines.append("</urlset>")
    return "\n".join(lines) + "\n"


def robots_txt(meta: SiteMeta) -> str:
    text = "User-agent: *\nAllow: /\n"
    if meta.site_url:
        text += f"\nSitemap: {meta.url('sitemap.xml')}\n"
    return text
