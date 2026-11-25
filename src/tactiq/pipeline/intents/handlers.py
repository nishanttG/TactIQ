"""Intent handlers: which facts and table each kind of question gets (ADR 008)."""

from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from tactiq.analytics.metrics import BY_NAME, SIMILARITY_METRICS
from tactiq.analytics.positions import COMPATIBLE_ROLES
from tactiq.core.config import load_app_config
from tactiq.core.errors import EntityNotFound
from tactiq.pipeline.data import Store
from tactiq.pipeline.intents.common import (
    COVERAGE,
    ROLE_SINGULAR,
    metrics_for,
    player_facts,
)
from tactiq.pipeline.render import render_fact
from tactiq.pipeline.schemas import EvidenceItem, Fact, ResolvedPlayer, ScreenSpec
from tactiq.retrieval import search, web


@dataclass
class Evidence:
    facts: dict[str, Fact]
    table: list[dict[str, Any]] = field(default_factory=list)
    coverage_note: str | None = None
    warnings: list[str] = field(default_factory=list)
    passages: list[EvidenceItem] = field(default_factory=list)


def _metric_table(
    facts: dict[str, Fact], slots: list[str], metrics: list[str]
) -> list[dict[str, Any]]:
    rows = []
    for metric in metrics:
        row: dict[str, Any] = {"metric": BY_NAME[metric].label}
        present = False
        for slot in slots:
            name = facts.get(f"{slot}.name")
            col = str(name.value) if name else slot
            value = facts.get(f"{slot}.{metric}")
            pct = facts.get(f"{slot}.{metric}.pct")
            row[col] = render_fact(value) if value else "n/a"
            row[f"{col} (percentile)"] = f"{round(pct.value)}" if pct else "n/a"
            present = present or value is not None
        if present:
            rows.append(row)
    return rows


def _season_of(day: str) -> str:
    year, month = int(day[:4]), int(day[5:7])
    start = year if month >= 7 else year - 1
    return f"{start}-{(start + 1) % 100:02d}"


def scout_report(store: Store, players: list[ResolvedPlayer]) -> Evidence:
    p = players[0]
    facts = player_facts(store, "p1", p.player_id, p.season)
    row = store.row(p.player_id, p.season)
    group = str(row["position_group"])

    sim = similar_players(store, p.player_id, p.season, p.season, limit=5)
    for i, s in enumerate(sim.itertuples(), start=1):
        facts[f"sim{i}.name"] = Fact(
            id=f"sim{i}.name",
            label=f"Similar player {i}",
            value=s.name,
            unit="text",
            season=p.season,
        )
    table = _metric_table(facts, ["p1"], metrics_for(group))
    warnings = []
    if row["minutes"] < 900:
        warnings.append(f"Only {int(row['minutes'])} league minutes in {p.season}: small sample.")
    hits = search.for_player(
        p.player_id, f"{p.name} playing style role strengths weaknesses", seasons=[p.season]
    )
    from_web = False
    if not hits:
        club = facts.get("p1.club")
        hits = web.for_player(p.name, str(club.value) if club else None, load_app_config())
        from_web = bool(hits)
    passages = [
        EvidenceItem(
            id=f"e{i}", title=h.title, url=h.url, date=h.date, excerpt=h.text, score=h.score
        )
        for i, h in enumerate(hits, start=1)
    ]
    if from_web:
        warnings.append(
            "No indexed articles on this player; playing-style evidence comes from "
            "live web search results, which are less reliable and may be undated."
        )
    dated = [e for e in passages if e.date]
    stale = sorted({_season_of(e.date) for e in dated} - {p.season})
    if dated and stale and all(_season_of(e.date) != p.season for e in dated):
        warnings.append(
            f"Playing-style evidence comes from articles published in {', '.join(stale)}, "
            f"not {p.season}; the player's role or club may have changed since."
        )
    if not passages:
        warnings.append(
            "No tactical articles about this player in the index; the report uses stats only."
        )
    return Evidence(facts, table, COVERAGE.get(group), warnings, passages)


def comparison(store: Store, players: list[ResolvedPlayer]) -> Evidence:
    facts: dict[str, Fact] = {}
    groups = []
    for p in players:
        groups.append(str(store.row(p.player_id, p.season)["position_group"]))
    shared = [m for m in metrics_for(groups[0]) if all(m in metrics_for(g) for g in groups)]
    for p in players:
        facts.update(player_facts(store, p.slot, p.player_id, p.season, shared))
    facts.update(_leaders(facts, players, shared))
    table = _metric_table(facts, [p.slot for p in players], shared)
    warnings = []
    if len(set(groups)) > 1:
        warnings.append(
            "These players play in different position groups; percentiles compare "
            "each with their own position."
        )
    notes = " ".join(dict.fromkeys(COVERAGE[g] for g in groups if g in COVERAGE))
    return Evidence(facts, table, notes or None, warnings)


