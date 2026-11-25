"""Hybrid search for one player: entity filter -> BM25 + dense -> RRF -> rerank -> threshold.

Implements the text lane of architecture §9. Returns nothing (not weak evidence) when the best
reranked passage scores below `retrieval.min_rerank_score`.
"""

from dataclasses import dataclass
from functools import cache
from typing import Any

import pandas as pd
from rank_bm25 import BM25Okapi

from tactiq.core.config import AppConfig, load_app_config, load_ingest_config
from tactiq.ingest.text import normalize
from tactiq.retrieval import models

RRF_K = 60


@dataclass(frozen=True)
class Passage:
    chunk_id: str
    text: str
    title: str | None
    url: str
    date: str
    source: str
    score: float


@dataclass(frozen=True)
class Index:
    chunks: pd.DataFrame
    entities: pd.DataFrame
    articles: pd.DataFrame


@cache
def index() -> Index | None:
    processed = load_ingest_config().paths.resolved().processed
    paths = [processed / f"{n}.parquet" for n in ("chunks", "chunk_entities", "articles")]
    if not all(p.exists() for p in paths):
        return None
    chunks, entities, articles = (pd.read_parquet(p) for p in paths)
    return Index(chunks.set_index("chunk_id"), entities, articles.set_index("article_id"))


def _rrf(rankings: list[list[str]]) -> dict[str, float]:
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, cid in enumerate(ranking):
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (RRF_K + rank + 1)
    return scores


def candidates(player_id: int, seasons: list[str] | None = None) -> pd.DataFrame:
    """Chunks linked to the player, preferring the given seasons (all seasons if none match)."""
    idx = index()
    if idx is None:
        return pd.DataFrame()
    ent = idx.entities
    ids: list[str] = list(
        ent.loc[(ent["entity"] == "player") & (ent["id"] == player_id), "chunk_id"].unique()
    )
    if seasons:
        ids = [c for c in ids if idx.chunks.at[c, "season"] in seasons] or ids
    return idx.chunks.loc[ids]


def rank_bm25(cand: pd.DataFrame, query: str) -> list[str]:
    """Keyword ranking of the candidates."""
    bm25 = BM25Okapi([normalize(t).split() for t in cand["text"]])
    scores = bm25.get_scores(normalize(query).split())
    return [cid for _, cid in sorted(zip(scores, cand.index, strict=True), reverse=True)]


def rank_dense(cand: pd.DataFrame | None, query: str, app: AppConfig, n: int) -> list[str]:
    """Vector ranking from Chroma; restricted to the candidates when given, else the whole index.

    Chroma can only filter by article, so up to `n` hits are fetched from the candidates'
    articles and chunks outside the candidate set are then dropped.
    """
    coll = models.collection(load_ingest_config().paths.resolved().chroma, app.retrieval.collection)
    kwargs: dict[str, Any] = {}
    if cand is not None:
        kwargs["where"] = {"article_id": {"$in": sorted(set(cand["article_id"]))}}
        n = min(n, len(cand))
    hits = coll.query(query_embeddings=[models.embed_query(app, query)], n_results=n, **kwargs)
    ranked = list(hits["ids"][0])
    return [cid for cid in ranked if cand is None or cid in cand.index]


def rerank(texts_by_id: dict[str, str], query: str, app: AppConfig) -> list[tuple[float, str]]:
    """Cross-encoder scores, best first."""
    ids = list(texts_by_id)
    scores = models.rerank(app, query, [texts_by_id[c] for c in ids])
    return sorted(zip(scores, ids, strict=True), reverse=True)


def for_player(
    player_id: int, query: str, app: AppConfig | None = None, seasons: list[str] | None = None
) -> list[Passage]:
    """Entity filter -> BM25 + dense -> reciprocal-rank fusion -> rerank -> threshold."""
    app = app or load_app_config()
    idx = index()
    cand = candidates(player_id, seasons)
    if idx is None or cand.empty:
        return []
    cfg = app.retrieval
    fused = _rrf(
        [rank_bm25(cand, query)[: cfg.candidates], rank_dense(cand, query, app, cfg.candidates)]
    )
    top = sorted(fused, key=fused.__getitem__, reverse=True)[: cfg.candidates]
    ranked = rerank({c: str(idx.chunks.at[c, "text"]) for c in top}, query, app)
    if not ranked or ranked[0][0] < cfg.min_rerank_score:
        return []

    out = []
    for score, cid in ranked[: cfg.top_k]:
        art = idx.articles.loc[str(idx.chunks.at[cid, "article_id"])]
        out.append(
            Passage(
                chunk_id=cid,
                text=str(idx.chunks.at[cid, "text"]),
                title=str(art["title"]) if art["title"] else None,
                url=str(art["url"]),
                date=str(art["date"]),
                source=str(art["source"]),
                score=round(score, 3),
            )
        )
    return out
