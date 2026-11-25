# M3 — Query pipeline, stats lane (low-level design)

**Status:** Built · 2026-11-03 · Component 3 of `docs/architecture.md`. The text lane (blogs,
Wikipedia) is M4; this milestone answers from the feature tables only.

## 1. Goal

`tactiq.pipeline.answer(question) -> Report`. Used by the CLI (`tactiq ask`), later by the API
and the eval runner. Every number in a report comes from the feature tables via a `FactSet`; the
LLM only writes words around fact references (ADR 009).

## 2. Intents in M3

| Intent | Example | Facts |
|---|---|---|
| `scout_report` | "Scout report for Florian Wirtz" | profile, minutes, value, role-percentiles for the position's metrics, similar players |
| `comparison` | "Haaland vs Mbappé 2024-25" | the same per player (2-3 players), shared metrics side by side |
| `screen` | "U23 centre-backs in Serie A under €20M with the most interceptions" | filtered, sorted table built by pandas; or "similar to X" with the same filters |
| `unsupported` | weather, transfers news, metrics we don't have | refusal with reason |

## 3. Graph (LangGraph, typed state, one node per file)

```
guard_input → pre_parse → plan (router LLM) → resolve → facts → write (writer LLM) → verify ──► finish
     │             │                 │         │                            │  ▲
     └──── refuse ◄┴─────────────────┴─────────┘                    fail    └─ rewrite (once)
```

| Node | Does | LLM? |
|---|---|---|
| `guard_input` | length 3–500 chars; prompt-injection patterns; strip control characters | no |
| `pre_parse` | seasons (regex; "this season" → refusal, "last season" → latest), roles ("centre-backs" → CB), replacement wording and the target name ("replacement for X") | no |
| `plan` | question → `QueryPlan` (intent, player names, seasons, screen filters, metric names from the registry) | router |
| `resolve` | names → player IDs (rapidfuzz on normalized names, tie-break by minutes; ambiguous → ask); seasons default to the player's latest season with ≥ 1 minute, or the latest data season for screens; unknown metric → refusal naming what exists | no |
| `facts` | intent handler builds the `FactSet` and the report table | no |
| `write` | writer gets the fact list (id, label, rendered value) and writes headline, summary, strengths, concerns using `{f:id}` only | writer |
| `verify` | rejects digits outside fact references (season labels and formations allowed) and unknown fact IDs; one rewrite with the errors; then drops offending sentences and records a warning | no |
| `finish` | renders references, attaches table, coverage note, sources, data-as-of | no |

## 4. Data contracts (`tactiq/pipeline/schemas.py`)

- `QueryPlan`: `intent`, `players: list[str]`, `seasons: list[str]`, `screen: ScreenSpec | None`.
- `ScreenSpec`: `roles`, `position_group`, `leagues`, `min_age`, `max_age`, `max_value_eur`,
  `min_minutes` (default 900), `metric`, `ascending`, `limit` (≤ 25), `similar_to`.
- `Fact`: `id`, `label`, `value`, `unit` (`per90`, `pct`, `percentile`, `eur`, `count`, `years`,
  `minutes`, `text`), plus optional `pool`, `pool_size`, `season`.
- `Report`: `intent`, `question`, `headline`, `summary`, `strengths`, `concerns`, `table`,
  `facts`, `coverage_note`, `warnings`, `sources`, `data_as_of`, `refusal`.

## 5. Rendering

One function per unit: per-90 to 2 decimals, percentages to 1 decimal with `%`, percentiles as
ordinals ("87th percentile among centre-backs"), euros as `€45M` / `€800K`, ages as whole years.

## 6. LLM layer (`tactiq/llm/`)

`structured(role, schema, messages)`: primary model, then the fallback from `config/app.yaml`
on error; temperature 0; disk cache keyed by provider, model, schema and messages (so eval reruns
are free and deterministic). Returns a validated Pydantic object or raises `ProviderError`.

## 7. Coverage notes

Static per position group, e.g. defenders: "No tackles attempted, blocks, clearances, aerial
duels or passing data are available; defensive output is interceptions and tackles won."

## 8. What testing changed (2026-11-03)

Running real questions exposed problems that shaped the design:

