# 012 — Data sources after FBref lost its Opta data

**Status:** Accepted · 2026-11-03 · column availability per season confirmed by the M0 data spike

**Context.**

- On 20 January 2026, FBref's data provider (Opta) ended its licence and required the advanced
  data to be deleted. xG, xA/xAG, PSxG, progressive pass and carry counts, shot- and goal-creating
  actions and pressing stats are gone, including past seasons.
- A manual check of the 2024-25 Premier League pages on 2026-11-03 showed that FBref's basic
  **goalkeeping**, **defensive actions**, **passing** and **miscellaneous** tables are still
  published (headers seen; values, player-level tables and older seasons to be confirmed in M0).
- No free source replaces the old FBref like for like. Each covers part of what we need, under
  different terms.

**Options considered (structured).**

| Source | What it gives us | Seasons | Access | Terms / risk |
|---|---|---|---|---|
| **Understat** | xG, xA, npxG, xGChain, xGBuildup, shots, key passes, minutes, position; shot-level data | Big 5 since 2014-15 | Scraping (soccerdata) | Unofficial; widely used by the community; low volume needed |
| **FBref (surviving tables)** | See the table below | To confirm in M0 | Scraping (Cloudflare; soccerdata drives a browser) | Slow and fragile; follow Sports Reference's published rate limits; check its terms in M0 |
| **Transfermarkt open dataset** | Player bio (birth date, foot, height, position), market values, transfers, appearances, match events, lineups | Complete for 2020-21 to 2025-26 (M0) | Download | CC0-1.0 (`dcaribou/transfermarkt-datasets`) |
| **Wikidata** | Cross-source IDs (Transfermarkt, FBref and others), birth dates | All | SPARQL API | CC0 |
| **ClubElo** | Team strength over time | All | Free API | Open |
| **Sofascore** | Season aggregates incl. duels, dribbles, ratings | Big 5 | Unofficial JSON API behind Cloudflare | Not licensed for third-party use |
| **WhoScored** | Opta event data | Big 5 | Scraping with Selenium | Heavy anti-bot; ~11,000 matches; unlicensed |
| **StatsBomb open data** | Full event data | Selected competitions only | Download | Useful only for test fixtures |
| **The Analyst (Opta)** | Advanced stats | Current | Browse only | Not usable as a source |

**FBref tables still published (header check, 2026-11-03).**

| Table | Columns | Used for |
|---|---|---|
| Goalkeeping (`keepers`) | GA, GA90, SoTA, Saves, Save%, W/D/L, CS, CS%, PKatt, PKA, PKsv, PKm | Goalkeepers |
| Defensive actions (`defense`) | Tkl, TklW, tackles by third, dribblers challenged/tackled, challenge Tkl%, Lost, Blocks (Sh, Pass), Int, Tkl+Int, Clr, Err | Defenders, midfielders |
| Passing (`passing`) | Cmp, Att, Cmp% (total, short, medium, long), TotDist, PrgDist, Ast, KP, 1/3, PPA, CrsPA | Midfielders, defenders, creators |
| Miscellaneous (`misc`) | CrdY, CrdR, 2CrdY, Fls, Fld, Off, Crs, Int, TklW, PKwon, PKcon, OG | All |
| Possession (`possession`) | Not checked yet (touches, take-ons, carries) | To confirm in M0 |

Not available from any free licensed source: progressive pass/carry counts, aerial duels (absent
from the `misc` header), ball recoveries, pressures, post-shot xG.

**Text sources, revised 2026-11-03.** Sites whose robots.txt or terms opt out of AI use, RAG
or text and data mining are excluded even when reachable: BBC Sport, The Guardian and The
Analyst. Text comes from Total Football Analysis (main), Breaking the Lines (2024-25 onward,
filtered) and Spielverlagerung, with Wikipedia as the coverage baseline and Tavily as the live
fallback with those excluded domains filtered out. See `docs/design/00-data-spike.md` §5.

**Options considered (unstructured).**

