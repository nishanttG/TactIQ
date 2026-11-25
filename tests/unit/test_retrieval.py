from datetime import date

import pandas as pd

from tactiq.pipeline.intents.handlers import _season_of
from tactiq.retrieval.build import Tagger, chunk, season_of
from tactiq.retrieval.search import _rrf


def test_chunks_have_overlap_and_minimum_length() -> None:
    text = "\n".join(" ".join(f"w{p}_{i}" for i in range(100)) for p in range(5))  # 500 words
    pieces = chunk(text)
    assert len(pieces) == 4  # starts at words 0, 150, 300, 450 (180-word chunks, 30 overlap)
    assert all(len(p.split()) >= 40 for p in pieces)
    first_tail = pieces[0].split()[-30:]
    assert pieces[1].split()[:30] == first_tail  # 30-word overlap


def test_tiny_text_gives_no_chunk() -> None:
    assert chunk("Too short to be useful.") == []


def test_season_of_article_dates() -> None:
    assert season_of(date(2024, 8, 15)) == "2024-25"
    assert season_of(date(2025, 3, 1)) == "2024-25"
    assert season_of(date(2025, 7, 1)) == "2025-26"
    assert _season_of("2022-07-08") == "2022-23"


def test_tagger_matches_full_names_and_clubs_only() -> None:
    people = pd.DataFrame(
        {"player_id": [1, 2, 3], "name": ["Arnaud Kalimuendo", "Rodri", "Mohamed Salah"]}
    )
    teams = pd.DataFrame({"team_id": [10, 11], "name": ["RC Lens", "Liverpool FC"]})
    tagger = Tagger(people, teams)
    players, clubs = tagger.tag(
        "Kalimuéndo? No: Arnaud Kalimuendo starred for Lens; Rodri watched."
    )
    assert players == {1}  # single names like "Rodri" are too ambiguous in prose
    assert clubs == {10}


def test_rrf_rewards_agreement() -> None:
    scores = _rrf([["a", "b", "c"], ["b", "a", "d"]])
    assert max(scores, key=scores.__getitem__) in {"a", "b"}
    assert scores["a"] == scores["b"]
    assert scores["c"] < scores["a"] and scores["d"] < scores["a"]
