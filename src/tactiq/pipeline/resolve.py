"""Seasons and player names -> canonical seasons and player IDs. No LLM."""

import re
from dataclasses import dataclass

import pandas as pd
from rapidfuzz import fuzz, process

from tactiq.core.errors import EntityNotFound, SeasonUnavailable
from tactiq.ingest.text import normalize
from tactiq.pipeline.data import Store

_SEASON = re.compile(r"\b(20\d{2})\s*[-/–]\s*(20\d{2}|\d{2})\b")  # noqa: RUF001 - en dash too
_SHORT = re.compile(r"\b(\d{2})\s*/\s*(\d{2})\b")

MIN_SCORE = 88.0


def seasons_in(question: str, latest: str) -> list[str]:
    """Seasons mentioned in the question, canonical 'YYYY-YY'. 'last season' -> latest in data."""
    found: list[str] = []
    for start, end in _SEASON.findall(question):
        s = int(start)
        if int(end[-2:]) == (s + 1) % 100:
            found.append(f"{s}-{(s + 1) % 100:02d}")
    for a, b in _SHORT.findall(question):
        if (int(a) + 1) % 100 == int(b):
            found.append(f"20{a}-{b}")
    lowered = question.lower()
    if "last season" in lowered or "previous season" in lowered:
        found.append(latest)
    if re.search(r"\b(this|current) season\b", lowered):
        raise SeasonUnavailable(
            f"The data ends with the {latest} season, so 'this season' (2026-27) is not covered. "
            f"Ask about {latest} or earlier."
        )
    return list(dict.fromkeys(found))


def check_seasons(seasons: list[str], available: tuple[str, ...]) -> None:
    missing = [s for s in seasons if s not in available]
    if missing:
        raise SeasonUnavailable(
            f"No data for {', '.join(missing)}. Covered seasons: {available[0]} to {available[-1]}."
        )


@dataclass(frozen=True)
class Match:
    player_id: int
    name: str


def _options(pool: pd.DataFrame) -> str:
    return "; ".join(
        f"{r['name']} (born {int(r['birth_year']) if pd.notna(r['birth_year']) else '?'})"
        for _, r in pool.head(5).iterrows()
    )


def resolve_player(name: str, store: Store) -> Match:
    """Best player for a name. Raises EntityNotFound if none or if it is ambiguous.

    Exact matches (full name, or last name equal to the query) are searched across all players
    first and decided by minutes played; fuzzy matching is only used when there is none. A fuzzy
    top-k list alone misses e.g. "Son" -> Heung-min Son, because many names contain "son".
    """
    people = store.people
    query = normalize(name)
    cols = ["player_id", "name", "norm", "minutes_total", "birth_year"]
    tokens = people["norm"].str.split()
    full = people["norm"] == query
    exact = people[full | tokens.str[-1].eq(query) | tokens.str[0].eq(query)][cols].copy()
    if not exact.empty:
        # Minutes decide between namesakes; an exact full-name match counts double, and the
        # leader needs twice the runner-up's weight.
        exact["weight"] = exact["minutes_total"] * (1 + full.loc[exact.index].astype(int))
        pool = exact.sort_values("weight", ascending=False)
        top = pool.iloc[0]
        if len(pool) > 1 and top["weight"] < 2 * max(pool.iloc[1]["weight"], 1):
            raise EntityNotFound(
                f"{name!r} could mean several players: {_options(pool)}. Which one?"
            )
        return Match(int(top["player_id"]), str(top["name"]))

    hits = process.extract(query, people["norm"], scorer=fuzz.WRatio, limit=8)
    if not hits:
        raise EntityNotFound(f"No player matching {name!r} in the data.")
    # process.extract on a Series returns (choice, score, index label).
    cands = pd.DataFrame([(idx, score) for _, score, idx in hits], columns=["idx", "score"])
    cands = cands.join(people[cols], on="idx")
    pool = cands[cands["score"] >= MIN_SCORE]
    if pool.empty:
        raise EntityNotFound(
            f"No player matching {name!r} in the top five leagues 2020-21 to 2025-26. "
            f"Closest: {cands.iloc[0]['name']}."
        )
    pool = pool.sort_values(["score", "minutes_total"], ascending=False)
    top = pool.iloc[0]
    if len(pool) > 1:
        second = pool.iloc[1]
        clear_by_minutes = top["minutes_total"] >= 3 * max(second["minutes_total"], 1)
        if second["score"] >= top["score"] - 2 and not clear_by_minutes:
            raise EntityNotFound(
                f"{name!r} could mean several players: {_options(pool)}. Which one?"
            )
    return Match(int(top["player_id"]), str(top["name"]))


def default_season(player_id: int, store: Store, regular: bool = False) -> str:
    """Latest season with minutes; with `regular`, the latest with 900+ minutes if there is one."""
    seasons = store.player_seasons(player_id)
    if not seasons:
        raise EntityNotFound("That player has no league minutes in the data.")
    if regular:
        f = store.features
        full = f[(f["player_id"] == player_id) & (f["minutes"] >= 900)]["season"]
        if not full.empty:
            return str(sorted(full)[-1])
    return seasons[-1]
