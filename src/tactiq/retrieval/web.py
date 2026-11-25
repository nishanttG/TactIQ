"""Live web search fallback (Tavily) for players the article index does not cover.

Results are cached on disk by query, so repeated questions cost no credits. Domains that opt out
of AI use are excluded (config/app.yaml `retrieval.web_exclude_domains`).
"""

import json
import logging
import urllib.error
import urllib.request
from functools import cache

import diskcache

from tactiq.core.config import PROJECT_ROOT, AppConfig, get_secrets
from tactiq.ingest.text import normalize
from tactiq.retrieval.search import Passage

log = logging.getLogger(__name__)
ENDPOINT = "https://api.tavily.com/search"


@cache
def _cache() -> diskcache.Cache:
    return diskcache.Cache(str(PROJECT_ROOT / ".cache" / "web"))


def _search(query: str, app: AppConfig) -> list[dict[str, object]]:
    key = json.dumps([query, app.retrieval.web_max_results, app.retrieval.web_exclude_domains])
    cached = _cache().get(key)
    if cached is not None:
        return list(cached)
    api_key = get_secrets().tavily_api_key
    if not api_key:
        log.info("TAVILY_API_KEY not set; web fallback skipped")
        return []
    body = json.dumps(
        {
            "query": query,
            "search_depth": "basic",
            "max_results": app.retrieval.web_max_results,
            "exclude_domains": app.retrieval.web_exclude_domains,
        }
    ).encode()
    req = urllib.request.Request(
        ENDPOINT,
        data=body,
        method="POST",
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            results = list(json.load(resp).get("results", []))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        log.warning("web search failed: %s", exc)
        return []
    _cache().set(key, results)
    return results


def for_player(name: str, club: str | None, app: AppConfig) -> list[Passage]:
    """Web passages that mention the player's surname, best first."""
    if not app.retrieval.web_fallback:
        return []
    query = f"{name} {club or ''} footballer playing style scouting report".strip()
    surname = normalize(name).split()[-1]
    excluded = tuple(app.retrieval.web_exclude_domains)
    out = []
    for r in _search(query, app):
        url, text = str(r.get("url", "")), str(r.get("content", ""))
        host = url.split("/")[2] if url.count("/") >= 2 else ""
        if any(host == d or host.endswith("." + d) for d in excluded):
            continue  # defence in depth: the API should already exclude these
        if surname not in normalize(text) or len(text.split()) < 25:
            continue
        out.append(
            Passage(
                chunk_id=url,
                text=text,
                title=str(r.get("title") or ""),
                url=url,
                date=str(r.get("published_date") or "")[:10],
                source="web",
                score=float(str(r.get("score") or 0.0)),
            )
        )
    return out
