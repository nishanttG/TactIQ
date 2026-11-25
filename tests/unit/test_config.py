from pathlib import Path

import pytest

from tactiq.core.config import CONFIG_DIR, load_app_config, load_ingest_config
from tactiq.core.errors import ConfigError
from tactiq.core.seasons import parse_season, season_label


def test_repo_ingest_config_loads() -> None:
    cfg = load_ingest_config()
    assert cfg.seasons[0] == "2020-21"
    assert cfg.seasons[-1] == "2025-26"
    assert len(cfg.seasons) == 6
    assert {league.code for league in cfg.leagues} == {"ENG", "ESP", "GER", "ITA", "FRA"}


def test_repo_app_config_loads() -> None:
    cfg = load_app_config()
    assert {"router", "writer", "judge"} <= cfg.llm.roles.keys()
    assert cfg.llm.temperature == 0


@pytest.mark.parametrize(("label", "start"), [("2020-21", 2020), ("1999-00", 1999)])
def test_season_round_trip(label: str, start: int) -> None:
    assert parse_season(label) == start
    assert season_label(start) == label


@pytest.mark.parametrize("bad", ["2020", "2020-22", "20-21", "2020/21"])
def test_bad_season_rejected(bad: str) -> None:
    with pytest.raises(ConfigError):
        parse_season(bad)


def test_unordered_seasons_rejected(tmp_path: Path) -> None:
    text = (CONFIG_DIR / "ingest.yaml").read_text().replace('"2020-21"', '"2026-27"')
    path = tmp_path / "ingest.yaml"
    path.write_text(text)
    with pytest.raises(ConfigError):
        load_ingest_config(path)


def test_missing_config_file(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="not found"):
        load_ingest_config(tmp_path / "nope.yaml")
