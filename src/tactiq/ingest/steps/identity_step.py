"""Identity step: team and player crosswalks between FBref and Transfermarkt."""

import logging

from tactiq.core.errors import SourceError
from tactiq.ingest import identity
from tactiq.ingest.context import Context
from tactiq.ingest.sources import wikidata

log = logging.getLogger(__name__)


def run(ctx: Context) -> None:
    fb = ctx.tables["fbref_player_team_seasons"]

    team_xref = identity.match_teams(
        fb, ctx.tables["teams"], identity.load_overrides("team_names.yaml")
    )
    identity.require_all_teams_matched(team_xref, fb)
    ctx.write("team_xref", team_xref)

    pairs = None
    if ctx.source_enabled("wikidata"):
        try:
            wikidata.fetch(ctx.paths.raw)
            pairs = wikidata.read(ctx.paths.raw)
        except SourceError as exc:
            log.warning("Wikidata unavailable, matching by name only: %s", exc)
    else:
        log.info("Wikidata disabled; matching by name only")
    ctx.notes["wikidata_pairs"] = 0 if pairs is None else len(pairs)

    player_xref = identity.match_players(
        fb,
        ctx.tables["player_team_seasons_tm"],
        ctx.tables["players"],
        team_xref,
        pairs,
        identity.load_overrides("player_overrides.yaml"),
    )
    ctx.write("player_xref", player_xref)
    counts = player_xref["method"].fillna("unmatched").value_counts().to_dict()
    log.info("player matching: %s", counts)
