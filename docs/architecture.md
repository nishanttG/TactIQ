# TactIQ — Architecture

**Status:** Draft v2 for review · **Date:** 2026-11-03 · **Previous draft:** 2026-10-15

TactIQ is a rebuild of a 2025 prototype. The prototype lives in the `FDV-Tasks` repository
(`TactIQ/` folder, commit `4f1e8fc`) and is used for reference only. The only part carried over
is the position-specific report structure from `src/agents/position_prompts.py`.

## 1. Purpose

TactIQ is a football scouting assistant for scouts, analysts and fans who want evidence-based
answers about players and teams in Europe's top five leagues.

Example questions:

- "Scout report for Florian Wirtz"
- "Haaland vs Mbappé, 2024-25"
- "Find a replacement for Rodri under 26 and under €40M"
- "Most tackles + interceptions per 90 among U21 midfielders in Serie A, 2024-25"
- "Compared to 2020-21, how much better has Alisson been in 2025-26?" *(v2)*
- "Would Wirtz fit a 4-3-3?" *(v2)*

The project is a **portfolio piece**. It is judged on engineering quality: a clear architecture,
correct numbers, an honest evaluation, tests and tracing. Uptime and scale are not goals.

## 2. Design principles

These rules settle most design questions. Each one fixes a specific failure of the prototype.

| # | Principle | Prototype failure it prevents |
|---|---|---|
| P1 | **Code computes numbers; the LLM never writes them.** The writer refers to facts by ID and code renders the values (ADR 009). | A Wirtz report quoted Salah's goals. |
| P2 | **Structured data is queried, not searched.** Stats live in parquet and are looked up by ID. Only prose is embedded. | 70k stat "documents" retrieved by semantic search. |
| P3 | **Refuse instead of guess.** Unknown player, missing season or no evidence leads to a clear refusal. | Silent fallbacks to other seasons or players. |
| P4 | **The evaluation is independent of the system.** The checker that filters answers at runtime is not the judge that scores them (ADR 004). | Keyword "faithfulness" with a 0.65 floor and adjusted scores. |
| P5 | **Everything is reproducible.** One command rebuilds the data; one command reruns the eval. | Notebook cells run by hand, out of order. |
| P6 | **Config over code.** Providers, model names, thresholds and source lists live in YAML. | Hardcoded models that Groq later retired. |
| P7 | **Fail loudly.** No bare `except`; every degraded path is logged and visible in the answer. | Six silent `except` blocks. |
| P8 | **External text is untrusted.** Blog and web text is data, never instructions. | — (new risk with a text lane) |

## 3. Success criteria

| # | Criterion | Measured by | v1 target |
|---|---|---|---|
| S1 | Numbers in answers match the data | Number accuracy (exact, automatic) | 100% by construction; verified |
| S2 | Narrative claims are supported | Faithfulness by an independent LLM judge + 30 hand-labelled answers | Reported raw |
| S3 | Right player, team and season | Entity/season hit rate | ≥ 95% |
| S4 | Question understood | Intent accuracy | ≥ 90% |
| S5 | Unanswerable questions refused | Correct-refusal rate | ≥ 90% |
| S6 | Data rebuilds with one command | `tactiq-ingest run` on a clean checkout | Passes |
| S7 | Results reported honestly | README shows raw numbers, sample sizes and misses | Always |

Targets are set before the first eval run and are not changed to fit results.

## 4. Scope

### v1 (thin slice, end to end)

- **Leagues/seasons:** top five leagues, six seasons from 2020-21 to 2025-26, static snapshot
  (data as of June 2026). 2020-21 was played mostly without crowds; analyses that depend on home
  advantage flag it.
- **Structured sources (ADR 012):** the Transfermarkt dataset (bio, positions, market values,
  contracts, transfers, per-match appearances, match events, lineups, scores) and Wikidata
  (cross-source IDs). Understat and FBref are designed in but disabled: they could not be fetched
  from the build machine (2026-11-03). No xG, defensive, passing or save data until they return.
