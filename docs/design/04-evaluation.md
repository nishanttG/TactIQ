# M5 — Evaluation (low-level design)

**Status:** Built · 2026-11-17 · Component 4 of `docs/architecture.md`, decision 004.

## 1. Two evaluations

| | End-to-end (`make eval`) | Retrieval only (`tactiq-eval retrieval`) |
|---|---|---|
| Question | Does the user get a correct, grounded, relevant answer? | Does search put the right passages first, and does each part help? |
| Set | 40 labelled questions, `eval/dataset/questions.yaml` | Every player with a dedicated TFA scouting report and 3+ other chunks |
| LLM | Router and writer (system under test); Gemini judge | None |
| Time | ~25–35 min fresh on free tiers (Groq 8K tokens/min); minutes when cached | ~30 s |
| Output | `eval/results/<run>.{json,md}`, `latest.md`; Langfuse scores per trace | `eval/results/retrieval-<run>.{json,md}`, `retrieval-latest.md` |

Generation is judged against the facts and passages the writer was actually given, so
faithfulness scores the writer, not retrieval; retrieval is scored on its own, without an LLM.

## 2. End-to-end metrics

| Metric | How | Applies to |
|---|---|---|
| `intent_correct`, `refusal_correct` | Exact, against labels | All |
| `entity_correct`, `season_correct` | Resolved player IDs and seasons vs labels | Scout, comparison, similarity |
| `facts_match_data` | Every metric fact re-read from the feature tables, independently of the pipeline | Answers with player facts |
| `numbers_backed_by_facts` | Every number in the text is a rendered fact | Answers |
| `screen_filters_respected`, `screen_top1_correct`, `similar_roles_compatible` | Filters re-applied to the tables; top-1 recomputed | Screens |
| `faithfulness` | Judge labels each sentence supported / unsupported / contradicted | Answers |
| `answer_relevance` | Judge: full 1.0 / partial 0.5 / none 0 | Answers |
| `context_precision` | Judge: share of retrieved passages relevant to player and question | Answers with evidence |
| Latency, tokens, rewrites, fallbacks | Recorded per LLM call (`tactiq.llm.providers.usage_scope`) | All |

The judge is a different model family (Gemini) from the writer (GPT-OSS) and never runs at
answer time. It sees all facts given to the writer, labelled with the player they belong to and
the same direction-aware strong / average / weak rating the writer sees.

**Free-tier constraint.** Gemini allows 20 requests per day per model, so the judge falls back
through four free models (`3.6-flash` → `3.5-flash` → `3.5-flash-lite` → `3.1-flash-lite`); each
record stores the judge model used. LLM responses are cached, so a rerun only makes calls whose
inputs changed.

## 3. Retrieval metrics

Labels come from the data: the chunks of a player's own `player-analysis` article are relevant.
Variants on identical queries: random order, BM25, dense, hybrid (RRF), hybrid + rerank (used),
and dense without the player filter. Metrics: hit@5, precision@5, MRR@10. Hit@5 is uninformative
on this set (random order scores 1.0, because a player's own report is about half their
candidate chunks); precision@5 and MRR are the useful ones.

## 4. Baseline (run `20261117-050608`, 40 questions, 0 errors)

| Metric | Score (n) |
|---|---|
| intent_correct / refusal_correct | 1.000 (40) / 1.000 (40) |
| screen_filters_respected / screen_top1_correct | 1.000 (10) / 1.000 (8) |
| facts_match_data | 1.000 (20) |
| numbers_backed_by_facts | 0.998 (30) |
| entity_correct / season_correct | 0.955 (22) / 0.950 (20) |
| faithfulness | 0.918 (21) |
| answer_relevance | 0.976 (21) |
| context_precision | 1.000 (7) |
| Latency, uncached answers | p50 30.4 s, p95 54.8 s (n=33) |
| Tokens per uncached answer | 5,544 in, 740 out |
| Writer rewrites triggered by the verifier | 27 |

Judge scores cover 21 of 30 answers: the rest hit Gemini's free daily quota.

**What it found**

