"""FBref Big 5 "players" pages, saved by hand from a browser (FBref blocks programs).

Each saved page holds one table `stats_<table>`. Cells carry a stable `data-stat` name; the player
cell carries FBref's player ID, and the club and league links carry their IDs.
"""

import re
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
from lxml import html as lxml_html

from tactiq.core.errors import SourceError

# Columns kept per table. Others are either identity columns (always kept), derived ratios, or
# empty since FBref lost its Opta data (docs/design/00-data-spike.md §4).
STAT_COLUMNS: dict[str, tuple[str, ...]] = {
    "keeper": (
        "gk_games",
        "gk_games_starts",
        "gk_minutes",
        "gk_goals_against",
        "gk_shots_on_target_against",
        "gk_saves",
        "gk_wins",
        "gk_ties",
        "gk_losses",
        "gk_clean_sheets",
        "gk_pens_att",
        "gk_pens_allowed",
        "gk_pens_saved",
        "gk_pens_missed",
    ),
    "shooting": ("minutes_90s", "goals", "shots", "shots_on_target", "pens_made", "pens_att"),
    # Only assists survived in FBref's passing table.
    "passing": ("assists",),
    "misc": (
        "cards_yellow",
        "cards_red",
        "cards_yellow_red",
        "fouls",
        "fouled",
        "offsides",
        "crosses",
        "interceptions",
        "tackles_won",
        "own_goals",
    ),
}
PAGE_URL = (
    "https://fbref.com/en/comps/Big5/{season}/{table}/players/{season}-Big-5-European-Leagues-Stats"
)
URL_TABLE = {"keeper": "keepers", "shooting": "shooting", "passing": "passing", "misc": "misc"}

_CANONICAL = re.compile(
    r'<link rel="canonical" href="[^"]*/comps/Big5/(\d{4}-\d{4})/(\w+)/players/'
)
_SQUAD_ID = re.compile(r"/squads/(\w+)/")
_COMP_ID = re.compile(r"/comps/(\d+)/")


@dataclass(frozen=True)
class PageFile:
    path: Path
    season: str  # FBref form, "2020-2021"
    table: str


def raw_dir(raw_root: Path) -> Path:
    return raw_root / "fbref_manual"


def fbref_season(canonical: str) -> str:
    """'2020-21' -> '2020-2021'."""
    start = int(canonical[:4])
    return f"{start}-{start + 1}"


def find_pages(
    raw_root: Path, seasons: list[str], tables: list[str]
) -> dict[tuple[str, str], PageFile]:
    """Locate the saved page for every (canonical season, table). Raises if any is missing."""
    found: dict[tuple[str, str], PageFile] = {}
    folder = raw_dir(raw_root)
    for path in sorted(folder.glob("*.htm*")):
        head = path.read_text(encoding="utf-8", errors="replace")[:20000]
        match = _CANONICAL.search(head)
        if match is None:
            continue
        url_table = match.group(2)
        table = next((t for t, u in URL_TABLE.items() if u == url_table), None)
        if table is not None:
            found[(match.group(1), table)] = PageFile(path, match.group(1), table)

    missing = [
        (season, table)
        for season in seasons
        for table in tables
        if (fbref_season(season), table) not in found
    ]
    if missing:
        lines = "\n".join(
            "  " + PAGE_URL.format(season=fbref_season(s), table=URL_TABLE[t]) for s, t in missing
        )
        raise SourceError(
            f"{len(missing)} FBref page(s) missing from {folder}. Open each URL in a browser and "
            f"save it (Ctrl+S, 'HTML only') into that folder:\n{lines}"
        )
    return {
        (season, table): found[(fbref_season(season), table)]
        for season in seasons
        for table in tables
    }


def _number(text: str) -> float | None:
    text = text.strip().replace(",", "")
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def parse_page(page: PageFile) -> pd.DataFrame:
    """One row per FBref player x squad. Identity columns plus the table's STAT_COLUMNS."""
    raw = page.path.read_text(encoding="utf-8", errors="replace")
    # Some FBref tables are shipped inside HTML comments; uncomment so the parser sees them.
    doc = lxml_html.fromstring(raw.replace("<!--", "").replace("-->", ""))
    found = doc.xpath(f'//table[@id="stats_{page.table}"]')
    if not isinstance(found, list) or not found:
        raise SourceError(f"No stats_{page.table} table in {page.path.name}")
    table = found[0]

    wanted = STAT_COLUMNS[page.table]
    rows: list[dict[str, object]] = []
    for tr in table.iter("tr"):
        cells = {td.get("data-stat"): td for td in tr if td.tag == "td"}
        player = cells.get("player")
        if player is None or not player.get("data-append-csv"):
            continue  # header rows inside the body
        team = cells["team"]
        team_link = team.find(".//a")
        comp_link = cells["comp_level"].find(".//a")
        team_id = _SQUAD_ID.search(team_link.get("href", "")) if team_link is not None else None
        comp_id = _COMP_ID.search(comp_link.get("href", "")) if comp_link is not None else None
        nation = cells["nationality"].text_content().split()
        row: dict[str, object] = {
            "fbref_id": player.get("data-append-csv"),
            "player": player.text_content().strip(),
            "nation": nation[-1] if nation else None,
            "position": cells["position"].text_content().strip() or None,
            "squad": team.text_content().strip(),
            "fbref_team_id": team_id.group(1) if team_id else None,
            "fbref_comp_id": int(comp_id.group(1)) if comp_id else None,
            "birth_year": _number(cells["birth_year"].text_content()),
        }
        for col in wanted:
            cell = cells.get(col)
            row[col] = _number(cell.text_content()) if cell is not None else None
        rows.append(row)

    if not rows:
        raise SourceError(f"stats_{page.table} in {page.path.name} has no player rows")
    df = pd.DataFrame(rows)
    df["birth_year"] = df["birth_year"].astype("Int64")
    return df