- **Unstructured sources (ADR 012):** Wikipedia playing-style sections, the Guardian Open
  Platform, and 2–3 tactical blogs that pass the M0 check.
- **Intents:** `scout_report`, `comparison`, `screen` (filter, rank, similar players).
- **Checks:** number rendering and verification, refusals, input guardrails.
- **Coverage notes:** every report states which aspects its position's data covers.
- **Evaluation:** ~40 questions (10 per intent + 10 guardrail/refusal cases), Langfuse.
- **Delivery:** Python package + CLI, FastAPI, Streamlit, Docker Compose, README with results.

### v2 (added after v1 ships)

- More sources: Understat team data (PPDA, xG against), ClubElo (opponent strength), more blogs.
- More intents: evaluation, trend, stat query, tactical fit, transfer value, team analysis.
- Analytics: role clustering, context adjustments (team strength, league), luck (G−xG).
- Tavily web fallback for the text lane.
- Understat shot-level data (goals conceded vs xG faced for goalkeepers, shot maps).

### Non-goals

Live data refresh, leagues outside the top five, UEFA and national teams, injuries and news,
authentication, multi-user accounts, local LLMs.

## 5. Constraints

- **Free services only:** Groq free plan, Gemini free tier, Langfuse Cloud free tier, Guardian
  Open Platform developer key, Tavily free plan (v2). Limits change; check them in each console
  before a large eval run.
- **No free FBref-equivalent exists.** FBref lost its Opta data in January 2026. Stats come from
  several partial sources (ADR 012), so features are defined by what those sources provide.
- **One machine, no database server:** parquet files plus an embedded Chroma store.
- **Models change:** Groq retired several models in 2026 and marks others as "preview". Model
  names live in `config/app.yaml`, never in code.

## 6. Architecture

```
                              OFFLINE  (tactiq-ingest run)
┌──────────────────────────────────────────────────────────────────────────┐
│ 1. INGESTION                                                             │
│   sources ──► raw cache (append-only, hashed)                            │
│      ──► clean ──► identity (player/team crosswalk) ──► quality gates    │
│      ──► data/processed/*.parquet                                        │
│   blogs ──► extract ──► chunk ──► tag entities ──► embed ──► Chroma      │
│                                                                          │
│ 2. ANALYTICS                                                             │
│   per-90 · percentiles within position group · similarity vectors        │
│      ──► data/features/*.parquet                     ──► manifest.json   │
└──────────────────────────────────────────────────────────────────────────┘

                              ONLINE  (per question)
┌──────────┐ HTTP ┌────────────────────────────────────────────────────────┐
│Streamlit │─────►│ FastAPI ──► 3. QUERY PIPELINE (LangGraph)              │
│   UI     │◄─────│                                                        │
└──────────┘      │  guard_input ─► parse ─► plan (LLM) ─► resolve         │
                  │       │                                   │            │
                  │    refuse ◄───── unknown entity / season ─┤            │
                  │                                           ▼            │
                  │                 facts (stats lane, pure pandas)        │
                  │                 evidence (text lane, scout_report)     │
                  │                                           ▼            │
                  │  write (LLM, fact refs only) ─► render ─► verify       │
                  │                    ▲                        │          │
                  │                    └──── rewrite once ◄─────┤ fail     │
                  │                                             ▼          │
                  │                          Report (typed) + sources      │
                  └───────────────────────┬────────────────────────────────┘
                                          │ traces, scores
                                          ▼
                  ┌────────────────────────────────────────────────────────┐
                  │ Langfuse ◄── 4. EVALUATION (dataset, runs, metrics)    │
                  └────────────────────────────────────────────────────────┘
```

### 6.1 Two kinds of data

| | Structured (stats, values) | Unstructured (blogs) |
|---|---|---|
| Use | Exact lookup and computation | Search by meaning |
| Storage | Parquet (source of truth) | Chroma collection `tactical_chunks` |
| Embedded? | **Never** | Yes (`BAAI/bge-small-en-v1.5`) |
| Link | `player_id`, `team_id` | `chunk_entities.parquet` maps chunks to the same IDs |

