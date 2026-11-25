# TactIQ

A football scouting assistant for Europe's top five leagues, seasons 2020-21 to 2025-26. Ask
for a scout report, a comparison or a player search in plain English; get an answer where
**every number is computed from data by code, never written by the language model**, and every
playing-style claim cites the article it came from.

```
$ make ask Q="Scout report for Mohamed Salah 2024-25"

Mohamed Salah, 2024-25

Salah featured in 98.7% of league minutes, delivering 29 goals and 18 assists. Defensive
contributions are limited, with tackles won and interceptions both in the low percentiles.

Playing style: Under Arne Slot, Salah operates higher up the pitch, often occupying the
half-space on the right flank and occasionally drifting centrally to exploit space behind the
defence [e4]. ...
  [e4] Mohamed Salah Scout Report At Liverpool 2024/2025 ... | TFA (2025-06-14) https://...

metric                         Mohamed Salah    percentile
-----------------------------  ---------------  ----------
Goals per 90                   0.77 per 90              99
Non-penalty goals per 90       0.53 per 90              98
Shots on target %              46.9%                    87
Tackles won per 90             0.29 per 90               2
...
Not covered: No xG, dribbling or touch data; attacking output is goals, assists, shots and shot accuracy.
Method: Percentiles compare players in the same role and season with at least 900 league minutes.
```

It also runs as an API and a web UI (`make api`, `make ui`, or `make up` with Docker).

## What it answers

| Intent | Example | How |
|---|---|---|
| Scout report | "How good was Jamal Musiala in 2023-24?" | Player's stats and role percentiles, plus cited playing-style evidence from articles |
| Comparison | "Kane or Lewandowski in 2023-24, who was better?" | Side-by-side facts; per-metric leaders computed in code |
| Player search | "Centre-backs under 23 in Serie A with the most interceptions per 90 in 2024-25" · "Find a replacement for Rodri under 26 and under 40M" | Filters and ranking in pandas; similarity on role-compatible style vectors |
| Refusal | "What was Haaland's xG in 2022-23?" · "Scout report for Pelé" | Unknown players, out-of-range seasons, missing metrics and off-topic questions are refused with a reason |

## How it works

```
OFFLINE  make build
  FBref + Transfermarkt ──► clean ──► player/team ID crosswalk ──► quality gates ──► parquet
  parquet ──► per-90s · role percentiles · similarity vectors ──► features parquet
  articles ──► chunk ──► tag players/clubs ──► embed (bge-small) ──► Chroma

ONLINE   one question
  Streamlit UI ──► FastAPI ──► LangGraph pipeline:
    guard input ─► parse (regex) ─► plan (router LLM, JSON schema) ─► resolve names/seasons
      ─► facts (pandas)  +  evidence (BM25 + dense, RRF, reranker; web fallback)
      ─► write (LLM writes text with fact references like {f:p1.goals}) ─► render numbers in code
      ─► verify (no stray numbers, citations required) ─► rewrite once ─► Report
  every request is a Langfuse trace
```

The central design choice (ADR 009): the writer model never sees a number it could copy wrong.
It receives facts with IDs and ratings ("strong / average / weak") and writes `{f:id}`
placeholders; code renders the numbers. A verifier rejects any digit or number word the model
writes itself, asks for one rewrite, and then drops offending sentences. The old prototype this
project replaces reported confident numbers attached to the wrong player; this design makes that
class of error impossible.

Other decisions, each with an ADR in [docs/decisions/](docs/decisions/README.md):

- **Structured data is never embedded.** Stats live in parquet and are looked up exactly;
  only article text goes into the vector store, linked to the same player IDs (ADR 002).
- **Own player identity.** Transfermarkt IDs, with an FBref crosswalk built from Wikidata ID
  pairs plus name/birth-year matching, and quality gates on the match rate (ADR 011).
- **Free models only.** Router `openai/gpt-oss-20b` and writer `openai/gpt-oss-120b` on Groq,
  with Gemini as fallback; local ONNX embeddings and reranker (fastembed); every response is
  cached (ADR 003, 005).
- **Evaluation independent of the runtime checks.** A different model family judges the
  answers, and exact checks re-read the data independently of the pipeline (ADR 004).

Full design: [docs/architecture.md](docs/architecture.md) and the per-component designs in
[docs/design/](docs/design/).

## Data

| Source | What | Notes |
|---|---|---|
| FBref (Big 5 player tables: shooting, goalkeeping, passing, misc) | Per-season player stats | FBref blocks automated access, so the pages are saved by hand from a browser into `data/raw/fbref_manual/` |
| Transfermarkt dataset (CC0) | Players, clubs, positions, market values, appearances | |
| Wikidata | FBref ↔ Transfermarkt player ID pairs | Used for the crosswalk |
| Total Football Analysis | 335 player, team and coach analyses (4,432 chunks) | Fetched politely, respecting robots.txt |
| Tavily web search | Fallback when no indexed article covers the player | Sites that opt out of AI use are excluded |

Result: 16,306 player-seasons, 6,249 players, 82 feature columns. Sites whose terms or robots.txt
opt out of AI/RAG use (BBC, The Guardian, The Analyst) are not used. Scraped data is never
committed or put in the Docker image (ADR 012).