LEVEL_MARGIN = 0.05  # values within 5% of each other count as level


def _leaders(
    facts: dict[str, Fact], players: list[ResolvedPlayer], metrics: list[str]
) -> dict[str, Fact]:
    """Who is better on each metric, decided in code so the writer never compares numbers."""
    out: dict[str, Fact] = {}
    for metric in metrics:
        m = BY_NAME[metric]
        if m.higher_is_better is None:
            continue
        values = [
            (p.name, facts[f"{p.slot}.{metric}"].value)
            for p in players
            if f"{p.slot}.{metric}" in facts
        ]
        if len(values) < len(players):
            continue
        ranked = sorted(values, key=lambda nv: nv[1], reverse=m.higher_is_better)
        best, runner = ranked[0][1], ranked[1][1]
        scale = max(abs(best), abs(runner), 1e-9)
        leader = "level" if abs(best - runner) / scale < LEVEL_MARGIN else ranked[0][0]
        fid = f"cmp.{metric}.leader"
        out[fid] = Fact(id=fid, label=f"Better on {m.label.lower()}", value=leader, unit="text")
    return out


def similar_players(
    store: Store,
    player_id: int,
    target_season: str,
    candidate_season: str,
    limit: int = 10,
    candidates: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Most similar candidate player-seasons (computed on the fly for any candidate season)."""
    target = store.row(player_id, target_season)
    group, role = str(target["position_group"]), target["role"]
    metrics = list(SIMILARITY_METRICS[group])  # type: ignore[index]
    p = store.percentiles
    p = p[
        (p["pool_type"] == "position_group")
        & (p["position_group"] == group)
        & p["metric"].isin(metrics)
    ]
    wide = p.pivot_table(
        index=["player_id", "season"], columns="metric", values="percentile"
    ).reindex(columns=metrics)
    if (player_id, target_season) not in wide.index:
        return pd.DataFrame(columns=["player_id", "season", "name", "similarity"])
    target_row = wide.loc[[(player_id, target_season)]].fillna(50).to_numpy()[0]
    tvec = (target_row - 50) / 50

    pool = candidates if candidates is not None else store.features
    pool = pool[
        (pool["season"] == candidate_season)
        & (pool["player_id"] != player_id)
        & (pool["minutes"] >= 900)
    ]
    allowed = COMPATIBLE_ROLES.get(str(role), frozenset({role}))
    pool = pool[pool["role"].isin(allowed)]
    keys = list(zip(pool["player_id"], pool["season"], strict=True))
    keys = [k for k in keys if k in wide.index]
    if not keys:
        return pd.DataFrame(columns=["player_id", "season", "name", "similarity"])
    mat = (wide.loc[keys].fillna(50).to_numpy() - 50) / 50
    denom = np.linalg.norm(mat, axis=1) * (np.linalg.norm(tvec) or 1.0)
    sims = np.divide(mat @ tvec, denom, out=np.zeros(len(keys)), where=denom > 0)
    out = pd.DataFrame(keys, columns=["player_id", "season"]).assign(similarity=sims)
    out = out.merge(pool[["player_id", "season", "name"]], on=["player_id", "season"])
    return out.sort_values("similarity", ascending=False).head(limit).reset_index(drop=True)


# Key output shown for each candidate in a similarity list, by position group.
SIMILAR_SHOWCASE = {
    "GK": ["save_pct", "goals_against_p90"],
    "DF": ["def_actions_p90", "npga_p90"],
    "MF": ["npga_p90", "def_actions_p90"],
    "FW": ["npga_p90", "shots_p90"],
}
ROW_KEYS = {"name", "club", "age", "value", "minutes", "role", "league"}


def _filter(f: pd.DataFrame, spec: ScreenSpec) -> pd.DataFrame:
    if spec.roles:
        f = f[f["role"].isin(spec.roles)]
    elif spec.position_group:
        f = f[f["position_group"] == spec.position_group]
    if spec.leagues:
        f = f[f["league"].isin(spec.leagues)]
    if spec.min_age is not None:
        f = f[f["age"] >= spec.min_age]
    if spec.max_age is not None:
        f = f[f["age"] < spec.max_age + 1]
    if spec.max_value_eur is not None:
        value = f["value_end_eur"].fillna(f["value_start_eur"])
        f = f[value <= spec.max_value_eur]
    return f[f["minutes"] >= (spec.min_minutes or 900)]


def _range_facts(facts: dict[str, Fact], n: int) -> dict[str, Fact]:
    """Lowest and highest age, value and minutes in the list, so the writer never computes them."""
    out: dict[str, Fact] = {}
    for key, label in (("age", "Age"), ("value", "Market value"), ("minutes", "League minutes")):
        values = [facts[f"r{i}.{key}"] for i in range(1, n + 1) if f"r{i}.{key}" in facts]
        if not values:
            continue
        lo = min(values, key=lambda f: f.value)
        hi = max(values, key=lambda f: f.value)
        for which, fact in (("min", lo), ("max", hi)):
            fid = f"screen.{key}_{which}"
            label_text = f"{label}, {'lowest' if which == 'min' else 'highest'} in list"
            out[fid] = fact.model_copy(update={"id": fid, "label": label_text})
    return out


def screen(store: Store, spec: ScreenSpec, season: str, players: list[ResolvedPlayer]) -> Evidence:
    f = _filter(store.features[store.features["season"] == season], spec)
    warnings: list[str] = []
    facts: dict[str, Fact] = {}

    if spec.similar_to:
        if not players:
            raise EntityNotFound(f"Could not identify {spec.similar_to!r}.")
        target = players[0]
        group = str(store.row(target.player_id, target.season)["position_group"])
        shown = SIMILAR_SHOWCASE.get(group, [])
        rows = similar_players(
            store, target.player_id, target.season, season, limit=spec.limit, candidates=f
        ).merge(f, on=["player_id", "season", "name"])
        target_facts = player_facts(store, "p1", target.player_id, target.season, shown)
        facts.update(
            {
                k: v
                for k, v in target_facts.items()
                if k.split(".", 1)[1]
                in {"name", "season", "role", "age", "club", *shown, *(f"{m}.pct" for m in shown)}
            }
        )
        sort_metric = None
        warnings.append(
            f"Similarity compares {target.name}'s {target.season} profile with {season} players "
            "on shooting, creating, defensive-action and discipline percentiles; passing and "
            "positional style are not measured."
        )
    else:
        sort_metric = spec.metric or "npga_p90"
        shown = [sort_metric]
        rows = (
            f.dropna(subset=[sort_metric])
            .sort_values(sort_metric, ascending=spec.ascending)
            .head(spec.limit)
        )

    table = []
    for i, r in enumerate(rows.to_dict("records"), start=1):
        slot = f"r{i}"
        rf = player_facts(store, slot, int(r["player_id"]), season, shown)
        keep = ROW_KEYS | set(shown) | {f"{m}.pct" for m in shown}
        facts.update({k: v for k, v in rf.items() if k.split(".", 1)[1] in keep})
        line: dict[str, Any] = {
            "rank": i,
            "player": r["name"],
            "club": rf[f"{slot}.club"].value if f"{slot}.club" in rf else "",
            "role": ROLE_SINGULAR.get(str(r["role"]), ""),
            "age": render_fact(rf[f"{slot}.age"]) if f"{slot}.age" in rf else "n/a",
            "value": render_fact(rf[f"{slot}.value"]) if f"{slot}.value" in rf else "n/a",
            "minutes": int(r["minutes"]),
        }
        for metric in shown:
            fact = rf.get(f"{slot}.{metric}")
            line[BY_NAME[metric].label] = render_fact(fact) if fact else "n/a"
        if sort_metric is None:
            line["similarity"] = round(float(r["similarity"]), 2)
            facts[f"{slot}.similarity"] = Fact(
                id=f"{slot}.similarity",
                label="Similarity",
                value=float(r["similarity"]),
                unit="similarity",
            )
        table.append(line)

    if not table:
        warnings.append("No players match all the filters.")
    facts.update(_range_facts(facts, len(table)))
    facts["screen.count"] = Fact(
        id="screen.count", label="Players listed", value=len(table), unit="count"
    )
    facts["screen.season"] = Fact(id="screen.season", label="Season", value=season, unit="text")
    groups = set(rows["position_group"]) if len(rows) else set()
    note = " ".join(COVERAGE[g] for g in sorted(groups) if g in COVERAGE) or None
    return Evidence(facts, table, note, warnings)