### 6.2 Layering

Code dependencies point one way. Lower layers never import higher ones.

```
ui ──► api ──► pipeline ──► { analytics (read-only features), retrieval, llm } ──► core
ingest ──► core
core = config, ids, schemas, logging, errors
```

The pipeline exposes one function, `answer(question) -> Report`. The CLI, API and eval runner
all call it, so the eval tests exactly what users get.

## 7. Components

| # | Component | Responsibility | Inputs → outputs | Low-level design |
|---|---|---|---|---|
| 0 | Data spike | Confirm which columns each source provides for all seasons | — → `docs/design/00-data-spike.md` | Before anything else |
| 1 | Ingestion | Download, clean, resolve identity, validate; chunk and index blogs | Sources + `config/ingest.yaml` → `data/processed/`, Chroma, manifest, quality report | `design/01-ingestion.md` |
| 2 | Analytics | Comparable features | `data/processed/` → `data/features/` | `design/02-analytics.md` |
| 3 | Query pipeline | Question → checked, typed report | Question → `Report` | `design/03-query-pipeline.md` |
| 4 | Evaluation | Measure quality, track experiments | Eval dataset → Langfuse scores, results table | `design/04-evaluation.md` |
| 5 | API + UI | Serve and present reports | HTTP → JSON; UI renders by intent | `design/05-api-ui.md` |

Each low-level design is written just before its component is built.

## 8. Data model

| Table | Grain | Key | Version |
|---|---|---|---|
| `players.parquet` | player (name, name variants, birth date, foot, nationality) | `player_id` | v1 |
| `player_xref.parquet` | player × source (source ID, match method, confidence) | `player_id, source` | v1 |
| `teams.parquet` | team (name variants, league) | `team_id` | v1 |
| `player_team_seasons.parquet` | player × team × season | `player_id, team_id, season` | v1 |
| `player_seasons.parquet` | player × season (aggregated across teams) | `player_id, season` | v1 |
| `valuations.parquet` | player × date | `player_id, date` | v1 |
| `blogs.parquet` / `chunks.parquet` / `chunk_entities.parquet` | article / chunk / chunk × entity | — | v1 |
| `features/player_season_features.parquet` | player × season (per-90, percentiles) | `player_id, season` | v1 |
| `features/similarity.parquet` | player × season vectors | `player_id, season` | v1 |
| `team_seasons.parquet`, `team_strength.parquet`, `player_matches.parquet` | — | — | v2 |
| `manifest.json` | one per build: source hashes, row counts, model names, config hash | — | v1 |

**Identity.** `player_id` is TactIQ's own stable ID. `player_xref` maps every source's ID to it.
Matching goes: exact source-ID links where they exist → name + birth date → fuzzy name + team +
season, with `config/player_overrides.yaml` for manual fixes. The quality report shows the match
rate per source and lists unmatched players with high minutes. Ingestion fails if the match rate
for players over 900 minutes drops below a configured threshold.

**Comparison pools.** Percentiles are computed within position group (GK, DF, MF, FW) and season,
for players above a minutes threshold (default 900). Each percentile row records its pool size.

## 9. Query pipeline

```
question
  → guard_input   length, language, off-topic, injection patterns          (Python)
  → parse         seasons by regex, candidate names by rapidfuzz           (Python)
  → plan          QueryPlan {intent, players[], teams[], seasons[], filters} (router LLM, JSON schema)
  → resolve       IDs from players.parquet; ambiguous → ask, missing → refuse (Python)
  → facts         intent handler loads a FactSet from features            (pandas)
  → evidence      scout_report only: blog chunks filtered by entity ID
                  → hybrid search (BM25 + dense) → rerank → top 3–5
                  → best score below threshold → no tactical section (v1) / Tavily (v2)
  → write         narrative with fact references like {f:xg_p90}         (writer LLM)
  → render        code substitutes values, units and percentiles          (Python)
  → verify        (a) no raw numbers outside fact refs
                  (b) every fact ref exists in the FactSet
                  (c) claim check per sentence against facts + evidence
                  fail → rewrite once → still failing: drop the sentence and note it
  → Report        typed per intent (Pydantic) + sources + "data as of" date
```

