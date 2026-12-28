# System Design — Attestline

Design rationale for the architecture in `docs/ARCHITECTURE.md`. Each
section states the decision, the alternatives weighed, and the trade-offs.

## Determinism boundary

**Decision:** the verdict path (index → match → score → cite) is pure,
deterministic Python. Embeddings and LLM summarization are opt-in
enrichment layered *around* the deterministic result, never inside it.

**Alternatives:** LLM-first verification (rejected — non-reproducible
verdicts destroy the product's claim to evidence); hybrid with LLM veto
(rejected — same problem, subtler).

**Consequence:** every verdict is recomputable offline, which is what makes
the benchmark harness and the pinned eval dataset meaningful. Enrichment
outages degrade gracefully (`ATTESTLINE_EMBED_*` down → IDF keyword
retrieval per claim).

## Local-first storage, graduated tenancy

**Decision:** three org-registry backends behind one interface:
`file` (JSON, single-writer) → `sqlite` (WAL, multi-process) → `postgres`
(multi-replica, `SELECT … FOR UPDATE` per-org serialization). Same shape
for artifacts: file store → `artifacts.py` sqlite → `pg_artifacts.py`.

**Alternatives:** postgres-only (rejected — forces infra on a solo user
running the CLI locally); file-only (rejected — blocks multi-replica
deployments).

**Consequence:** a laptop install and a multi-replica deployment share one
code path. Migration is a supported two-step (`attestline orgs migrate`).
`WEB_CONCURRENCY` must stay `1` on the file backend — enforced, not
documented-only (`run_server` refuses otherwise).

## Consistency model

- Org store: last-writer-wins per org record; mutations serialized (process
  lock on file, WAL on sqlite, row lock on postgres).
- Artifacts: append-oriented — runs, verdicts, and events are immutable
  once written; links/fields tables derive views, never mutate history.
- Audit log: append-only; every mutating endpoint writes an entry.
- Workspace index cache: org-scoped, rebuildable — treated as ephemeral.

## Scaling envelope

Honest limits (not aspirations):
- Single FastAPI process is the design point for the file/sqlite tier.
- Postgres tier supports multi-replica API; rate limiting and webhook dedup
  remain per-process (documented in `DEPLOYMENT.md`) — a shared limiter
  (Redis) is a known future addition, deliberately not built now.
- Indexing is O(repo size) CPU work; large monorepos run it out-of-band
  via CLI rather than the request path.

## Failure handling

- External services (GitHub, Linear, Jira, Stripe, embeddings): timeouts +
  explicit error surfaces; publish endpoints report per-target status.
- Webhook ingestion: signature failure → reject; replayed timestamp →
  reject; unparseable event → stored as ignored, never crashes the path.
- Missing stores: every view degrades to an explicit "store not configured"
  state — no silent fakes.

## Security posture (summary — see `docs/THREAT_MODEL.md`)

- `alk_` keys are stored hashed; shown once at creation.
- Per-org rate buckets; IP-throttled `/v1/signup`.
- Secrets only via env; never logged; `.env` git-ignored.
- CORS off unless `ATTESTLINE_CORS_ORIGINS` set; `X-Forwarded-For` trusted
  only with `ATTESTLINE_TRUST_PROXY`.

## Evolution seams

Where the design intentionally bends without breaking:
- New artifact kinds: additive rows, no schema migration.
- New eval case kinds: dispatch table in `eval_dataset.py` (7 kinds today).
- New connectors: `telemetry_connectors.py` / `ingest.py` boundary.
- Vercel↔Pages hosting: `NEXT_PUBLIC_SITE_URL` + `STATIC_EXPORT` switch.
