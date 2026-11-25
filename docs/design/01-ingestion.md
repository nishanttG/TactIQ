# M1 — Ingestion (low-level design)

**Status:** Built · 2026-11-03 · Implements component 1 of `docs/architecture.md` with the v1
sources from ADR 012 and the data spike (`00-data-spike.md`).

## 1. Goal

`make data` (`tactiq-ingest run`) turns raw source files into clean, validated parquet tables for
the five leagues and six seasons in `config/ingest.yaml`, plus a quality report and a manifest.
It is deterministic and takes about 25 seconds once the raw files are present.

**Division of labour.** FBref supplies all performance stats. Transfermarkt supplies who each
player is (profile, detailed position, club) and what they are worth (market value, contract).

## 2. Inputs

| Source | Where | How it gets there |
|---|---|---|
| FBref Big 5 "players" pages: `keeper`, `shooting`, `misc` × 6 seasons (18 files) | `data/raw/fbref_manual/` | Saved by hand from a browser (FBref blocks programs). Found by their canonical URL, so file names do not matter. Missing pages are listed with their URLs |
| Transfermarkt dataset: `clubs`, `players`, `player_valuations`, `games`, `game_lineups` | `data/raw/transfermarkt/` | Downloaded if missing (User-Agent header; `.part` file renamed when complete) |
| Wikidata FBref ↔ Transfermarkt ID pairs (optional) | `data/raw/wikidata/fbref_tm.csv` | Downloaded if missing (one SPARQL query). If unavailable, matching falls back to names |

Raw files are never modified. Delete one to force a fresh download.

**Not used:** Transfermarkt `appearances` (incomplete for some seasons: La Liga 2020-21 records
about 11 players per team-match and omits regulars such as Benzema), `game_events` and
`transfers`. FBref `defense` (its only populated columns, tackles won and interceptions, are also
in `misc`), `passing` and `possession` (emptied when FBref lost its Opta data).

## 3. Steps (`tactiq/ingest/pipeline.py`)

```
fetch        download missing Transfermarkt files; check all FBref pages are present
transfermarkt  clubs per league-season (from games), squad-seasons from lineups,
               player profiles, valuations
fbref        parse keeper/shooting/misc pages; one row per FBref player × squad × season
identity     team_xref (FBref squad -> TM club), player_xref (FBref player -> TM player)
merge        player_team_seasons (FBref stats + TM ids, squads, starts, position);
             player_seasons (summed across clubs)
quality      gates + data/reports/quality.{md,json}; the run fails on a gate failure
manifest     data/manifest.json: input hashes, output row counts, config hash, git commit
```

## 4. Scope mapping

| League | Transfermarkt `competition_id` | FBref comp ID |
|---|---|---|
| ENG | GB1 | 9 |
| ESP | ES1 | 12 |
| GER | L1 | 20 |
| ITA | IT1 | 11 |
| FRA | FR1 | 13 |

Seasons are canonical `"2020-21"` labels. Transfermarkt uses the start year (`2020`); FBref uses
`"2020-2021"`.

## 5. Output tables (`data/processed/`)

| Table | Key | Main columns |
|---|---|---|
| `teams` | `team_id, season` | name, league |
| `players` | `player_id` | name, birth date, citizenship, position, sub-position, foot, height, contract end, current club, current and highest market value |
| `valuations` | `player_id, date` | market value, club |
| `player_team_seasons_tm` | `player_id, team_id, season` | matchday squads, starts, main position (from lineups) |
| `fbref_player_team_seasons` | `fbref_id, fbref_team_id, season` | parsed FBref rows before matching |
| `team_xref`, `player_xref` | — | mapping, method, score |
| **`player_team_seasons`** | `player_id, team_id, season` | FBref stats (minutes, goals, shots, shots on target, penalties, cards, fouls, fouled, offsides, crosses, interceptions, tackles won, own goals, goalkeeping), FBref position, TM squads, starts, main position, match method |
| **`player_seasons`** | `player_id, season` | the same counts summed across clubs; league, position and FBref ID from the club with most minutes; `team_ids`, `n_teams` |

`player_id` and `team_id` are Transfermarkt IDs. Transfermarkt is the identity backbone because
it has every player's birth date, position and value; `player_xref` maps FBref IDs onto it.

## 6. Identity

**Teams.** Per league-season, FBref squads and Transfermarkt clubs are matched one-to-one:
normalized names (accents and generic tokens like "FC" removed; "Real" kept), rapidfuzz `WRatio`,
then an optimal assignment (`scipy.optimize.linear_sum_assignment`). `config/team_names.yaml`
overrides. Any squad scoring below 50 fails the run with a list of names to add.

**Players.** Candidates are the Transfermarkt players in that club's matchday squads that season.
In order:

1. **Override** from `config/player_overrides.yaml`.
2. **Wikidata** pair, accepted only if that Transfermarkt player is in the club-season.
3. **Exact** normalized name, same birth year.
4. **Fuzzy**: same birth year, name score ≥ 85, and at least 10 points ahead of the runner-up.
5. **Propagation**: an FBref ID matched in another season is reused if that player is in this
   club-season.

If two FBref rows claim the same Transfermarkt player-club-season, the stronger method wins; on a
tie, both are dropped and reported as `conflict`.

## 7. Quality gates (the run fails if any is violated)

| Gate | Threshold (config) |
|---|---|
| Both sources cover every configured league-season | all 30 |
| FBref rows with ≥ 900 minutes matched to Transfermarkt | ≥ 98% |
| Matched players' FBref birth year equals Transfermarkt birth-date year | ≥ 99% |

The report also shows match counts by method, match rate per league-season, the top unmatched
players by minutes, and birth-year mismatches.

## 8. First full build (2026-11-03)

- 17,178 FBref rows; 99.86% matched (Wikidata 16,671, exact 430, fuzzy 53, unmatched 24).
- Regulars (≥ 900 minutes): 9,665 of 9,669 matched.
- Birth-year agreement 99.9% (11 mismatches, all Wikidata matches at the right club, off by one
  or two years: a source data error, not a wrong match).
- Spot checks: Benzema 2020-21 23 goals; Salah 2024-25 29 goals, 130 shots; Rodri 2023-24 43
  tackles won; Alisson 2024-25 74 saves, 10 clean sheets.

## 9. Errors

- Missing FBref page → `SourceError` listing each URL to save.
- Download failure → `SourceError` with URL and status; no partial files left behind.
- Gate failure → `QualityGateError`; earlier outputs are kept for inspection.

## 10. Tests

`tests/unit/`: name normalization, FBref row parsing (including tables inside HTML comments and
repeated header rows), page discovery and the missing-page message, one-to-one team matching,
each player-matching method, overrides, and conflicting claims. No network.
