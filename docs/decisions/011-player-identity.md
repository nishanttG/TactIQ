# 011 — Own player IDs with a source crosswalk

**Status:** Accepted · 2026-11-03

**Context.** Each source has its own player IDs and name spellings (accents, short names,
transliterations). Players transfer mid-season, and some share names. A wrong match attaches the
right-looking numbers to the wrong person, which is the most damaging error the system can make.

**Decision.**

- TactIQ assigns its own stable `player_id` and `team_id`.
- `player_xref.parquet` maps each source ID to a `player_id`, recording the match method and a
  confidence score.
- Matching order:
  1. cross-source ID links from Wikidata or the sources themselves
  2. exact normalized name + birth date
  3. fuzzy name (rapidfuzz) + team + season, above a configured score
  4. manual entries in `config/player_overrides.yaml`
- Unmatched or low-confidence records are kept out of the joined tables and listed in the quality
  report, sorted by minutes played.
- Ingestion fails if the match rate for players with 900+ minutes falls below a configured
  threshold.

**Why.** The crosswalk makes every join explainable and fixable, and the gate stops a bad build
before it reaches the pipeline.
