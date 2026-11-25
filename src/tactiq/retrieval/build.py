"""Articles -> scoped, chunked, entity-tagged, embedded index (architecture §6, ADR 002/005).

Outputs in data/processed/: articles, chunks, chunk_entities (parquet) and the Chroma collection
`tactical_chunks` in db/chroma. Scope is decided here from each article's real publication date
and whether it mentions an in-scope club or player (sitemap dates are update dates, not
publication dates).
"""

import json
import logging
import re
import zlib
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd

from tactiq.core.config import AppConfig, IngestConfig
from tactiq.ingest.text import club_key, normalize
from tactiq.retrieval import models

log = logging.getLogger(__name__)

CHUNK_WORDS = 180  # about 250 tokens; bge-small reads up to 512
OVERLAP_WORDS = 30
SEASON_START, SEASON_END = date(2020, 8, 1), date(2026, 6, 30)
PROFILE_SEASON = "profile"  # undated sources (Wikipedia) that describe a player in general


def season_of(d: date) -> str:
    start = d.year if d.month >= 7 else d.year - 1
    return f"{start}-{(start + 1) % 100:02d}"


def chunk(text: str) -> list[str]:
    """Paragraph-aware chunks of about CHUNK_WORDS words with a small overlap."""
    words: list[str] = []
    for para in [p.strip() for p in text.split("\n") if p.strip()]:
        words += [*para.split(), "\n"]
    chunks, start = [], 0
    while start < len(words):
        piece = words[start : start + CHUNK_WORDS]
        chunks.append(re.sub(r"\s*\n\s*", "\n", " ".join(piece)).strip())
        if start + CHUNK_WORDS >= len(words):
            break
        start += CHUNK_WORDS - OVERLAP_WORDS
    return [c for c in chunks if len(c.split()) >= 40]


class Tagger:
    """Finds in-scope players and clubs in text by whole-word normalized name match."""

    def __init__(self, people: pd.DataFrame, teams: pd.DataFrame) -> None:
        # Players: full names of two or more words (single names are too ambiguous in prose).
        names = people.dropna(subset=["name"]).assign(norm=lambda d: d["name"].map(normalize))
        names = names[names["norm"].str.contains(" ")]
        self.players: dict[str, list[int]] = {
            str(k): list(v) for k, v in names.groupby("norm")["player_id"].apply(list).items()
        }
        clubs = teams.assign(key=teams["name"].map(club_key))
        clubs = clubs[clubs["key"].str.len() >= 4]
        self.clubs: dict[str, list[int]] = {
            str(k): sorted(set(v)) for k, v in clubs.groupby("key")["team_id"].apply(list).items()
        }
        self._player_re = self._regex(self.players)
        self._club_re = self._regex(self.clubs)

    @staticmethod
    def _regex(keys: dict[str, Any]) -> re.Pattern[str]:
        alts = sorted(keys, key=len, reverse=True)
        return re.compile(r"\b(" + "|".join(map(re.escape, alts)) + r")\b")

    def tag(self, text: str) -> tuple[set[int], set[int]]:
        norm = normalize(text)
        players = {pid for m in self._player_re.findall(norm) for pid in self.players[m]}
        clubs = {tid for m in self._club_re.findall(norm) for tid in self.clubs[m]}
        return players, clubs


def _load_articles(raw: Path) -> list[dict[str, Any]]:
    out = []
    for path in sorted((raw / "articles").glob("*/articles/*.json")):
        out.append(json.loads(path.read_text()))
    return out


def run(ingest: IngestConfig, app: AppConfig) -> dict[str, int]:
    paths = ingest.paths.resolved()
    people = pd.read_parquet(paths.processed / "players.parquet")[["player_id", "name"]]
    teams = pd.read_parquet(paths.processed / "teams.parquet")
    tagger = Tagger(people, teams)

    articles, chunks, entities = [], [], []
    skipped = {"no_date": 0, "out_of_window": 0, "no_in_scope_entity": 0}
    for art in _load_articles(paths.raw):
        art_players, art_clubs = tagger.tag(f"{art.get('title') or ''}\n{art['text']}")
        if art.get("player_id") is not None:
            # Wikipedia profiles: undated, about exactly one known player.
            published, season = None, PROFILE_SEASON
            art_players = {int(art["player_id"])}
        else:
            try:
                published = date.fromisoformat(str(art.get("date"))[:10])
            except ValueError:
                skipped["no_date"] += 1
                continue
            if not SEASON_START <= published <= SEASON_END:
                skipped["out_of_window"] += 1
                continue
            season = season_of(published)
        if not art_players and not art_clubs:
            skipped["no_in_scope_entity"] += 1
            continue
        slug = str(art["url"]).rstrip("/").rsplit("/", 1)[-1].replace("-", " ")
        title_players, _ = tagger.tag(f"{art.get('title') or ''} {slug}")
        subjects = title_players or (art_players if len(art_players) == 1 else set())
        article_id = f"{art['source']}:{zlib.crc32(art['url'].encode()):010d}"
        articles.append(
            {
                "article_id": article_id,
                "source": art["source"],
                "url": art["url"],
                "title": art.get("title"),
                "date": published.isoformat() if published else "",
                "season": season,
                "n_players": len(art_players),
            }
        )
        for i, text in enumerate(chunk(art["text"])):
            chunk_id = f"{article_id}#{i}"
            chunks.append(
                {
                    "chunk_id": chunk_id,
                    "article_id": article_id,
                    "position": i,
                    "text": text,
                    "season": season,
                    "source": art["source"],
                }
            )
            players, clubs = tagger.tag(text)
            # Chunks that name nobody inherit the article's subject: the player named in its
            # title or URL, or the only player it mentions. (Retrieval eval 2026-11-17: without
            # the title/URL rule, most of a scouting report on a player was unreachable when the
            # report also mentioned teammates.)
            if not players and subjects:
                players = set(subjects)
            entities += [{"chunk_id": chunk_id, "entity": "player", "id": p} for p in players]
            entities += [{"chunk_id": chunk_id, "entity": "club", "id": c} for c in clubs]

    if not chunks:
        log.warning("no in-scope articles found; nothing indexed (skipped: %s)", skipped)
        return {"articles": 0, "chunks": 0, **skipped}

    art_df, chunk_df = pd.DataFrame(articles), pd.DataFrame(chunks)
    ent_df = pd.DataFrame(entities, columns=["chunk_id", "entity", "id"])
    art_df.to_parquet(paths.processed / "articles.parquet", index=False)
    chunk_df.to_parquet(paths.processed / "chunks.parquet", index=False)
    ent_df.to_parquet(paths.processed / "chunk_entities.parquet", index=False)

    collection = models.collection(paths.chroma, app.retrieval.collection, reset=True)
    texts = chunk_df["text"].tolist()
    vectors = models.embed_passages(app, texts)
    for start in range(0, len(texts), 512):
        sl = slice(start, start + 512)
        collection.add(
            ids=chunk_df["chunk_id"].iloc[sl].tolist(),
            embeddings=vectors[sl],
            documents=texts[sl],
            metadatas=[
                {"article_id": a, "season": s, "source": src}
                for a, s, src in chunk_df[["article_id", "season", "source"]].iloc[sl].to_numpy()
            ],
        )
    counts = {
        "articles": len(art_df),
        "chunks": len(chunk_df),
        "entity_links": len(ent_df),
        "players_covered": int(ent_df.loc[ent_df["entity"] == "player", "id"].nunique()),
        **skipped,
    }
    log.info("index built: %s", counts)
    return counts
