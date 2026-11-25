# 003 — Groq and Gemini behind one provider layer, no local LLM

**Status:** Accepted · 2026-10-15 · **Revised:** 2026-11-03 (Gemini added as a full provider)

**Context.**

- The original project used Groq `llama-3.1-8b-instant` for generation and grading, and a local
  Ollama `qwen2.5:1.5b` for query decomposition (REFRAG).
- Groq retired `llama-3.1-8b-instant` and `llama-3.3-70b-versatile` from the free and developer
  plans on 2026-08-16. Its model list also marks some models, such as `qwen/qwen3.8-27b`, as
  "preview", which can be discontinued at short notice.
- The Ollama client module was never committed. Its absence made the old app fail at startup.
- Local generation on a laptop was slow.
- Both Groq and Gemini offer free tiers. Relying on a single free provider makes the project
  fragile.

**Decision.**

- One provider layer: `tactiq.llm.get_model(role)` reads `config/app.yaml` and returns a
  LangChain chat model from `langchain-groq` or `langchain-google-genai`.
- Each role (router, writer, judge) has a default and an alternative provider.

| Role | Default | Alternative |
|---|---|---|
| Router | Groq `openai/gpt-oss-20b` | Gemini Flash-Lite class |
| Writer | Groq `openai/gpt-oss-120b` | Gemini Flash class |
| Offline eval judge | Gemini Flash class | Groq `qwen/qwen3.8-27b` (preview) |

- Every call uses structured output against a Pydantic schema, temperature 0, a timeout, and
  retries with backoff on 429 and 5xx. After the retries, it falls back to the alternative.
- A disk cache keyed by provider, model, prompt hash and schema serves repeated calls, which makes
  eval reruns free and deterministic.
- No local LLM. The local models are small scorers only (embeddings, reranker, claim check).

**Why.**

- Two providers survive a retirement or rate limit on either one.
- The judge comes from a different model family than the writer (Gemini vs GPT-OSS), which
  reduces self-preference bias.
- LangChain chat models give structured output and Langfuse tracing through the same callback
  as LangGraph, so there is no custom client to maintain.
- Exact Gemini model IDs are pinned in config, not here, because they change often.

**Constraints to design around.**

- Groq free plan, per model: about 8K tokens/min, 200K tokens/day, 1K requests/day. Reasoning
  tokens count toward these limits, so `reasoning_effort=low` is set for the router and writer.
- Gemini free-tier limits differ per model and are shown in AI Studio.
- Check both consoles before a large eval run.
