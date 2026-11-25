"""FBref saved pages -> one row per FBref player x squad x season."""

import logging

import pandas as pd

from tactiq.ingest.context import Context
from tactiq.ingest.sources import fbref

log = logging.getLogger(__name__)

IDENTITY = ["fbref_id", "fbref_team_id", "season"]
DESCRIPTIVE = ["player", "nation", "position", "squad", "fbref_comp_id", "birth_year"]


def run(ctx: Context) -> None:
    source = ctx.cfg.sources["fbref"]
    pages = fbref.find_pages(ctx.paths.raw, ctx.cfg.seasons, source.tables)

    per_table: dict[str, list[pd.DataFrame]] = {t: [] for t in source.tables}
    for (season, table), page in pages.items():
        df = fbref.parse_page(page)
        df["season"] = season
        per_table[table].append(df)

    # Shooting and misc list every player who played; keeper lists goalkeepers only.
    base_table = "shooting" if "shooting" in per_table else source.tables[0]
    merged = pd.concat(per_table[base_table], ignore_index=True)
    for table, frames in per_table.items():
        if table == base_table:
            continue
        stats = pd.concat(frames, ignore_index=True)[IDENTITY + list(fbref.STAT_COLUMNS[table])]
        merged = merged.merge(stats, on=IDENTITY, how="left", validate="one_to_one")

    comps = ctx.fbref_competitions
    merged = merged[merged["fbref_comp_id"].isin(comps)]
    merged.insert(0, "league", merged["fbref_comp_id"].map(comps))
    merged = merged.sort_values(["league", "season", "squad", "player"]).reset_index(drop=True)
    ctx.write("fbref_player_team_seasons", merged)
    log.info("fbref: %d player-squad-season rows from %d pages", len(merged), len(pages))
