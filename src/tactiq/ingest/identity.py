"""Match FBref clubs and players to Transfermarkt IDs (ADR 011, docs/design/01-ingestion.md §6)."""

import logging
from pathlib import Path
from typing import Any, cast

import numpy as np
import pandas as pd
import yaml
from rapidfuzz import fuzz
from scipy.optimize import linear_sum_assignment

from tactiq.core.config import CONFIG_DIR
from tactiq.core.errors import ConfigError, QualityGateError
from tactiq.ingest.text import club_key, normalize

log = logging.getLogger(__name__)

MIN_TEAM_SCORE = 50.0
MIN_PLAYER_SCORE = 85.0
MIN_PLAYER_MARGIN = 10.0

# Transfermarkt candidates per (team_id, season).
ClubPools = dict[tuple[Any, Any], pd.DataFrame]


def load_overrides(name: str, path: Path | None = None) -> dict[str, Any]:
    path = path or CONFIG_DIR / name
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    overrides = data.get("overrides") or {}
    if not isinstance(overrides, dict):
        raise ConfigError(f"{path.name}: 'overrides' must be a mapping")
    return overrides


# --- Teams -------------------------------------------------------------------


def match_teams(
    fb: pd.DataFrame, tm_teams: pd.DataFrame, overrides: dict[str, int] | None = None
) -> pd.DataFrame:
    """One-to-one FBref squad -> TM club per league-season.

    fb: columns league, season, fbref_team_id, squad. tm_teams: league, season, team_id, name.
    Returns league, season, fbref_team_id, squad, team_id, tm_name, score, method.
    Raises QualityGateError if any squad cannot be matched.
    """
    overrides = overrides or {}
    squads = fb[["league", "season", "fbref_team_id", "squad"]].drop_duplicates()
    out: list[dict[str, Any]] = []
    problems: list[str] = []

    for (league, season), fb_group in squads.groupby(["league", "season"]):
        tm_group = tm_teams[(tm_teams["league"] == league) & (tm_teams["season"] == season)]
        fb_rows = cast(list[dict[str, Any]], fb_group.to_dict("records"))
        tm_rows = cast(list[dict[str, Any]], tm_group.to_dict("records"))

        fixed = {r["squad"]: int(overrides[r["squad"]]) for r in fb_rows if r["squad"] in overrides}
        free_fb = [r for r in fb_rows if r["squad"] not in fixed]
        free_tm = [r for r in tm_rows if r["team_id"] not in set(fixed.values())]
        for r in fb_rows:
            if r["squad"] in fixed:
                name = next((t["name"] for t in tm_rows if t["team_id"] == fixed[r["squad"]]), None)
                out.append(
                    {
                        **r,
                        "team_id": fixed[r["squad"]],
                        "tm_name": name,
                        "score": 100.0,
                        "method": "override",
                    }
                )

        if len(free_fb) > len(free_tm):
            problems.append(
                f"{league} {season}: {len(free_fb)} FBref squads but only "
                f"{len(free_tm)} Transfermarkt clubs"
            )
            continue
        scores = np.array(
            [
                [fuzz.WRatio(club_key(f["squad"]), club_key(t["name"])) for t in free_tm]
                for f in free_fb
            ]
        )
        rows, cols = linear_sum_assignment(-scores) if len(free_fb) else ([], [])
        for i, j in zip(rows, cols, strict=True):
            score = float(scores[i, j])
            if score < MIN_TEAM_SCORE:
                problems.append(
                    f"{league} {season}: '{free_fb[i]['squad']}' best match "
                    f"'{free_tm[j]['name']}' scores only {score:.0f}"
                )
            out.append(
                {
                    **free_fb[i],
                    "team_id": int(free_tm[j]["team_id"]),
                    "tm_name": free_tm[j]["name"],
                    "score": score,
                    "method": "name",
                }
            )

    if problems:
        raise QualityGateError(
            "Some FBref squads could not be matched to Transfermarkt clubs. Add them to "
            "config/team_names.yaml:\n  " + "\n  ".join(problems)
        )
    return pd.DataFrame(out).sort_values(["league", "season", "squad"]).reset_index(drop=True)


# --- Players -----------------------------------------------------------------


def _name_variants(name: str) -> set[str]:
    norm = normalize(name)
    parts = norm.split()
    variants = {norm}
    if len(parts) > 1:
        variants.add(parts[-1])  # "Rodrigo Hernández" vs TM "Rodri" fails; "Rodri" vs "Rodri" ok
    return variants


def _name_score(a: str, b: str) -> float:
    best = 0.0
    for x in _name_variants(a):
        for y in _name_variants(b):
            if " " in x or " " in y or x == y:
                best = max(best, fuzz.token_sort_ratio(x, y), fuzz.token_set_ratio(x, y))
    return best


