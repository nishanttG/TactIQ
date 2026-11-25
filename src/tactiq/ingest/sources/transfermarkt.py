"""Transfermarkt open dataset (dcaribou/transfermarkt-datasets, CC0-1.0)."""

from pathlib import Path

import pandas as pd

from tactiq.ingest.download import download

BASE_URL = "https://pub-e682421888d945d684bcae8890b0ec20.r2.dev/data"
# Only what v1 uses: profiles, values, clubs, and lineups (squads and match positions).
# `appearances` is incomplete for some seasons, so it is not used (docs/design/01-ingestion.md).
FILES = ("clubs", "players", "player_valuations", "games", "game_lineups")


def raw_dir(raw_root: Path) -> Path:
    return raw_root / "transfermarkt"


def fetch(raw_root: Path) -> list[Path]:
    """Download any missing files. Existing files are reused as a cache."""
    return [
        download(f"{BASE_URL}/{name}.csv.gz", raw_dir(raw_root) / f"{name}.csv.gz")
        for name in FILES
    ]


def read(raw_root: Path, name: str, usecols: list[str] | None = None) -> pd.DataFrame:
    return pd.read_csv(raw_dir(raw_root) / f"{name}.csv.gz", usecols=usecols, low_memory=False)