| Source | Strength | Weakness | Terms |
|---|---|---|---|
| **Wikipedia** ("Playing style" and career sections) | Covers almost every top-five-league regular; clean API | Quality varies; not always current | CC BY-SA: storable and quotable with attribution |
| **Guardian Open Platform** | Official API with full article text; strong football coverage | Mostly news; English only | Free developer key for non-commercial use; confirm terms when registering |
| **Tactical blogs** (e.g. The Analyst articles, Between the Posts, Total Football Analysis free pieces) | Real tactical analysis | Thin player coverage; some paywalls; robots.txt varies | Check each site in M0 |
| **Tavily web search** | Fills gaps at query time | Costs credits; uneven quality | Free plan, 1,000 credits/month |

**Revision 2026-11-03: v1 uses only sources that respond from the build machine.** A
connectivity check from the development network gave:

| Source | Result |
|---|---|
| Transfermarkt dataset (R2 download) | `200` in 1.2 s |
| FBref | `403` immediately (Cloudflare challenge; same through soccerdata and with a Chrome TLS fingerprint) |
| ESPN public API | `200`; squad rosters carry per-player season stats |
| Understat | No response within 10 s |

v1 is therefore built on the **Transfermarkt dataset** plus **FBref Big 5 pages saved from a
browser** (36 files, see `docs/design/00-data-spike.md` §4): goalkeeping and shooting complete;
tackles won, interceptions, crosses, fouls and offsides from `misc`/`defense`. ESPN (squad season
stats) was tested and works, but FBref covers the same stats plus 2020-21, so ESPN is kept only as
a backup (coverage confirmed in `docs/design/00-data-spike.md`) (plus Wikidata and the text sources, once
checked). It provides: player bio and position, market values over time, contracts, transfers,
and per-match appearances (minutes, goals, assists, cards), match events (goals, substitutions,
cards with minutes), lineups, scores, formations and managers. From these, the analytics layer
derives output per 90, availability, discipline, team results and goal difference with and
without the player (on/off), and goalkeeper goals conceded and clean sheets.

Not available in v1: xG family, passing, dribbles and carries, tackles attempted, blocks, clearances, aerial duels. Reports state this. Understat
and FBref (decision below) return when they can be fetched; features are defined per column, so
they slot in without restructuring. The rest of this record is the target once they do.

**Decision (target once Understat and FBref are reachable).**

- **Attacking and creation:** Understat (xG family, shots, xGChain, xGBuildup).
- **Goalkeeping, defending and passing:** FBref's surviving `keepers`, `defense`, `passing` and
  `misc` tables (plus `possession` if M0 finds it intact).
- **Bio, values and identity:** the Transfermarkt dataset, with Wikidata cross-source IDs for the
  crosswalk (ADR 011). ClubElo in v2.
- **No shot-level data in v1.** Understat's per-shot data needs one request per match (about
  10,500 for six seasons, roughly 3 hours to fetch). v1 uses season-level pages only, so the full
  build fetches in about 25 minutes. Goals conceded vs xG faced for goalkeepers moves to v2.
- **Text:** Wikipedia for coverage, the Guardian Open Platform for analysis and news, and 2–3
  tactical blogs that pass the M0 check. Tavily in v2.
- **Not used:** Sofascore and WhoScored (unlicensed; WhoScored too heavy), SoFIFA (game ratings,
  not performance data), StatsBomb open data (wrong coverage; test fixtures only).

**Fallback if FBref cannot be fetched reliably.** Goalkeeper reports fall back to goals conceded
and clean sheets from Transfermarkt appearances and match scores; defender and midfielder reports
fall back to xGBuildup, xGChain, and team on/off splits, with a coverage note. The pipeline does not depend on FBref being
present: features are defined per column.

**Consequences.**

- FBref becomes a core source, so its fetch reliability is a top risk. The raw cache is
  append-only and fetched once, so a block after the first full fetch does not break rebuilds.
- Each report carries a coverage note for the player's position (for example, "no aerial duel or
  progressive carry data").
- Questions about metrics we lack (progressive carries, aerial duels, pressures, PSxG) are
  refused with a clear reason rather than answered from proxies.
- The M0 spike records, per source and season: columns present, whether values are populated,
  whether player-level tables exist, fetch success rate, time to fetch and blocking behaviour.
