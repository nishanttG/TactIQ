"""Wikidata: FBref player ID <-> Transfermarkt player ID pairs (CC0)."""

import urllib.parse
from pathlib import Path

import pandas as pd

from tactiq.ingest.download import download

# P5750 = FBref player ID, P2446 = Transfermarkt player ID.
QUERY = "SELECT ?fbref ?tm WHERE { ?p wdt:P5750 ?fbref ; wdt:P2446 ?tm . }"
ENDPOINT = "https://query.wikidata.org/sparql"


def path(raw_root: Path) -> Path:
    return raw_root / "wikidata" / "fbref_tm.csv"


def fetch(raw_root: Path) -> Path:
    url = f"{ENDPOINT}?{urllib.parse.urlencode({'query': QUERY})}"
    return download(url, path(raw_root), accept="text/csv")


def read(raw_root: Path) -> pd.DataFrame:
    """Columns: fbref_id (str), tm_player_id (int). Rows with non-numeric TM IDs are dropped."""
    df = pd.read_csv(path(raw_root), dtype=str).rename(columns={"fbref": "fbref_id", "tm": "tm"})
    df["tm_player_id"] = pd.to_numeric(df["tm"], errors="coerce")
    df = df.dropna(subset=["fbref_id", "tm_player_id"])
    df["tm_player_id"] = df["tm_player_id"].astype("int64")
    return df[["fbref_id", "tm_player_id"]].drop_duplicates()
