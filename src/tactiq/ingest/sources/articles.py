"""Public football articles for the text lane (ADR 012, docs/design/00-data-spike.md §5).

Only sites whose robots.txt and terms allow this use. Discovery reads the site's sitemaps;
fetching is polite (one request at a time, a pause between requests, robots.txt checked per URL)
and resumable: each article is saved as soon as it is fetched, and saved articles are skipped.
"""

import gzip
import http.client
import json
import logging
import re
import time
import urllib.error
import urllib.request
import urllib.robotparser
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import trafilatura

from tactiq.core.errors import SourceError
from tactiq.ingest.download import USER_AGENT

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Site:
    name: str
    base: str
    sitemap_index: str
    sitemap_filter: str  # regex for the child sitemaps that list articles
    article_types: tuple[str, ...]  # first URL path segment to keep; empty keeps all


SITES = {
    "tfa": Site(
        name="tfa",
        base="https://totalfootballanalysis.com",
        sitemap_index="https://totalfootballanalysis.com/sitemap_index.xml",
        sitemap_filter=r"/post-sitemap\d*\.xml$",
        article_types=(
            "player-analysis",
            "team-analysis",
            "head-coach-analysis",
            "match-analysis",
            "set-piece-analysis",
            "data-analysis",
            "analysis",
        ),
    ),
}
LOC_LASTMOD = re.compile(r"<loc>([^<]+)</loc>\s*(?:<lastmod>([^<]+)</lastmod>)?")


def site_dir(raw_root: Path, site: Site) -> Path:
    return raw_root / "articles" / site.name


def _get(url: str, pause_s: float, attempts: int = 3, user_agent: str = USER_AGENT) -> str:
    """GET with a pause before each request; retries dropped transfers, 5xx and 429.

    On 429 the server's Retry-After (seconds) is respected, capped at two minutes.
    """
    req = urllib.request.Request(url, headers={"User-Agent": user_agent})
    body = b""
    for attempt in range(1, attempts + 1):
        time.sleep(pause_s * attempt)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                body = bytes(resp.read())
            break
        except urllib.error.HTTPError as exc:
            retryable = exc.code == 429 or exc.code >= 500
            if not retryable or attempt == attempts:
                raise SourceError(f"HTTP {exc.code}: {url}") from exc
            if exc.code == 429:
                wait = exc.headers.get("Retry-After", "")
                time.sleep(min(float(wait) if wait.isdigit() else 30.0, 120.0))
        except (urllib.error.URLError, TimeoutError, OSError, http.client.HTTPException) as exc:
            if attempt == attempts:
                raise SourceError(f"{type(exc).__name__}: {url}") from exc
        log.info("retrying %s (attempt %d)", url, attempt + 1)
    if body[:2] == b"\x1f\x8b":
        body = gzip.decompress(body)
    return body.decode("utf-8", errors="replace")


def discover(raw_root: Path, site: Site, pause_s: float = 1.5) -> pd.DataFrame:
    """List the site's article URLs from its sitemaps; cached as index.csv."""
    out = site_dir(raw_root, site) / "index.csv"
    if out.exists():
        return pd.read_csv(out)
    index = _get(site.sitemap_index, pause_s)
    children = [u for u, _ in LOC_LASTMOD.findall(index) if re.search(site.sitemap_filter, u)]
    rows = []
    for child in children:
        rows += LOC_LASTMOD.findall(_get(child, pause_s))
    df = pd.DataFrame(rows, columns=["url", "lastmod"])
    df["type"] = df["url"].str.extract(r"^https?://[^/]+/([^/]+)/")[0]
    if site.article_types:
        df = df[df["type"].isin(site.article_types)]
    df["lastmod"] = pd.to_datetime(df["lastmod"], errors="coerce", utc=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False)
    return df


def _slug(url: str) -> str:
    return re.sub(r"[^a-z0-9-]+", "-", url.rstrip("/").split("/", 3)[-1].lower())[:150]


def extract(html: str, url: str, source: str) -> dict[str, object] | None:
    """Main text and metadata, or None if the page has no real article text."""
    doc = trafilatura.bare_extraction(html, url=url, with_metadata=True, favor_precision=True)
    if doc is None:
        return None
    meta = doc if isinstance(doc, dict) else doc.as_dict()  # dict in some trafilatura versions
    text = meta.get("text")
    if not text or len(text) < 500:
        return None
    return {
        "source": source,
        "url": url,
        "title": meta.get("title"),
        "date": meta.get("date"),
        "author": meta.get("author"),
        "text": text,
    }


def fetch(raw_root: Path, site: Site, urls: list[str], pause_s: float = 2.5) -> dict[str, int]:
    """Fetch and extract articles. Saves <slug>.json per article; skips ones already saved."""
    folder = site_dir(raw_root, site) / "articles"
    folder.mkdir(parents=True, exist_ok=True)
    # RobotFileParser.read() sends Python's default User-Agent, which some hosts answer with 403;
    # the parser then treats the whole site as forbidden. Fetch it ourselves instead.
    robots = urllib.robotparser.RobotFileParser()
    robots.parse(_get(f"{site.base}/robots.txt", pause_s).splitlines())
    counts = {"saved": 0, "skipped_existing": 0, "blocked_by_robots": 0, "failed": 0, "no_text": 0}
    for i, url in enumerate(urls, start=1):
        path = folder / f"{_slug(url)}.json"
        if path.exists():
            counts["skipped_existing"] += 1
            continue
        if not robots.can_fetch(USER_AGENT, url):
            counts["blocked_by_robots"] += 1
            continue
        try:
            html = _get(url, pause_s)
        except SourceError as exc:
            log.warning("skip %s", exc)
            counts["failed"] += 1
            continue
        # Keep the raw page so extraction can be redone later without fetching again.
        (folder / f"{_slug(url)}.html.gz").write_bytes(gzip.compress(html.encode("utf-8")))
        record = extract(html, url, site.name)
        if record is None:
            counts["no_text"] += 1
            continue
        path.write_text(json.dumps(record, ensure_ascii=False))
        counts["saved"] += 1
        if i % 20 == 0:
            log.info("%s: %d/%d processed %s", site.name, i, len(urls), counts)
    return counts