| Finding | Kind | Fix |
|---|---|---|
| "Son" resolved to a namesake, not Heung-min Son (fuzzy top-8 missed him) | Product bug | Exact full/first/last-name match over all players, decided by minutes |
| "three league goals and one assist" passed the verifier | Product gap | Verifier rejects counts written as words |
| League facts rendered as codes ("ENG"); writer wrote full names | Product gap | League facts render as names |
| Comparison bullets contradicted the computed leaders (Kane vs Lewandowski) | Writer error | Open |
| "Saka operates on the left wing" against evidence saying right | Writer hallucination | Open (claim check) |
| 27 rewrites; 30 s median | Cost / latency | Open (slimmer prompts) |
| Judge saw only referenced facts, without player names or ratings | Harness bug | Judge gets all facts, labelled and rated |

**Retrieval baseline** (38 players): hybrid precision@5 0.700 vs BM25 0.589 and dense 0.668;
rerank 0.674 (no gain); dense *without* the player filter 0.900, which exposed that chunks of a
player's own report were unreachable when they did not name him and the report mentioned
teammates. Fix: chunks inherit the article's subject (player in title or URL).

## 5. Run 2 (`20261118-130825`, after the fixes above)

Same 40 questions, same labels. All 40 answered, all 30 answers judged.

| Metric | Baseline | Run 2 |
|---|---|---|
| intent / refusal correct | 1.000 / 1.000 | 1.000 / 1.000 |
| entity_correct | 0.955 (22) | **1.000** (22) |
| season_correct | 0.950 (20) | **1.000** (20) |
| numbers_backed_by_facts | 0.998 (30) | **1.000** (30) |
| facts_match_data, screen checks | 1.000 | 1.000 |
| faithfulness | 0.918 (21 judged) | 0.913 (30 judged) |
| answer_relevance | 0.976 (21) | 0.967 (30) |
| context_precision | 1.000 (7) | 0.667 (6) |
| Latency p50 / p95 | 30.4 s / 54.8 s | 28.0 s / 56.6 s |
| Input tokens per answer | 5,544 | 5,202 |
| Verifier rewrites | 27 | 24 |

**Reading it.** The code fixes did what they were for: every exact check is now 1.000 (name
resolution, seasons, no number words slipping through). Judged quality is flat, which is
expected: none of the fixes targeted the writer. The judge differs between runs, so judged
scores are indicative only: the baseline used the larger flash models (model not recorded per
record then); run 2 used `gemini-3.5-flash-lite` and `gemini-3.1-flash-lite`, because the larger
free models returned 503 (overloaded) all evening.

**What it found.**

| Finding | Kind | Status |
|---|---|---|
| Saka 2022-23: no 2022-23 article, so evidence came from other seasons, including a Martinelli analysis that mentions Saka; the writer attributed Martinelli's left-flank role to Saka, and the verifier removed 10 summary sentences with numbers, leaving mostly that paragraph (faithfulness, relevance and context precision all 0) | Retrieval + writer | Open — needs passage-level subject checks (only use chunks whose subject is the player) |
| Comparison sentences contradicting the computed leaders or mixing up metrics (cards, fouls drawn vs committed, availability) in c03–c06 | Writer error | Open — same as baseline; a claim check against `cmp.*.leader` facts would catch these |
| Screen summaries describing percentile groups loosely ("top decile" for 80th, wrong exceptions list) in r02, r07 | Writer error | Open |
| Osimhen: playing-style sentence goes beyond its cited passage | Writer hallucination | Open (claim check) |

The open items are all writer-side, and the numbers themselves are never wrong (they are
rendered by code); what goes wrong is the words around them. They are listed as future work.

## 6. Rules for comparing runs

Labels and targets are fixed before a run and not edited to fit results. A question that fails
with a provider or quota error is reported under `errors` and excluded from every quality mean;
a run with errors is marked incomplete and never replaces `latest.md`. Run `20261117-054534` is
incomplete (24 of 40 failed when the Groq and Gemini free quotas ran out) and is not a result. A change that touches
the pipeline is compared with the previous run on the same set; both results stay in
`eval/results/`.