def match_players(
    fb: pd.DataFrame,
    tm_pts: pd.DataFrame,
    tm_players: pd.DataFrame,
    team_xref: pd.DataFrame,
    wikidata: pd.DataFrame | None,
    overrides: dict[str, Any] | None = None,
) -> pd.DataFrame:
    """Match each FBref player-squad-season row to a TM player in the same club-season.

    Returns one row per FBref row: fbref_id, fbref_team_id, season, player_id (nullable),
    team_id, method, score.
    """
    overrides = {str(k): int(v["transfermarkt"]) for k, v in (overrides or {}).items()}
    wd = (
        dict(zip(wikidata["fbref_id"], wikidata["tm_player_id"], strict=True))
        if wikidata is not None
        else {}
    )

    rows = fb[["fbref_id", "fbref_team_id", "season", "player", "birth_year"]].merge(
        team_xref[["fbref_team_id", "season", "team_id"]],
        on=["fbref_team_id", "season"],
        how="left",
    )
    people = tm_players.set_index("player_id")
    cands = tm_pts[["player_id", "team_id", "season"]].copy()
    cands["name"] = cands["player_id"].map(people["name"])
    cands["birth_year"] = cands["player_id"].map(people["date_of_birth"].dt.year)
    cands = cands.dropna(subset=["name"])  # a few Transfermarkt records have no name
    by_club: ClubPools = {(key[0], key[1]): g for key, g in cands.groupby(["team_id", "season"])}

    results: list[dict[str, Any]] = []
    for r in cast(list[dict[str, Any]], rows.to_dict("records")):
        fbref_id = str(r["fbref_id"])
        player = str(r["player"])
        birth_year = r["birth_year"]
        pool = by_club.get((r["team_id"], r["season"]))
        result: dict[str, Any] = {
            "fbref_id": fbref_id,
            "fbref_team_id": r["fbref_team_id"],
            "season": r["season"],
            "team_id": r["team_id"],
            "player_id": None,
            "method": None,
            "score": None,
        }
        if pool is None:
            results.append(result)
            continue
        in_pool = set(pool["player_id"])

        if fbref_id in overrides:
            result.update(player_id=overrides[fbref_id], method="override", score=100.0)
        elif wd.get(fbref_id) in in_pool:
            result.update(player_id=int(wd[fbref_id]), method="wikidata", score=100.0)
        else:
            same_year = (
                pool
                if pd.isna(birth_year)
                else pool[pool["birth_year"].isna() | (pool["birth_year"] == birth_year)]
            )
            scored = sorted(
                (
                    (_name_score(player, str(n)), pid)
                    for pid, n in zip(same_year["player_id"], same_year["name"], strict=True)
                ),
                reverse=True,
            )
            if scored:
                best, pid = scored[0]
                runner_up = scored[1][0] if len(scored) > 1 else 0.0
                if normalize(player) == normalize(
                    str(same_year.loc[same_year["player_id"] == pid, "name"].iloc[0])
                ):
                    result.update(player_id=int(pid), method="exact", score=100.0)
                elif best >= MIN_PLAYER_SCORE and best - runner_up >= MIN_PLAYER_MARGIN:
                    result.update(player_id=int(pid), method="fuzzy", score=best)
        results.append(result)

    out = pd.DataFrame(results)
    out = _propagate(out, by_club)
    out = _drop_duplicate_targets(out)
    out["player_id"] = out["player_id"].astype("Int64")
    out["team_id"] = out["team_id"].astype("Int64")
    return out


def _propagate(out: pd.DataFrame, by_club: ClubPools) -> pd.DataFrame:
    """Reuse an FBref ID's match from another season when that TM player is in this club-season."""
    known = (
        out.dropna(subset=["player_id"])
        .groupby("fbref_id")["player_id"]
        .agg(lambda s: s.mode().iloc[0])
        .to_dict()
    )
    for i in out.index[out["player_id"].isna()]:
        pid = known.get(out.at[i, "fbref_id"])
        pool = by_club.get((out.at[i, "team_id"], out.at[i, "season"]))
        if pid is not None and pool is not None and pid in set(pool["player_id"]):
            out.loc[i, ["player_id", "method", "score"]] = [pid, "propagated", 100.0]
    return out


def _drop_duplicate_targets(out: pd.DataFrame) -> pd.DataFrame:
    """Two FBref rows claiming one TM player-club-season: keep the stronger, else neither."""
    rank = {"override": 5, "wikidata": 4, "exact": 3, "propagated": 2, "fuzzy": 1}
    out = out.assign(_rank=out["method"].map(rank).fillna(0) * 1000 + out["score"].fillna(0))
    matched = out.dropna(subset=["player_id"])
    dupes = matched[matched.duplicated(["player_id", "team_id", "season"], keep=False)]
    for _, group in dupes.groupby(["player_id", "team_id", "season"]):
        ordered = group.sort_values("_rank", ascending=False)
        top, second = ordered.iloc[0]["_rank"], ordered.iloc[1]["_rank"]
        losers = ordered.index[1:] if top > second else ordered.index
        out.loc[losers, ["player_id", "method", "score"]] = [None, "conflict", None]
    return out.drop(columns="_rank")


def require_all_teams_matched(team_xref: pd.DataFrame, fb: pd.DataFrame) -> None:
    missing = set(map(tuple, fb[["fbref_team_id", "season"]].drop_duplicates().to_numpy())) - set(
        map(tuple, team_xref[["fbref_team_id", "season"]].to_numpy())
    )
    if missing:
        raise QualityGateError(f"{len(missing)} FBref squad-seasons have no club match")
