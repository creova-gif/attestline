# ADR-020: Embedding-based evidence retrieval for semantic audit

- **Status:** Accepted
- **Owner:** Justin Mafie

## Context
The semantic drift audit (M31) ranks evidence files by IDF-weighted claim-token
overlap (M38's predecessor shipped in #82). Lexical scoring has a structural
blind spot: a claim saying "session timeout" cannot surface a file implementing
it as "idle expiry" — zero shared tokens means zero score, regardless of how
relevant the file is. This is the accuracy ceiling the audit's verdicts inherit.

A dependency-free embeddings path was preferred over `sentence-transformers`
(torch, ~2GB) or a vendor SDK — Attestline's core promise is a dep-free CLI.

## Decision
`src/attestline/embeddings.py` provides an `Embedder` protocol and
`OpenAICompatibleEmbedder` calling `POST {base}/embeddings` via urllib — works
against OpenAI, Azure, Ollama, and vLLM with no new dependencies. Enabled by
`ATTESTLINE_EMBED_KEY`; optional `ATTESTLINE_EMBED_BASE` (default
`https://api.openai.com/v1`) and `ATTESTLINE_EMBED_MODEL` (default
`text-embedding-3-small`).

- `_collect_evidence` blends scores: `IDF + path + contract + EMBED_FILE_WEIGHT·cos`.
- Files with zero token hits but `cos ≥ 0.20` rank in — the vocabulary-mismatch
  fix. Their evidence window is picked by argmax cosine over strided windows,
  embedded lazily (top candidates only).
- `EmbedUnavailableError` degrades per claim to keyword scoring — the audit
  never hard-fails on an embeddings outage, matching the LLM-offline posture.
- Cost is bounded: ⌈files/64⌉ + claims calls per audit; file texts truncate
  at 6000 chars.

## Consequences
Unset env = byte-identical behavior. The keyword scorer remains the default and
the fallback, so offline/deterministic operation is preserved. A hosted control
plane can later move vectors into pgvector (M36 backend) for incremental index
updates; per-audit re-embedding is intentionally the v1 trade.
