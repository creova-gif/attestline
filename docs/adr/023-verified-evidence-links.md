# ADR-023: Verified Evidence Links

## Status

Accepted — M42.

## Context

M41 gave artifacts typed `EvidenceLink`s with a `verified_at` field, but
nothing populated it — a link was stored trust on write. The directive's
core differentiator ("explicitly distinguish verified implementation from
inferred or missing evidence; never generate fabricated file references")
requires the stamp to mean something: a `contract` ref must resolve against
the real repo index, a `telemetry` ref must name an indexed event, an
`artifact` ref must name an artifact that actually exists in the same org.

Without verification, `verified_at` is a vanity field and the traceability
moat is prose.

## Decision

`verify_evidence_link(store, org_id, link, *, repo_map, repo_root)` in
`src/attestline/artifacts.py` is the single verification authority, shared by
the API and CLI:

- **`artifact`** refs verify store-side — the target must exist in the
  *same* org (cross-tenant refs fail closed, no repo needed).
- **`contract`** refs are `path[:line]` — the file must appear in
  `repo_map.indexed_files`; when a line is given it must be within the
  file's real length on disk under `repo_root`. Bare paths verify on
  indexed membership alone.
- **`telemetry`** refs must match an indexed `TelemetryContract.event_name`.
- **`external`** refs are unverifiable by construction — requesting
  verification raises, never fabricates a stamp.

Verification is **opt-in per link** (`verify` on the request / `--verify`
on the CLI): unverified links remain storable and stay visibly
`verified_at: null` — inferred edges are first-class, they just can't
impersonate verified ones. A failed verification **stores nothing** —
the link is rejected 422/exit-2, not persisted with a null stamp.

The API resolves `repo_root` through `_resolve_allowed_repo_root` (the
org workspace-root boundary applies — an org key can only verify against
its allowed root) and indexes through the shared `RepoIndexCache` scoped
to the org. The CLI indexes `repo_root` directly via `index_repository`.

`verified_at` is stamp-on-write, not re-validated continuously — a link
asserts "this ref resolved at this instant." Re-verification (re-check
all links of an artifact, mark stale ones) is follow-on work once the
artifact graph has consumers that need freshness guarantees.

## Consequences

- `EvidenceLink` remains frozen; verified links are built with the stamp
  at construction (`model_copy` on the CLI path).
- `ArtifactLinkRequest` gains `verify` + `repo_root`; `repo_root` is
  required only for `contract`/`telemetry` kinds and only when verifying.
- The verifier lives next to the store (not the API layer) so the CLI,
  API, and future MCP/batch paths share one semantics.
