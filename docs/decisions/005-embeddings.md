# 005 — bge-small-en-v1.5 embeddings

**Status:** Accepted · 2026-10-15

**Context.** The original build used `all-MiniLM-L6-v2` with 2,000-character chunks. MiniLM reads
only about 256 word-piece tokens, so most of each chunk was silently cut off before embedding.

**Decision.**

- `BAAI/bge-small-en-v1.5` (384 dimensions, 512-token input) with ~250-token chunks plus a header.
- Queries use bge's retrieval instruction prefix.
- The model name and prefix are recorded in the manifest.

**Why.**

- It is in the same size and speed class as MiniLM, with stronger retrieval quality.
- The 512-token input fits the chunk plus its header.
- Everything is re-indexed in this rebuild anyway, so switching costs nothing.
