# Architecture — Attestline

Attestline verifies claims about a product against its codebase and returns
verdicts cited to `file:line`. It is a local-first, single-binary Python
service with an optional multi-tenant API layer and a Next.js workspace.

## Component map

```
┌─────────────────────────────────────────────────────────────────┐
│ Surfaces                                                        │
│  attestline CLI (src/attestline/cli.py)                         │
│  attestline serve → FastAPI (api/server.py, ~40 /v1 families)   │
│  MCP server (src/attestline/mcp_server.py) — agent tool access  │
│  Workspace UI (ui/, Next.js → static export or Vercel)          │
│  GitHub App webhooks (github_app.py) — PR drift automation      │
└──────────────┬──────────────────────────────────────────────────┘
               │
┌──────────────▼──────────────────────────────────────────────────┐
│ Core engine (src/attestline/, framework-free)                    │
│  indexer.py / _multistack_indexer.py — repo → symbol/contract   │
│    index (models, routes, ADRs, spec bullets)                   │
│  verification.py — claim ↔ code matching, verdicts + citations  │
│  semantic_drift.py — hybrid IDF + optional embedding retrieval  │
│  drift.py, scoring.py, readiness.py — verdict rollup            │
│  schedule.py, risk.py, roadmap.py — PM surfaces                 │
│  comms.py — Slack/Notion webhook ingestion (HMAC + opt-in)      │
│  tickets.py, handoff.py, execution_graph.py — agent workflows   │
└──────────────┬──────────────────────────────────────────────────┘
               │
┌──────────────▼──────────────────────────────────────────────────┐
│ State layer                                                     │
│  tenancy.py — org registry: file JSON | sqlite WAL | postgres   │
│  artifacts.py / pg_artifacts.py — run artifacts + fields + links│
│  audit_log.py — append-only mutation trail                      │
│  run_history.py / bench_history.py — eval + benchmark ledger    │
└─────────────────────────────────────────────────────────────────┘
```

## Boundaries and trust model

- **Deterministic core**: matching, scoring, scheduling and citation are
  pure Python — no LLM in the verification path. LLM use is confined to
  opt-in enrichment (`llm.py`, `embeddings.py`) and degrades to keyword
  retrieval on outage.
- **Local-first**: CLI and engine run entirely on the workspace filesystem;
  nothing leaves the machine unless the API server or an opt-in connector
  is used.
- **Tenancy**: when `ATTESTLINE_ORG_STORE` is configured, `alk_` org keys
  scope every artifact and cache; admin/member roles gate mutations.
  See `docs/THREAT_MODEL.md`.
- **Webhooks**: Slack/Notion/GitHub envelopes are HMAC-verified, timestamp
  replay-windowed, and comms ingestion is gated behind org opt-in.

## Module inventory

`src/attestline/` holds 58 modules grouped as: ingestion (`ingest`, `prd`,
`comms`, `ingest` variants), analysis (`indexer`, `verification`,
`semantic_drift`, `drift`, `scoring`, `fields`, `risk`), planning
(`schedule`, `roadmap`, `decisions`, `checklists`, `playbooks`), delivery
(`publisher`, `release_notes`, `sarif`, `federation`), platform
(`tenancy`, `artifacts`, `pg_*`, `audit_log`, `billing`, `sso`,
`feature_flags`, `telemetry_*`, `plugin_validator`), and eval
(`eval_runner`, `eval_dataset`, `benchmarks`, `agent_bench`,
`experiments`, `bench_history`, `demo`).

## UI ↔ API contract

`ui/` is a Next.js App Router app. In production it can run two ways:

1. **Static export** (`STATIC_EXPORT=1`, `basePath=/attestline`) → GitHub
   Pages marketing/docs surface; `app/api` is stashed during export.
2. **Server mode** (Vercel) with `app/api` proxy routes forwarding to the
   FastAPI service, authorized by per-user org keys stored server-side.

Canonical origin is `ui/lib/site.ts` (`NEXT_PUBLIC_SITE_URL` override).

## Why this shape

The verification core must be reproducible — same repo, same verdicts — so
it is deterministic and dependency-light. Multi-tenancy, billing and
federation live at the API edge where they can evolve without touching the
proof path. See `docs/adr/` for the decision history (ADR-013 tokens,
ADR-042 disconnect, ADR-043 billing).