| Problem seen | Fix |
|---|---|
| Writer copied numbers it could see ("97.4%", "37 matches") | Prompt shows how references render; verify catches them; one rewrite, then the sentence is dropped |
| "per 90" in metric names flagged as a written number | `per 90` allowed in verify |
| "8th percentile percentile" | Percentile renders as one phrase; doubled units removed after a reference |
| Few fouls (9th percentile) listed as a concern | Fact list carries a direction-aware rating (strong / average / weak) |
| Writer compared numbers wrongly ("89th is stronger than 100th") | Code decides the leader per metric (`cmp.<metric>.leader`); writer only reports it |
| Writer invented a range ("aged 24 to 24") | Code provides `screen.*_min` / `screen.*_max` facts; prompt forbids computing ranges |
| Router dropped "Rodri" from "replacement for Rodri" | `pre_parse` extracts the target and forces a similarity screen |
| Rodri's latest season had few minutes | Similarity target uses the latest season with 900+ minutes |
| Groq tool call invented a tool name | Groq uses JSON-schema mode; Gemini fallback caught it meanwhile |
| Empty headline | Verify asks for a rewrite; code builds a fallback headline |

Known gaps for M5 to measure: numbers written as words ("two-thirds") are not caught;
three-player comparisons send about 3,700 prompt tokens, which with reasoning output reaches
Groq's 8,000 tokens-per-minute free limit and adds waiting time.

## 9. Tests

Season parsing, name resolution (accents, ambiguity, tie-break), each intent's FactSet on fixture
features, rendering of every unit, verify rules (digits, unknown IDs, allowed tokens), and the
graph end to end with a fake LLM. Live LLM tests are marked `live`.

## 10. Text lane (first version, 2026-11-03)

Built from the first 98 Total Football Analysis articles; the rest of the archive is fetched with
`make text` (resumable) and indexed with `make index`.

- **Fetch** (`tactiq-ingest text`): sitemap discovery, robots.txt checked per URL, one request
  every 2.5 s with retries, extracted text and raw HTML saved per article; reruns skip saved ones.
- **Index** (`tactiq-ingest index`): scope by real publication date (Aug 2020 – Jun 2026) and by
  mention of an in-scope club or player (sitemap dates are update dates); ~180-word chunks with
  overlap; players tagged by full normalized name, clubs by name; chunks that name nobody inherit
  the article's single subject. `bge-small-en-v1.5` embeddings in Chroma (`tactical_chunks`).
  First build: 83 articles kept of 98, 1,067 chunks, 311 players linked.
- **Search** (`tactiq.retrieval.search.for_player`): chunks linked to the player, preferring the
  requested season → BM25 and dense rankings → reciprocal-rank fusion → `ms-marco-MiniLM-L-6-v2`
  rerank → top 5 above `retrieval.min_rerank_score`, else no evidence.
- **Writer**: passages go in an `<evidence>` block marked as source material, not instructions;
  `playing_style` sentences must cite `[eN]`; verify rejects uncited or unknown citations and
  numbers copied from evidence. Code adds a note when evidence is from a different season.
- Runtime: fastembed (ONNX) runs the ADR 005 models without installing PyTorch.

- **Web fallback** (`tactiq.retrieval.web`): when the index has nothing on a player, Tavily
  search (basic depth, cached on disk) with opted-out domains excluded both in the request and
  again on the results; results must mention the player's surname. Reports say the evidence came
  from web search. First test: Alexander Isak, no indexed articles, found a TFA piece via Tavily.
- **Wikipedia baseline** (`tactiq-ingest wiki`): Wikidata maps Transfermarkt IDs to English
  Wikipedia titles; the MediaWiki API returns the "Style of play" section. Indexed as undated
  `profile` chunks linked to that one player. Wikimedia throttles (HTTP 429) clients without
  contact details in the User-Agent, so `WIKIMEDIA_CONTACT` must be set in .env; 429 responses
  respect Retry-After.
- Article IDs use a CRC32 of the URL (Python's `hash()` changes between runs).

Not built yet: Breaking the Lines / Spielverlagerung, claim checking (MiniCheck), tuning
`min_rerank_score` (0.0 for now).
