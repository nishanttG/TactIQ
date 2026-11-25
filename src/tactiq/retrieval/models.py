"""Local models (embeddings, reranker) and the Chroma store, loaded once per process.

fastembed runs the same models as ADR 005 (bge-small-en-v1.5, ms-marco-MiniLM-L-6-v2) through
ONNX Runtime, avoiding a multi-gigabyte PyTorch install.
"""

import contextlib
from functools import cache
from pathlib import Path
from typing import Any

import chromadb
from fastembed import TextEmbedding
from fastembed.rerank.cross_encoder import TextCrossEncoder

from tactiq.core.config import AppConfig

# bge retrieval instruction for queries (not for passages).
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
RERANKER = {"cross-encoder/ms-marco-MiniLM-L-6-v2": "Xenova/ms-marco-MiniLM-L-6-v2"}


@cache
def _embedder(name: str) -> TextEmbedding:
    return TextEmbedding(model_name=name)


@cache
def _reranker(name: str) -> TextCrossEncoder:
    return TextCrossEncoder(model_name=RERANKER.get(name, name))


def embed_passages(app: AppConfig, texts: list[str]) -> list[list[float]]:
    return [v.tolist() for v in _embedder(app.retrieval.embedding_model).embed(texts)]


def embed_query(app: AppConfig, text: str) -> list[float]:
    model = _embedder(app.retrieval.embedding_model)
    vector: list[float] = next(iter(model.embed([QUERY_PREFIX + text]))).tolist()
    return vector


def rerank(app: AppConfig, query: str, texts: list[str]) -> list[float]:
    return [float(s) for s in _reranker(app.retrieval.reranker_model).rerank(query, texts)]


def collection(path: Path, name: str, reset: bool = False) -> Any:
    client = chromadb.PersistentClient(path=str(path))
    if reset:
        # Chroma raises different errors when the collection does not exist yet.
        with contextlib.suppress(Exception):
            client.delete_collection(name)
    return client.get_or_create_collection(name, metadata={"hnsw:space": "cosine"})
