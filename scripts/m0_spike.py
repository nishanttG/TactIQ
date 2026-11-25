"""M0 data spike: what does each source actually give us? (docs/architecture.md §14, ADR 012)

Throwaway exploration script, not part of the package. Downloads are cached under data/raw/,
and a column report per source/season is written to data/reports/m0/.

Usage:
    uv run python scripts/m0_spike.py understat --league ENG --season 2024-25
    uv run python scripts/m0_spike.py fbref --league ENG --season 2024-25 --tables keepers defense
    uv run python scripts/m0_spike.py transfermarkt
    uv run python scripts/m0_spike.py wikidata
"""

import argparse
import json
import logging
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
REPORTS = ROOT / "data" / "reports" / "m0"

SD_LEAGUES = {
    "ENG": "ENG-Premier League",
    "ESP": "ESP-La Liga",
    "GER": "GER-Bundesliga",
    "ITA": "ITA-Serie A",
    "FRA": "FRA-Ligue 1",
}

log = logging.getLogger("m0")


def sd_season(label: str) -> str:
    """'2024-25' -> '2425' (soccerdata's season code)."""
    start = int(label[:4])
    return f"{start % 100:02d}{(start + 1) % 100:02d}"


def profile(df: pd.DataFrame, name: str) -> dict[str, Any]:
    """Columns, row count and share of empty cells per column."""
    flat = df.copy()
    if isinstance(flat.columns, pd.MultiIndex):
        flat.columns = [" | ".join(str(p) for p in col if str(p)) for col in flat.columns]
    flat = flat.reset_index()
    empty = flat.isna().mean().round(3)
    report = {
        "name": name,
        "rows": len(flat),
        "columns": len(flat.columns),
        "empty_share": {col: float(v) for col, v in empty.items()},
        "fully_empty_columns": [col for col, v in empty.items() if v == 1.0],
        "sample_row": {k: str(v) for k, v in flat.iloc[0].items()} if len(flat) else {},
    }
    print(f"\n=== {name}: {report['rows']} rows x {report['columns']} columns")
    for col, v in empty.items():
        flag = "  <-- EMPTY" if v == 1.0 else (f"  ({v:.0%} empty)" if v > 0 else "")
        print(f"  {col}{flag}")
    return report


def save(report: dict[str, Any], filename: str) -> None:
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / filename).write_text(json.dumps(report, indent=2, ensure_ascii=False))
    log.info("wrote %s", REPORTS / filename)


def run_understat(league: str, season: str) -> None:
    import soccerdata as sd

    us = sd.Understat(
        leagues=SD_LEAGUES[league], seasons=sd_season(season), data_dir=RAW / "understat"
    )
    t0 = time.monotonic()
    players = us.read_player_season_stats()
    save(
        profile(players, f"understat players {league} {season}"),
        f"understat_players_{league}_{season}.json",
    )
    print(f"\nunderstat done in {time.monotonic() - t0:.0f}s")


def run_fbref(league: str, season: str, tables: list[str]) -> None:
    import soccerdata as sd

    fb = sd.FBref(leagues=SD_LEAGUES[league], seasons=sd_season(season), data_dir=RAW / "fbref")
    for table in tables:
        t0 = time.monotonic()
        try:
            df = fb.read_player_season_stats(stat_type=table)
        except Exception as exc:  # noqa: BLE001 - spike: record any failure and move on
            print(f"\n=== fbref {table} {league} {season}: FAILED {type(exc).__name__}: {exc}")
            save(
                {"name": f"fbref {table}", "error": f"{type(exc).__name__}: {exc}"},
                f"fbref_{table}_{league}_{season}.json",
            )
            continue
        save(
            profile(df, f"fbref {table} {league} {season}"), f"fbref_{table}_{league}_{season}.json"
        )
        print(f"  ({time.monotonic() - t0:.0f}s)")


TM_BASE = "https://pub-e682421888d945d684bcae8890b0ec20.r2.dev/data"
TM_FILES = [
    "competitions",
    "clubs",
    "players",
    "player_valuations",
    "transfers",
    "games",
    "appearances",
    "game_events",
    "game_lineups",
]


