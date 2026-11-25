"""Retrieval-only evaluation: no LLM (docs/design/04-evaluation.md).

Labels come from the data: a Total Football Analysis `player-analysis` article whose URL names a
player is that player's dedicated scouting report, and its chunks are the relevant passages.
For each such player, every retrieval variant ranks that player's candidate chunks for the query
the pipeline uses, and we measure whether the dedicated report rises above passing mentions.
"""

import json
import logging
import statistics
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from tactiq.core.config import AppConfig, load_app_config
from tactiq.evaluation.run import RESULTS
from tactiq.ingest.text import normalize
from tactiq.retrieval import search
from tactiq.retrieval.search import _rrf

log = logging.getLogger(__name__)
K = 5


def labelled_players() -> pd.DataFrame:
    """player_id, name, relevant article_ids: players with a dedicated player-analysis article."""
    idx = search.index()
    if idx is None:
        return pd.DataFrame()
    arts = idx.articles.reset_index()
    arts = arts[arts["url"].str.contains("/player-analysis/")]
    ent = idx.entities[idx.entities["entity"] == "player"]
    chunk_article = idx.chunks["article_id"]
    linked = ent.assign(article_id=ent["chunk_id"].map(chunk_article))
    from tactiq.pipeline.data import store  # player names

    names = store().people.set_index("player_id")["name"]
    rows = []
    for art in arts.itertuples():
        slug = normalize(str(art.url).rstrip("/").rsplit("/", 1)[-1].replace("-", " "))
        for pid in set(linked.loc[linked["article_id"] == art.article_id, "id"]):
            name = names.get(pid)
            if name and normalize(str(name)) in slug:
                rows.append(
                    {"player_id": int(pid), "name": str(name), "article_id": art.article_id}
                )
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    return df.groupby(["player_id", "name"])["article_id"].agg(set).reset_index()


def _metrics(ranked: list[str], relevant: set[str]) -> dict[str, float]:
    top = ranked[:K]
    first = next((i for i, c in enumerate(ranked[:10], start=1) if c in relevant), None)
    return {
        f"hit@{K}": float(any(c in relevant for c in top)),
        f"precision@{K}": sum(c in relevant for c in top) / K,
        "mrr@10": 1.0 / first if first else 0.0,
    }


def variants(app: AppConfig) -> dict[str, Callable[[pd.DataFrame, str], list[str]]]:
    n = app.retrieval.candidates
    idx = search.index()
    assert idx is not None

    def hybrid(cand: pd.DataFrame, q: str) -> list[str]:
        fused = _rrf([search.rank_bm25(cand, q)[:n], search.rank_dense(cand, q, app, n)])
        return sorted(fused, key=fused.__getitem__, reverse=True)

    def hybrid_rerank(cand: pd.DataFrame, q: str) -> list[str]:
        top = hybrid(cand, q)[:n]
        return [
            c for _, c in search.rerank({c: str(idx.chunks.at[c, "text"]) for c in top}, q, app)
        ]

    return {
        "random order (baseline)": lambda cand, q: list(cand.sample(frac=1, random_state=0).index),
        "bm25": lambda cand, q: search.rank_bm25(cand, q),
        "dense": lambda cand, q: search.rank_dense(cand, q, app, n),
        "dense, wider fetch (4x)": lambda cand, q: search.rank_dense(cand, q, app, n * 4),
        "hybrid (rrf)": hybrid,
        "hybrid + rerank (used)": hybrid_rerank,
        "dense, no player filter": lambda cand, q: search.rank_dense(None, q, app, n * 4),
    }


def run() -> Path:
    app = load_app_config()
    idx = search.index()
    labels = labelled_players()
    if idx is None or labels.empty:
        raise SystemExit("No index or no labelled players; run `make index` first.")
    systems = variants(app)
    per_system: dict[str, list[dict[str, float]]] = {s: [] for s in systems}
    details = []
    for row in labels.to_dict("records"):
        name, articles = str(row["name"]), set(row["article_id"])
        relevant = set(idx.chunks.index[idx.chunks["article_id"].isin(articles)])
        cand = search.candidates(int(row["player_id"]))
        others = len(cand) - len(relevant & set(cand.index))
        if cand.empty or others < 3:
            continue  # too few distractors to make ranking meaningful
        query = f"{name} playing style role strengths weaknesses"
        rec: dict[str, Any] = {
            "player": name,
            "candidates": len(cand),
            "relevant": len(relevant & set(cand.index)),
        }
        for system, fn in systems.items():
            m = _metrics(fn(cand, query), relevant)
            per_system[system].append(m)
            rec[system] = m
        details.append(rec)
        log.info("%s: %d candidates, %d relevant", name, rec["candidates"], rec["relevant"])

    summary = {
        name: {k: round(statistics.fmean(m[k] for m in ms), 3) for k in ms[0]}
        for name, ms in per_system.items()
        if ms
    }
    run_id = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    RESULTS.mkdir(parents=True, exist_ok=True)
    out = RESULTS / f"retrieval-{run_id}.json"
    out.write_text(
        json.dumps(
            {
                "run_id": run_id,
                "players": len(details),
                "k": K,
                "summary": summary,
                "details": details,
            },
            indent=2,
        )
    )
    lines = [
        f"# Retrieval evaluation {run_id}",
        "",
        f"{len(details)} players with a dedicated TFA scouting report and at least 3 other "
        "chunks mentioning them. Relevant = chunks of their own report. Query = the "
        "pipeline's playing-style query. No LLM involved.",
        "",
        f"| System | hit@{K} | precision@{K} | MRR@10 |",
        "|---|---|---|---|",
    ]
    for name, m in summary.items():
        lines.append(
            f"| {name} | {m[f'hit@{K}']:.3f} | {m[f'precision@{K}']:.3f} | {m['mrr@10']:.3f} |"
        )
    md = "\n".join(lines) + "\n"
    out.with_suffix(".md").write_text(md)
    (RESULTS / "retrieval-latest.md").write_text(md)
    return out