- **Intent handlers** (ADR 008): each declares the facts it needs, its output schema and its
  prompt template. Scout reports use position-specific templates (GK/DF/MF/FW).
- **Fact references** (ADR 009) make S1 a lookup instead of a judgment call.
- **Claim check** at runtime uses a small local model (MiniCheck RoBERTa or Flan-T5 size, chosen
  by a latency test). Its job is filtering, not scoring; scoring is the eval's job (P4).
- **Untrusted text** (P8): blog and web text goes into the prompt in a delimited block marked as
  quoted material, and the writer is told never to follow instructions from it.
- **State** is a fully declared, typed LangGraph state. One node per file; routing functions
  are pure and unit-tested.

## 10. Models and services

| Role | Default | Alternative (config switch) | Why |
|---|---|---|---|
| Router | Groq `openai/gpt-oss-20b` | Gemini Flash-Lite class | Short JSON output, fast |
| Writer | Groq `openai/gpt-oss-120b` | Gemini Flash class | Best free quality |
| Eval judge (offline) | Gemini (Flash class) | Groq `qwen/qwen3.8-27b` (preview) | Different family from the writer |
| Embeddings | `BAAI/bge-small-en-v1.5` (local) | — | 512 tokens, 384-dim |
| Reranker | `cross-encoder/ms-marco-MiniLM-L-6-v2` (local) | — | Top ~25 → 3–5 |
| Claim check | MiniCheck, small variant (local) | — | Runtime filter only |
| Tracing / eval store | Langfuse Cloud | self-hosted Langfuse | Open source |
| Web fallback (v2) | Tavily basic search, cached | — | 1,000 credits/month |

**Provider layer (ADR 003).** All LLM calls go through `tactiq.llm.get_model(role)`, which reads
`config/app.yaml` and returns a LangChain chat model (`langchain-groq` or
`langchain-google-genai`). Calls use structured output against Pydantic schemas, temperature 0,
timeouts, retries with backoff on 429/5xx, and automatic fallback to the alternative provider.
A disk cache keyed by (provider, model, prompt hash, schema) makes eval reruns free and
deterministic. Exact Gemini model IDs are pinned in config after checking the AI Studio limits.

## 11. Evaluation

- **Dataset:** ~40 questions in v1 (10 per intent + 10 guardrail cases), ~80 in v2. Stat
  questions are generated from the data, so the expected answers are known. Stored as a Langfuse
  dataset and versioned in `eval/dataset/`.
- **Metrics:**
  - Number accuracy: exact match of rendered values against the FactSet and the source tables.
  - Faithfulness: an independent LLM judge from a different model family than the writer, plus 30
    answers labelled by hand to measure how far the judge can be trusted (agreement rate reported).
  - Entity/season hit rate, intent accuracy, correct refusals: exact match against labels.
  - Latency (p50/p95) and tokens per answer.
  - Optional: RAGAS faithfulness on ~20 answers as a cross-check.
- **Experiments:** every change that touches the pipeline is a Langfuse run. The README holds a
  results table with raw numbers, sample sizes and the commit for each run.

## 12. Cross-cutting concerns

| Concern | Approach |
|---|---|
| Configuration | `config/*.yaml` loaded into Pydantic settings; secrets in `.env`; `.env.example` with placeholders only |
| Errors | Typed exceptions (`EntityNotFound`, `SeasonUnavailable`, `ProviderError` …) mapped to user messages and HTTP codes; no bare `except` |
| Logging | Standard `logging`, configured once in `tactiq/core/logging.py` |
| Observability | One Langfuse trace per request, one span per node; request ID in logs and API responses |
| Reliability | Timeouts, retries with backoff, provider fallback, graceful degradation (no tactical section rather than a failure) |
| Testing | pytest; unit tests for parsing, identity, features, routing, rendering, verify; small fixture parquet files; network tests marked `live` and skipped by default |
| Quality gates | ruff (lint + format), mypy on `src/`, pre-commit, GitHub Actions running lint and tests (no network) |
| Packaging | uv, `pyproject.toml`, `uv.lock`, Python 3.12; Docker Compose for API + UI |
| Legal | Respect robots.txt and rate limits; scraped data is not redistributed (data/ is git-ignored); blogs shown as short excerpts with links |