**Known data gaps.** FBref lost its Opta advanced data in January 2026, so there is no xG,
progressive actions, dribbling, passing or aerial data. Answers state this in a "Not covered"
note, and questions about these metrics are refused.

## Evaluation

Two evaluations ([docs/design/04-evaluation.md](docs/design/04-evaluation.md)):

- **End to end:** 40 labelled questions (10 per intent plus 10 that must be refused), run
  through the same `answer()` the UI uses. Exact checks against the data, plus a Gemini judge
  for faithfulness, answer relevance and context precision. Scores also go to Langfuse.
- **Retrieval only:** no LLM; each search variant is scored on finding a player's own scouting
  report.

**End to end, latest run** (`eval/results/20261118-130825.md`), compared with the first run:

| Metric | First run | Latest |
|---|---|---|
| Intent and refusal correct | 1.000 | 1.000 |
| Right player / right season | 0.955 / 0.950 | **1.000 / 1.000** |
| Every number backed by data | 0.998 | **1.000** |
| Facts match the data; screen filters and top result | 1.000 | 1.000 |
| Faithfulness (judge) | 0.918 | 0.913 |
| Answer relevance (judge) | 0.976 | 0.967 |
| Context precision (judge, 6–7 answers with evidence) | 1.000 | 0.667 |
| Median / p95 latency (free tiers) | 30 s / 55 s | 28 s / 57 s |

Between the runs, the evaluation found and I fixed: a namesake picked for "Son", Carlos Vinícius
picked for "Vinicius", counts written as words slipping past the verifier, and article chunks
that were unreachable because they did not name the player. Judged quality is flat because none
of the fixes targeted the writer, and the judge differs between runs (the larger free Gemini
models were overloaded during run 2), so treat judged scores as indicative.

**Retrieval** (42 players, precision@5): dense 0.952, hybrid 0.905, hybrid + reranker 0.833,
BM25 0.705, random order 0.671. The reranker lowers precision on this label, so whether to keep
it is an open question (see below).

## Run it

Requires [uv](https://docs.astral.sh/uv/), `make`, and free API keys for
[Groq](https://console.groq.com) (required), Google AI Studio (Gemini fallback and judge),
and optionally Langfuse and Tavily.

```bash
make setup         # Python 3.12, dependencies, git hooks
make env           # creates .env; fill in the keys
# save the FBref pages into data/raw/fbref_manual/ (see docs/design/01-ingestion.md)
make build         # data -> features -> article index
make ask Q="Haaland vs Mbappe 2024-25"
```

Web app, in two terminals:

```bash
make api           # http://localhost:8000  (OpenAPI docs at /docs)
make ui            # http://localhost:8501
```

Or with Docker (after `make build`): `make up`.

| Command | What it does |
|---|---|
| `make check` | Lint (ruff), type-check (mypy strict), unit tests — same as CI |
| `make eval` | 40-question evaluation; `ARGS="--ids s01,c01"` for a subset |
| `uv run tactiq-eval retrieval` | Retrieval-only evaluation (~30 s, no LLM) |
| `make text ARGS="--limit 100"` | Fetch more articles (resumable), then `make index` |
| `make status` | Configured leagues, seasons and sources |

Free-tier note: Groq allows about 200K tokens per model per day and an answer uses about 6K, so a
full uncached evaluation is roughly one per day. Repeated questions are served from the cache.

## Project layout

```
src/tactiq/
  core/         config, errors, logging
  ingest/       sources (FBref, Transfermarkt, Wikidata, articles), identity, quality gates
  analytics/    metric registry, per-90s, percentiles, similarity
  retrieval/    chunking and tagging, embeddings, hybrid search, web fallback
  llm/          providers with fallback, caching and token accounting
  pipeline/     LangGraph graph, intent handlers, prompts, rendering, verification
  evaluation/   exact checks, LLM judge, runners
  api/  ui/     FastAPI and Streamlit
config/         app.yaml (models, retrieval), ingest.yaml (leagues, seasons, sources)
eval/           question set and results
docs/           architecture, ADRs, per-component designs
```

## Limitations and next steps

- **Writer wording.** Numbers are always right, but the words around them sometimes are not:
  comparison sentences that contradict the computed leader, or mix up fouls drawn and committed.
  Next: a claim check of each comparison sentence against the `leader` facts.
- **Evidence about the wrong player.** When no article covers the asked season, retrieval can
  return a teammate's analysis that mentions the player, and the writer may attribute it to
  them. Next: only use passages whose subject is the player.
- **Article coverage** is uneven (335 articles, skewed to big clubs); many players have no
  playing-style section. Wikipedia profiles are built but need a contact address for Wikimedia's
  API policy.
- **No advanced metrics** (xG, progressive actions) since FBref lost its Opta data.
- **Reranker** lowers retrieval precision on the proxy label; needs an end-to-end comparison.
- **Latency** is 28 s median on free tiers; a slimmer writer prompt would cut tokens and rewrites.

## Background

This is a rebuild of a 2025 internship prototype, from scratch, with the lessons written down:
numbers computed in code, an evaluation that does not grade its own homework, and data sources
chosen for what they actually provide and permit.
