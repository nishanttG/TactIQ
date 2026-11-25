# M2 — Analytics (low-level design)

**Status:** Built · 2026-11-03 · Component 2 of `docs/architecture.md`.

## 1. Goal

`make features` (`tactiq-features build`) turns `data/processed/` into comparable, context-aware
features in `data/features/`. Every number the query pipeline states later is computed here or
from these tables, never by an LLM (P1, ADR 009).

## 2. Metric registry (`tactiq/analytics/metrics.py`)

Each metric is declared once with its formula and how to describe it:

| Field | Meaning |
|---|---|
| `name` | Stable ID used as a fact reference, e.g. `npg_p90` |
| `label` | Human name, e.g. "Non-penalty goals per 90" |
| `kind` | `per90` (count ÷ minutes × 90) or `ratio` (numerator ÷ denominator) |
| `numerator`, `denominator` | Source columns |
| `min_denominator` | Below this the value is missing, not noisy (e.g. shot accuracy needs ≥ 10 shots) |
| `groups` | Position groups the metric applies to |
| `higher_is_better` | `True`, `False` (e.g. goals conceded), or `None` (neutral, e.g. shots faced) |
| `unit` | `per90`, `pct` or `count`, for rendering |

The renderer and the writer prompt later read labels and units from this registry, so a metric is
described the same way everywhere.

## 3. Positions

- **Role** from Transfermarkt's main position in lineups: GK, CB, FB, DM, CM, AM, W, ST.
- **Position group** (GK, DF, MF, FW) from the role. Players without lineup data fall back to
  FBref's position.

## 4. Outputs (`data/features/`)

| Table | Grain | Contents |
|---|---|---|
| `player_season_features` | player × season | context (league, clubs, role, group, age at 1 August, height, foot, minutes, starts, minutes share, market value at season start and end) and every metric value |
| `percentiles` | player × season × pool type × metric (long) | value, percentile, pool, pool size, `in_pool`. Two pool types: `role` (e.g. among centre-backs) and `position_group` (among all defenders) |
| `similar_players` | player × season × rank | top 20 most similar player-seasons in compatible roles, any season, with a similarity score |

## 5. Rules

- **Comparison pool:** same season and same role (or position group), at least 900 minutes
  (`config/app.yaml` → `analytics.min_minutes_for_percentiles`). Players under the threshold get a
  percentile against the pool but `in_pool = false`, so answers can say "small sample".
- **Percentile:** share of the pool with a lower value plus half of ties (0–100). Direction is not
  flipped; `higher_is_better` tells the renderer how to word it.
- **Minutes share:** minutes ÷ (league matches per club × 90), using the league of the club where
  the player played most.
- **Market value:** latest Transfermarkt valuation on or before 1 August (start) and 30 June
  (end); missing if none in the previous 12 months.
- **Similarity:** cosine similarity of centred position-group percentile vectors over the group's
  style metrics (missing values count as 50th percentile). Pool players only. Candidates are
  limited to compatible roles: DM↔CM, CM↔AM, AM↔W, W↔ST; CB, FB and GK only match themselves.
- **Definitions follow FBref** where FBref publishes the stat, so numbers match what users see
  there (e.g. save % = (shots on target faced − goals conceded) ÷ shots on target faced).

## 6. First build (2026-11-03)

- 16,306 player-seasons; 485k percentile rows; 194k similarity rows; about 6 seconds.
- Spot checks: Salah 2024-25 assists per 90 at the 99th percentile among forwards; Alisson 2024-25
  save % 72.6 (matches FBref), 86th percentile; Van Dijk 2024-25 tackles won 8th percentile among
  centre-backs, interceptions 85th.
- Known limit: without passing data, style vectors lean on shooting and defensive actions.
  Similar players to Rodri 2023-24 are goal-scoring central midfielders, not deep-lying
  playmakers. Reports must not claim stylistic similarity beyond the metrics used.

## 7. Tests

Per-90 and ratio formulas including thresholds, percentile ranks with ties, role mapping, market
value lookup by date, and that similarity ranks an identical player first.
