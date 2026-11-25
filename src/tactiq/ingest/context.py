"""State shared by the ingestion steps of one run."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

from tactiq.core.config import IngestConfig, Paths
from tactiq.core.seasons import parse_season


@dataclass
class Context:
    cfg: IngestConfig
    paths: Paths
    tables: dict[str, pd.DataFrame] = field(default_factory=dict)
    notes: dict[str, Any] = field(default_factory=dict)

    @property
    def season_years(self) -> list[int]:
        """Start years of the configured seasons: "2020-21" -> 2020."""
        return [parse_season(s) for s in self.cfg.seasons]

    @property
    def tm_competitions(self) -> dict[str, str]:
        """Transfermarkt competition ID -> canonical league code."""
        return {lg.transfermarkt: lg.code for lg in self.cfg.leagues}

    @property
    def fbref_competitions(self) -> dict[int, str]:
        """FBref competition ID -> canonical league code."""
        return {lg.fbref: lg.code for lg in self.cfg.leagues}

    def source_enabled(self, name: str) -> bool:
        source = self.cfg.sources.get(name)
        return source is not None and source.enabled

    def write(self, name: str, df: pd.DataFrame) -> Path:
        """Keep a table for later steps and write it to data/processed/<name>.parquet."""
        self.tables[name] = df
        self.paths.processed.mkdir(parents=True, exist_ok=True)
        path = self.paths.processed / f"{name}.parquet"
        df.to_parquet(path, index=False)
        return path
