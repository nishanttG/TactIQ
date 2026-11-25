"""Quality checks and gates (docs/design/01-ingestion.md §7). Writes data/reports/quality.*"""

import json
import logging
from dataclasses import asdict, dataclass
from typing import Any

import pandas as pd

from tactiq.core.errors import QualityGateError
from tactiq.ingest.context import Context

log = logging.getLogger(__name__)


@dataclass
class Gate:
    name: str
    value: float
    threshold: float
    passed: bool
    detail: str = ""


def run(ctx: Context) -> None:
    q = ctx.cfg.quality
    gates: list[Gate] = []
    n_expected = len(ctx.cfg.leagues) * len(ctx.cfg.seasons)

    # 1. Both sources cover every league-season.
    fb = ctx.tables["fbref_player_team_seasons"]
    for name, df in (("transfermarkt", ctx.tables["teams"]), ("fbref", fb)):
        n = df[["league", "season"]].drop_duplicates().shape[0]
        gates.append(Gate(f"{name}_league_seasons", float(n), float(n_expected), n == n_expected))

    # 2. Regular players (by FBref minutes) are matched to Transfermarkt.
    xref = ctx.tables["player_xref"]
    fb_x = fb.merge(xref, on=["fbref_id", "fbref_team_id", "season"], how="left")
    regulars = fb_x[fb_x["minutes_90s"].fillna(0) * 90 >= q.min_minutes_for_gate]
    rate = float(regulars["player_id"].notna().mean()) if len(regulars) else 1.0
    gates.append(
        Gate(
            "regular_player_match_rate",
            rate,
            q.min_match_rate,
            rate >= q.min_match_rate,
            f"{regulars['player_id'].notna().sum()} of {len(regulars)} FBref rows with "
            f">= {q.min_minutes_for_gate} minutes",
        )
    )

    # 3. Matched players have the same birth year in both sources (catches wrong matches).
    pts = ctx.tables["player_team_seasons"]
    born = pts[["player_id", "birth_year", "match_method"]].merge(
        ctx.tables["players"][["player_id", "date_of_birth"]], on="player_id", how="left"
    )
    both = born.dropna(subset=["birth_year", "date_of_birth"])
    agree = both["birth_year"] == both["date_of_birth"].dt.year
    agree_rate = float(agree.mean()) if len(both) else 1.0
    gates.append(
        Gate(
            "birth_year_agreement",
            agree_rate,
            q.min_birth_year_agreement,
            agree_rate >= q.min_birth_year_agreement,
            f"{(~agree).sum()} of {len(both)} disagree",
        )
    )

    report = _report(ctx, gates, fb_x, both[~agree])
    _write(ctx, report)
    failed = [g for g in gates if not g.passed]
    if failed:
        lines = "\n  ".join(
            f"{g.name}: {g.value:.3f} (needs {g.threshold}) {g.detail}" for g in failed
        )
        raise QualityGateError(
            f"{len(failed)} quality gate(s) failed; see "
            f"{ctx.paths.reports / 'quality.md'}\n  {lines}"
        )


def _report(
    ctx: Context, gates: list[Gate], fb_x: pd.DataFrame, birth_mismatch: pd.DataFrame
) -> dict[str, Any]:
    methods = fb_x["method"].fillna("unmatched").value_counts().to_dict()
    by_ls = (
        fb_x.assign(ok=fb_x["player_id"].notna())
        .groupby(["league", "season"])["ok"]
        .mean()
        .round(3)
        .unstack()
        .to_dict()
    )
    unmatched = (
        fb_x[fb_x["player_id"].isna()]
        .assign(minutes=lambda d: (d["minutes_90s"].fillna(0) * 90).round())
        .sort_values("minutes", ascending=False)
        .head(25)[
            ["league", "season", "squad", "player", "fbref_id", "birth_year", "minutes", "method"]
        ]
    )
    return {
        "gates": [asdict(g) for g in gates],
        "row_counts": {name: len(df) for name, df in sorted(ctx.tables.items())},
        "match_methods": methods,
        "match_rate_by_league_season": by_ls,
        "wikidata_pairs": ctx.notes.get("wikidata_pairs", 0),
        "top_unmatched": unmatched.to_dict("records"),
        "birth_year_mismatches": birth_mismatch.head(25).to_dict("records"),
    }


def _table(records: list[dict[str, Any]], index: bool = False) -> str:
    df = pd.DataFrame(records)
    return df.to_markdown(index=index) if not df.empty else "_none_"


def _write(ctx: Context, report: dict[str, Any]) -> None:
    ctx.paths.reports.mkdir(parents=True, exist_ok=True)
    (ctx.paths.reports / "quality.json").write_text(
        json.dumps(report, indent=2, default=str, ensure_ascii=False)
    )
    md = [
        "# Ingestion quality report",
        "",
        "## Gates",
        "",
        "| Gate | Value | Threshold | Result | Detail |",
        "|---|---|---|---|---|",
    ]
    md += [
        f"| {g['name']} | {g['value']:.3f} | {g['threshold']} | "
        f"{'pass' if g['passed'] else '**FAIL**'} | {g['detail']} |"
        for g in report["gates"]
    ]
    md += ["", "## Player matching (FBref rows)", "", "| Method | Rows |", "|---|---|"]
    md += [f"| {k} | {v} |" for k, v in report["match_methods"].items()]
    md += [
        "",
        f"Wikidata ID pairs available: {report['wikidata_pairs']}",
        "",
        "## Match rate by league and season",
        "",
    ]
    rates = pd.DataFrame(report["match_rate_by_league_season"])
    md.append(rates.to_markdown() if not rates.empty else "_none_")
    md += ["", "## Top unmatched FBref players (by minutes)", "", _table(report["top_unmatched"])]
    md += ["", "## Birth-year mismatches", "", _table(report["birth_year_mismatches"])]
    md += ["", "## Row counts", "", "| Table | Rows |", "|---|---|"]
    md += [f"| {k} | {v} |" for k, v in report["row_counts"].items()]
    (ctx.paths.reports / "quality.md").write_text("\n".join(md) + "\n")
    log.info("wrote %s", ctx.paths.reports / "quality.md")
