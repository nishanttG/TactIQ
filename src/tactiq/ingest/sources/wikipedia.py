"""Wikipedia "Style of play" sections as the coverage baseline for the text lane (CC BY-SA 4.0).

Wikidata maps Transfermarkt player IDs (P2446) to English Wikipedia articles; the MediaWiki API
returns the playing-style section. Resumable: one JSON file per player (or a `.none` marker when
the article has no such section), skipped on reruns.

Wikimedia's User-Agent policy requires contact details for automated use and throttles clients
without them (HTTP 429), so `WIKIMEDIA_CONTACT` must be set in .env.
"""

import json
import logging
import re
import time
import urllib.parse
from pathlib import Path
from typing import Any

import pandas as pd
from lxml import html as lxml_html

from tactiq.core.config import get_secrets
from tactiq.core.errors import SourceError
from tactiq.ingest.download import download
from tactiq.ingest.sources.articles import _get

log = logging.getLogger(__name__)

SPARQL = (
    "SELECT ?tm ?article WHERE { ?p wdt:P2446 ?tm . ?article schema:about ?p ; "
    "schema:isPartOf <https://en.wikipedia.org/> . }"
)
API = "https://en.wikipedia.org/w/api.php"
STYLE = re.compile(r"style of play|playing style|player profile|^style$|profile", re.IGNORECASE)
REF = re.compile(r"\[\d+\]|\[citation needed\]|\[note \d+\]")


def folder(raw_root: Path) -> Path:
    return raw_root / "articles" / "wikipedia"


def user_agent() -> str:
    contact = get_secrets().wikimedia_contact
    if not contact:
        raise SourceError(
            "Set WIKIMEDIA_CONTACT in .env (an email or URL Wikimedia can reach you at). "
            "Wikimedia requires it for automated API use: "
            "https://foundation.wikimedia.org/wiki/Policy:User-Agent_policy"
        )
    return f"TactIQ/0.1 ({contact}) personal research project"


def titles(raw_root: Path) -> pd.DataFrame:
    """Transfermarkt player ID -> English Wikipedia title (cached CSV)."""
    path = folder(raw_root) / "tm_to_enwiki.csv"
    url = "https://query.wikidata.org/sparql?" + urllib.parse.urlencode({"query": SPARQL})
    download(url, path, accept="text/csv")
    df = pd.read_csv(path, dtype=str)
    df["player_id"] = pd.to_numeric(df["tm"], errors="coerce")
    df["title"] = df["article"].str.rsplit("/", n=1).str[-1].map(urllib.parse.unquote)
    return df.dropna(subset=["player_id"]).drop_duplicates("player_id")[["player_id", "title"]]


def _parse(params: dict[str, str], pause_s: float) -> dict[str, Any]:
    query = urllib.parse.urlencode(
        {"action": "parse", "redirects": "1", **params, "format": "json", "formatversion": "2"}
    )
    data = json.loads(_get(f"{API}?{query}", pause_s, user_agent=user_agent()))
    parsed = data.get("parse") if isinstance(data, dict) else None
    return parsed if isinstance(parsed, dict) else {}


def style_section(title: str, pause_s: float = 1.0) -> str | None:
    sections = _parse({"page": title, "prop": "sections"}, pause_s).get("sections", [])
    match = next((s for s in sections if STYLE.search(str(s.get("line", "")))), None)
    if match is None:
        return None
    html = _parse({"page": title, "prop": "text", "section": str(match["index"])}, pause_s).get(
        "text", ""
    )
    if not html:
        return None
    doc = lxml_html.fromstring(html)
    for bad in doc.xpath("//sup|//table|//style|//*[contains(@class,'mw-editsection')]"):
        bad.drop_tree()
    paras = [REF.sub("", p.text_content()).strip() for p in doc.xpath("//p")]
    text = "\n".join(p for p in paras if len(p.split()) > 8)
    return text if len(text.split()) >= 60 else None


def fetch(raw_root: Path, player_ids: list[int], pause_s: float = 1.0) -> dict[str, int]:
    user_agent()  # fail fast if the contact is not configured
    out_dir = folder(raw_root) / "articles"
    out_dir.mkdir(parents=True, exist_ok=True)
    mapping = titles(raw_root).set_index("player_id")["title"]
    counts = {"saved": 0, "existing": 0, "no_article": 0, "no_style_section": 0, "failed": 0}
    for i, pid in enumerate(player_ids, start=1):
        path, none_marker = out_dir / f"{pid}.json", out_dir / f"{pid}.none"
        if path.exists() or none_marker.exists():
            counts["existing"] += 1
            continue
        title = mapping.get(pid)
        if title is None:
            counts["no_article"] += 1
            continue
        try:
            text = style_section(str(title), pause_s)
        except SourceError as exc:
            log.warning("wikipedia %s: %s", title, exc)
            counts["failed"] += 1
            continue
        if text is None:
            none_marker.touch()  # remembered so reruns skip it
            counts["no_style_section"] += 1
            continue
        url = "https://en.wikipedia.org/wiki/" + urllib.parse.quote(str(title))
        record = {
            "source": "wikipedia",
            "url": url,
            "title": f"{title} (Wikipedia: style of play)",
            "date": None,
            "player_id": int(pid),
            "text": text,
            "license": "CC BY-SA 4.0",
            "fetched": time.strftime("%Y-%m-%d"),
        }
        path.write_text(json.dumps(record, ensure_ascii=False))
        counts["saved"] += 1
        if i % 200 == 0:
            log.info("wikipedia: %d/%d %s", i, len(player_ids), counts)
    return counts
