from pathlib import Path

import pytest

from tactiq.core.errors import SourceError
from tactiq.ingest.sources.fbref import PageFile, find_pages, parse_page

CANONICAL = (
    '<link rel="canonical" href="https://fbref.com/en/comps/Big5/2024-2025/shooting/players/'
    '2024-2025-Big-5-European-Leagues-Stats" />'
)
ROW = """
<tr>
 <th data-stat="ranker">1</th>
 <td data-stat="player" data-append-csv="774cf58b"><a href="/en/players/x">Max Aarons</a></td>
 <td data-stat="nationality"><span>eng</span> ENG</td>
 <td data-stat="position">DF</td>
 <td data-stat="team"><a href="/en/squads/4ba7cbea/2024-2025/Bournemouth-Stats">Bournemouth</a></td>
 <td data-stat="comp_level"><a href="/en/comps/9/2024-2025/x">Premier League</a></td>
 <td data-stat="birth_year">2000</td>
 <td data-stat="minutes_90s">1.5</td>
 <td data-stat="goals">0</td>
 <td data-stat="shots">2</td>
 <td data-stat="shots_on_target"></td>
 <td data-stat="pens_made">0</td>
 <td data-stat="pens_att">0</td>
</tr>
<tr class="thead"><th>Rk</th><td data-stat="player">Player</td></tr>
"""


def _page(tmp_path: Path, commented: bool) -> Path:
    table = f'<table id="stats_shooting"><tbody>{ROW}</tbody></table>'
    if commented:
        table = f"<!-- {table} -->"
    path = tmp_path / "shooting.html"
    path.write_text(f"<html><head>{CANONICAL}</head><body>{table}</body></html>")
    return path


@pytest.mark.parametrize("commented", [False, True])
def test_parse_page(tmp_path: Path, commented: bool) -> None:
    df = parse_page(PageFile(_page(tmp_path, commented), "2024-2025", "shooting"))
    assert len(df) == 1  # repeated header row skipped
    row = df.iloc[0]
    assert row["fbref_id"] == "774cf58b"
    assert row["fbref_team_id"] == "4ba7cbea"
    assert row["fbref_comp_id"] == 9
    assert row["nation"] == "ENG"
    assert row["birth_year"] == 2000
    assert row["shots"] == 2
    assert row["shots_on_target"] is None or row["shots_on_target"] != row["shots_on_target"]


def test_find_pages_by_canonical_url(tmp_path: Path) -> None:
    (tmp_path / "fbref_manual").mkdir()
    _page(tmp_path / "fbref_manual", commented=False)
    pages = find_pages(tmp_path, ["2024-25"], ["shooting"])
    assert pages[("2024-25", "shooting")].season == "2024-2025"


def test_find_pages_lists_missing_urls(tmp_path: Path) -> None:
    (tmp_path / "fbref_manual").mkdir()
    with pytest.raises(SourceError, match=r"comps/Big5/2020-2021/keepers/players"):
        find_pages(tmp_path, ["2020-21"], ["keeper"])