## 13. Repository layout

```
TactIQ/
├── pyproject.toml · uv.lock · .env.example · README.md · docker-compose.yml
├── config/            app.yaml · ingest.yaml · team_names.yaml · player_overrides.yaml
├── src/tactiq/
│   ├── core/          config · ids · errors · logging · schemas
│   ├── ingest/        sources/ · steps/ · identity.py · quality.py · manifest.py · cli.py
│   ├── analytics/     per90.py · percentiles.py · similarity.py
│   ├── retrieval/     chunk.py · index.py · search.py · rerank.py
│   ├── llm/           providers.py · cache.py
│   ├── pipeline/      graph.py · state.py · nodes/ · intents/ · guardrails/ · render.py · verify.py
│   ├── api/           app.py · schemas.py
│   └── ui/            streamlit_app.py
├── eval/              dataset/ · build_dataset.py · run.py · metrics.py
├── tests/             unit/ · fixtures/ · live/
├── docs/              architecture.md · decisions/ · design/ · plans/
├── data/              (git-ignored) raw/ · processed/ · features/ · reports/ · manifest.json
└── db/                (git-ignored) chroma/
```

## 14. Delivery

| Milestone | Output | Done when |
|---|---|---|
| M0 Data spike | `design/00-data-spike.md`: columns, fetch success and blocking per source and season | ADR 012 accepted |
| M1 Ingestion (v1 sources) | Processed tables, quality report, manifest | `tactiq-ingest run` works on a clean checkout; match-rate gate passes |
| M2 Analytics (v1) | Per-90, percentiles, similarity | Unit tests on fixtures; spot-checks against the source site |
| M3 Pipeline: stats lane | `comparison` and `screen` end to end via CLI | Number accuracy 100% on their eval questions |
| M4 Pipeline: text lane | Blogs indexed; `scout_report` | Retrieval spot-checks; refusal when evidence is weak |
| M5 Evaluation baseline | Full v1 eval run in Langfuse | Results table committed |
| M6 API + UI + Docker | `docker compose up` serves the app | Demo questions work |
| M7 README | Architecture, results, limitations, how to run | — |
| v2 | Sources, intents and analytics listed in §4 | Each addition is an eval run |

Each milestone gets a low-level design (where needed), a short plan, then implementation.

## 15. Risks

| Risk | Impact | Mitigation |
|---|---|---|
| FBref blocks scraping (Cloudflare) | No goalkeeping, defending or passing stats | Fetch once into the append-only raw cache at polite rates; fallback features from Understat (ADR 012) |
| Some metrics gone everywhere (progressive counts, aerials, PSxG) | Less detailed reports | Per-position coverage notes; questions about missing metrics refused with a reason |
| Player matching across sources is wrong | Wrong numbers attached to the wrong player | Own `player_id`, crosswalk with match method, overrides file, match-rate gate in ingestion |
| Free LLM limits or model retirements | Slow evals, broken calls | Two providers behind one interface, model names in config, response cache |
| Preview models disappear (e.g. `qwen/qwen3.8-27b`) | Eval judge unavailable | Judge defaults to Gemini; preview models are only alternatives |
| Blog sources block access or cover few players | Thin scout reports | Check each source in M0; coverage report; tactical section omitted rather than invented |
| Prompt injection via blog or web text | Manipulated output | P8: delimited quoted context, no tools exposed to the writer, output verified |
| Eval judge is unreliable | Misleading faithfulness numbers | Hand-labelled agreement check reported alongside the score |
