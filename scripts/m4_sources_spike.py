"""M4 spike: can we collect articles from these sites, and how far back do they go?

For each site: robots.txt rules, sitemaps, archive size and date range (sampled), and whether
article pages may be fetched. Polite: one request at a time with a pause. Throwaway script.

Usage: uv run python scripts/m4_sources_spike.py
"""

import gzip
import json
import re
import time
import urllib.error
import urllib.request
import urllib.robotparser
from pathlib import Path

UA = "Mozilla/5.0 (compatible; TactIQ/0.1; personal research project)"
PAUSE_S = 1.5
OUT = Path(__file__).resolve().parents[1] / "data" / "reports" / "m4"

SITES = {
    "totalfootballanalysis": "https://totalfootballanalysis.com",
    "theanalyst": "https://theanalyst.com",
    "spielverlagerung": "https://spielverlagerung.com",
    "breakingthelines": "https://breakingthelines.com",
    "bbc": "https://www.bbc.co.uk",
    "guardian": "https://www.theguardian.com",
}
LOC = re.compile(r"<loc>\s*([^<\s]+)\s*</loc>")
LASTMOD = re.compile(r"<lastmod>\s*([^<\s]+)\s*</lastmod>")


def get(url: str) -> tuple[int, str]:
    time.sleep(PAUSE_S)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = resp.read()
            if url.endswith(".gz") or body[:2] == b"\x1f\x8b":
                body = gzip.decompress(body)
            return resp.status, body.decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return exc.code, ""
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return 0, str(exc)


def check_site(name: str, base: str) -> dict[str, object]:
    report: dict[str, object] = {"site": name, "base": base}
    status, robots_txt = get(f"{base}/robots.txt")
    report["robots_status"] = status
    rp = urllib.robotparser.RobotFileParser()
    rp.parse(robots_txt.splitlines())
    report["crawl_delay"] = rp.crawl_delay(UA)
    sitemaps = re.findall(r"(?im)^sitemap:\s*(\S+)", robots_txt) or [f"{base}/sitemap.xml"]
    report["robots_sitemaps"] = sitemaps[:10]
    # Lines that block AI/ML use or all bots are worth reading by hand.
    report["robots_notes"] = [
        line.strip()
        for line in robots_txt.splitlines()
        if re.search(r"(?i)disallow:\s*/\s*$|gptbot|ai|ccbot|training|tdm", line)
    ][:12]

    # Walk one level of sitemap index, then sample child sitemaps.
    status, root = get(sitemaps[0])
    report["sitemap_status"] = status
    children = LOC.findall(root)
    is_index = "<sitemapindex" in root
    report["sitemap_is_index"] = is_index
    report["child_sitemaps"] = len(children) if is_index else 0
    sample_urls: list[str] = []
    lastmods: list[str] = LASTMOD.findall(root)
    if is_index and children:
        picks = sorted({0, len(children) // 2, len(children) - 1})
        for i in picks:
            s, body = get(children[i])
            urls = LOC.findall(body)
            sample_urls += urls
            lastmods += LASTMOD.findall(body)
            report.setdefault("child_samples", []).append(  # type: ignore[union-attr]
                {"sitemap": children[i], "status": s, "urls": len(urls)}
            )
        report["child_sitemap_names"] = [*children[:5], "...", *children[-5:]]
    else:
        sample_urls = children
    report["sample_url_count"] = len(sample_urls)
    report["sample_urls"] = sample_urls[:8]
    dates = sorted(d[:10] for d in lastmods if re.match(r"\d{4}-\d{2}-\d{2}", d))
    report["lastmod_range"] = [dates[0], dates[-1]] if dates else None

    if sample_urls:
        article = next((u for u in sample_urls if u.count("/") >= 4), sample_urls[0])
        report["article_allowed_by_robots"] = rp.can_fetch(UA, article)
        s, html = get(article)
        report["article_status"] = s
        report["article_bytes"] = len(html)
        report["article_url"] = article
    return report


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    results = []
    for name, base in SITES.items():
        print(f"\n=== {name}")
        r = check_site(name, base)
        results.append(r)
        for k, v in r.items():
            if k not in ("site", "base"):
                print(f"  {k}: {v}")
    (OUT / "sources.json").write_text(json.dumps(results, indent=2))
    print(f"\nwrote {OUT / 'sources.json'}")


if __name__ == "__main__":
    main()
