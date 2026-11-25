# M0 — Data spike results

**Date:** 2026-11-03 · **Script:** `scripts/m0_spike.py` · **Raw reports:** `data/reports/m0/`

## 1. Reachability from the build machine

| Source | Result | Outcome |
|---|---|---|
| Transfermarkt dataset (Cloudflare R2) | `200`; rejects Python's default User-Agent with `403` | **Used in v1.** Send a User-Agent header. |
| FBref | `403` immediately (Cloudflare) | Disabled for v1 |
| Understat | No response within 10 s | Disabled for v1 |

## 2. Transfermarkt dataset

- Repository: `dcaribou/transfermarkt-datasets`, licence **CC0-1.0**, still maintained (last push
  2026-09-05). The download is about 9 files; it takes 1–2 minutes.
- Season numbering: `season` is the **start year** (2020 = 2020-21).
- Competition IDs: `GB1` (ENG), `ES1` (ESP), `L1` (GER), `IT1` (ITA), `FR1` (FRA).

### Coverage, top five leagues, 2020-21 to 2025-26

| | Result |
|---|---|
| League matches | All present: 380 per season (306 for the Bundesliga, and for Ligue 1 from 2023-24 when it went to 18 clubs) |
| Matches with appearances | 100% (Ligue 1 2025-26: 99.7%) |
| Matches with lineups | ≥ 99.5% in every league-season |
| Matches with events | 100% (substitutions 92k, cards 45k, goals 30k in scope) |
| Players | 6,157 who appeared; 2 missing birth date; 1 missing position |
| Market values | 5,961 of 6,157 players (97%) have at least one valuation; latest 2026-06-11 |

### What each file gives us

| File | Rows (all competitions) | Useful columns |
|---|---|---|
| `players` | 50k | name, birth date, position, sub-position, foot, height, citizenship, contract end, current club, current market value |
| `player_valuations` | 656k | player, date, market value, club |
| `transfers` | 175k | date, season, from/to club, fee (35% empty), market value at transfer |
| `games` | 89k | season, round, date, clubs, score, formations (9% empty), managers, attendance, referee |
| `appearances` | 1.9M | per player per match: minutes, goals, assists, yellow/red cards |
| `game_events` | 1.3M | goals, cards and substitutions with minute, player, assist provider, player coming on |
| `game_lineups` | 3.2M | starting vs substitute, **position in that match**, shirt number, captain |
| `clubs`, `competitions` | — | names and IDs; `clubs.total_market_value` is empty |

### Derivable features

- Output per 90: goals, assists, goal involvements; minutes, starts, availability share.
- Match-level position from lineups, so a player-season gets its main position (e.g. Centre-Back
  vs Right-Back), not only the broad Defender/Midfield/Attack label.
- On/off splits from substitution minutes and goal minutes: team goals for and against per 90
  with the player on the pitch and off it.
- Goalkeepers: goals conceded per 90 while on the pitch, clean sheets.
- Discipline: cards per 90.
- Value: current value, value trend, peak value, value vs age; transfer history and fees.
- Context: formations used, managers, team results.

### Not available

xG family, shots, defensive actions, passing, saves, aerial duels. Reports carry a coverage note.

## 3. ESPN public API (added 2026-11-03)

soccerdata's FBref reader gets the same `403` (Cloudflare challenge; plain HTTP clients cannot
pass it). soccerdata's ESPN reader reaches ESPN, but its lineup parser fails on the current JSON
(`KeyError: 'form'`), and per-match summaries are ~400 KB and ~2 s each (about 6 hours and 4 GB
for all matches). Calling ESPN's API directly is much cheaper:

- **Squad roster with season totals:**
  `site.api.espn.com/apis/site/v2/sports/soccer/{league}/teams/{team_id}/roster?season={start_year}`
  — `200` in 0.7–1.6 s, ~300 KB, one request per club per season (~480 requests, ~10 minutes).
- **Stats per player-season:**
  - goalkeeping: `saves`, `shotsFaced`, `goalsConceded`
  - attacking: `totalShots`, `shotsOnTarget`, `totalGoals`, `goalAssists`, `offsides`
  - general: `appearances`, `subIns`, `foulsCommitted`, `foulsSuffered`, cards, `ownGoals`