def run_transfermarkt() -> None:
    dest = RAW / "transfermarkt"
    dest.mkdir(parents=True, exist_ok=True)
    for name in TM_FILES:
        path = dest / f"{name}.csv.gz"
        if not path.exists():
            url = f"{TM_BASE}/{name}.csv.gz"
            log.info("downloading %s", url)
            # The server rejects Python's default User-Agent ("Python-urllib/x.y") with 403.
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (TactIQ)"})
            tmp = path.with_suffix(".part")
            try:
                with urllib.request.urlopen(req, timeout=60) as resp:
                    tmp.write_bytes(resp.read())
                tmp.rename(path)  # only complete downloads land in the cache
            except Exception as exc:  # noqa: BLE001 - spike: record any failure and move on
                tmp.unlink(missing_ok=True)
                print(f"\n=== transfermarkt {name}: FAILED {type(exc).__name__}: {exc}")
                continue
        df = pd.read_csv(path, low_memory=False)
        report = profile(df, f"transfermarkt {name}")
        for col in ("date", "last_season", "season"):
            if col in df.columns:
                report[f"{col}_range"] = [str(df[col].min()), str(df[col].max())]
                print(f"  {col} range: {df[col].min()} .. {df[col].max()}")
        save(report, f"transfermarkt_{name}.json")


WIKIDATA_QUERY = """
SELECT ?prop ?propLabel (COUNT(?player) AS ?n) WHERE {
  VALUES ?prop { wd:P2446 wd:P5750 }
  ?prop wikibase:directClaim ?claim .
  ?player ?claim ?id .
  SERVICE wikibase:label { bd:serviceParam wikibase:language "en". }
} GROUP BY ?prop ?propLabel
"""

WIKIDATA_PROPS = """
SELECT ?prop ?propLabel WHERE {
  ?prop wikibase:propertyType wikibase:ExternalId ;
        rdfs:label ?propLabel .
  FILTER(LANG(?propLabel) = "en")
  FILTER(CONTAINS(LCASE(?propLabel), "understat") || CONTAINS(LCASE(?propLabel), "fbref")
      || CONTAINS(LCASE(?propLabel), "transfermarkt player"))
}
"""


def sparql(query: str) -> list[dict[str, Any]]:
    url = "https://query.wikidata.org/sparql?" + urllib.parse.urlencode(
        {"query": query, "format": "json"}
    )
    req = urllib.request.Request(url, headers={"User-Agent": "TactIQ-M0-spike/0.1 (research)"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.load(resp)["results"]["bindings"]  # type: ignore[no-any-return]


def run_wikidata() -> None:
    props = sparql(WIKIDATA_PROPS)
    print("\n=== wikidata ID properties")
    for row in props:
        print(f"  {row['prop']['value'].rsplit('/', 1)[-1]}  {row['propLabel']['value']}")
    counts = sparql(WIKIDATA_QUERY)
    print("\n=== wikidata players with each ID")
    for row in counts:
        print(f"  {row['propLabel']['value']}: {row['n']['value']}")
    save({"properties": props, "counts": counts}, "wikidata.json")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="source", required=True)
    for name in ("understat", "fbref"):
        p = sub.add_parser(name)
        p.add_argument("--league", default="ENG", choices=sorted(SD_LEAGUES))
        p.add_argument("--season", default="2024-25")
        if name == "fbref":
            p.add_argument(
                "--tables",
                nargs="+",
                default=["standard", "keepers", "defense", "passing", "misc", "possession"],
            )
    sub.add_parser("transfermarkt")
    sub.add_parser("wikidata")
    args = parser.parse_args()

    if args.source == "understat":
        run_understat(args.league, args.season)
    elif args.source == "fbref":
        run_fbref(args.league, args.season, args.tables)
    elif args.source == "transfermarkt":
        run_transfermarkt()
    else:
        run_wikidata()


if __name__ == "__main__":
    main()
