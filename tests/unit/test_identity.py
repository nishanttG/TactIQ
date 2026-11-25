import pandas as pd
import pytest

from tactiq.core.errors import QualityGateError
from tactiq.ingest.identity import match_players, match_teams

SEASON = "2024-25"


def _teams() -> tuple[pd.DataFrame, pd.DataFrame]:
    fb = pd.DataFrame(
        {
            "league": "ESP",
            "season": SEASON,
            "fbref_team_id": ["rm", "atm", "bar"],
            "squad": ["Real Madrid", "Atlético Madrid", "Barcelona"],
        }
    )
    tm = pd.DataFrame(
        {
            "league": "ESP",
            "season": SEASON,
            "team_id": [418, 13, 131],
            "name": ["Real Madrid", "Atlético de Madrid", "FC Barcelona"],
        }
    )
    return fb, tm


def test_match_teams_one_to_one() -> None:
    fb, tm = _teams()
    xref = match_teams(fb, tm).set_index("squad")["team_id"].to_dict()
    assert xref == {"Real Madrid": 418, "Atlético Madrid": 13, "Barcelona": 131}


def test_match_teams_override_wins() -> None:
    fb, tm = _teams()
    xref = match_teams(fb, tm, {"Barcelona": 131}).set_index("squad")
    assert xref.loc["Barcelona", "method"] == "override"


def test_match_teams_fails_loudly_when_too_few_clubs() -> None:
    fb, tm = _teams()
    with pytest.raises(QualityGateError, match=r"team_names\.yaml"):
        match_teams(fb, tm.iloc[:2])


def _player_inputs() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    fb = pd.DataFrame(
        {
            "fbref_id": ["f1", "f2", "f3", "f4"],
            "fbref_team_id": "rm",
            "season": SEASON,
            "player": ["Vinícius Júnior", "Luka Modrić", "Jude Bellingham", "Unknown Youth"],
            "birth_year": pd.array([2000, 1985, 2003, 2007], dtype="Int64"),
        }
    )
    squads = pd.DataFrame({"player_id": [1, 2, 3, 4], "team_id": 418, "season": SEASON})
    people = pd.DataFrame(
        {
            "player_id": [1, 2, 3, 4],
            "name": ["Vinicius Junior", "Luka Modric", "Jude Bellingham", "Kylian Mbappé"],
            "date_of_birth": pd.to_datetime(
                ["2000-07-12", "1985-09-09", "2003-06-29", "1998-12-20"]
            ),
        }
    )
    team_xref = pd.DataFrame({"fbref_team_id": ["rm"], "season": [SEASON], "team_id": [418]})
    return fb, squads, people, team_xref


def test_match_players_methods() -> None:
    fb, squads, people, team_xref = _player_inputs()
    wikidata = pd.DataFrame({"fbref_id": ["f3"], "tm_player_id": [3]})
    out = match_players(fb, squads, people, team_xref, wikidata).set_index("fbref_id")
    assert out.loc["f1", "player_id"] == 1 and out.loc["f1", "method"] == "exact"
    assert out.loc["f2", "player_id"] == 2
    assert out.loc["f3", "method"] == "wikidata"
    assert pd.isna(out.loc["f4", "player_id"])  # no candidate with that name and birth year


def test_wikidata_ignored_when_player_not_in_club_season() -> None:
    fb, squads, people, team_xref = _player_inputs()
    wikidata = pd.DataFrame({"fbref_id": ["f1"], "tm_player_id": [999]})
    out = match_players(fb, squads, people, team_xref, wikidata).set_index("fbref_id")
    assert out.loc["f1", "player_id"] == 1 and out.loc["f1", "method"] == "exact"


def test_override_wins() -> None:
    fb, squads, people, team_xref = _player_inputs()
    out = match_players(
        fb, squads, people, team_xref, None, {"f4": {"transfermarkt": 4, "reason": "test"}}
    ).set_index("fbref_id")
    assert out.loc["f4", "player_id"] == 4 and out.loc["f4", "method"] == "override"


def test_two_rows_claiming_one_player_are_dropped() -> None:
    fb, squads, people, team_xref = _player_inputs()
    fb.loc[3, "player"] = "Vinicius Junior"
    fb.loc[3, "birth_year"] = 2000
    out = match_players(fb, squads, people, team_xref, None).set_index("fbref_id")
    assert out.loc[["f1", "f4"], "method"].tolist() == ["conflict", "conflict"]