- **Season coverage (Manchester United check):** 2021-22 to 2025-26 have stats (Bruno Fernandes's
  goals for 2021-22 to 2023-24 — 10, 8, 10 — match official totals); **2020-21 returns the squad
  but no stats.**
- **Quirks:** outfield players also carry `saves`/`goalsConceded` (not goalkeeping stats; ignore
  outside goalkeepers). Assist counts differ from other providers. The `/teams` list ignores
  `season` (returns current clubs), so club IDs per season must come from that season's
  standings or schedule.

## 4. FBref pages saved from a browser (added 2026-11-03)

FBref blocks every program (section 1), but a normal browser gets through. The Big 5 "players"
pages were saved by hand (Ctrl+S, HTML only) into `data/raw/fbref_manual/`: 6 tables x 6 seasons
= 36 files, 0.6-7.7 MB each. Each holds one `stats_<table>` table (some FBref tables sit inside
HTML comments, so comments are stripped before parsing).

**Headers survived the Opta removal, but many values did not.** A header check alone is
misleading; values must be checked.

| Table | Rows per season | Populated columns | Empty columns |
|---|---|---|---|
| `keeper` | 194-218 | All: MP, Starts, Min, GA, GA90, SoTA, Saves, Save%, W/D/L, CS, CS%, PKatt, PKA, PKsv, PKm | None |
| `shooting` | 2,822-2,922 | All: Gls, Sh, SoT, SoT%, Sh/90, SoT/90, G/Sh, G/SoT, PK, PKatt | None |
| `misc` | same | CrdY, CrdR, 2CrdY, Fls, Fld, Off, Crs, Int, TklW, OG | PKwon, PKcon |
| `defense` | same | TklW, Int | Tkl, tackles by third, challenges, blocks, Tkl+Int, Clr, Err |
| `passing` | same | Ast | Everything else |
| `possession` | same | None | Everything |

Spot checks (2024-25): Salah 29 goals, 130 shots, 61 on target; Alisson 74 saves, 72.6% save
rate, 10 clean sheets. 2020-21: Salah 22 goals.

Every row also carries Player, Nation, Pos, Squad, Comp, Age and **Born** (birth year), which
the identity match to Transfermarkt uses (ADR 011).

## 5. Text sources for the retrieval lane (2026-11-03)

`scripts/m4_sources_spike.py` read each site's robots.txt and sitemaps (results in
`data/reports/m4/`). Every site responded, but several explicitly refuse TactIQ's use case:

| Site | robots.txt / terms | Archive | Decision |
|---|---|---|---|
| BBC Sport | Bans "retrieval-augmented generation (RAG), AI-powered search, agentic AI or grounding" and text and data mining | Large | **Excluded** |
| The Guardian | Blocks AI crawlers (`anthropic-ai`, `CCBot`, ...); sitemap lists only today's news | API only | **Excluded** |
| The Analyst (Opta) | Blocks all major AI crawlers | Large | **Excluded** (respect the opt-out) |
| Total Football Analysis | Open (only ad bots blocked) | 11,334 articles; ~8,500 from 2020 on; typed URLs: match 3,095, player 1,847, team 576, head coach 504 | **Main source** |
| Breaking the Lines | Explicitly welcomes AI use with citation | Since Sep 2024 only; mixed with sponsored off-topic posts | Use 2024-25 onward, filtered |
| Spielverlagerung | Open | ~600 posts, mostly older | Minor source |
| GDELT news index | No response | — | Not usable |

Coverage is skewed to big clubs: Chelsea, Liverpool and Arsenal have 300-400 TFA articles each;
many smaller clubs have few or none. Spread over 576 club-seasons, TFA averages about 15 articles
per club-season. A quota of 40 per club-season is not reachable from sources that permit this
use, so Wikipedia (CC BY-SA) is the coverage baseline and the quality report shows thin
club-seasons honestly.

## 6. Still to check

- Player matching between FBref and Transfermarkt (name + birth year + club + season; ADR 011).
- Text sources: Wikipedia API and the Guardian Open Platform, before M4.
