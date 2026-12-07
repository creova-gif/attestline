# ADR-041: Federation endpoint + UI screen

## Status

Accepted — M60.

## Context

The federation engine shipped in M14 (`merge_repo_maps`,
`index_federated_repos`, `attestline federate`) but had no `/v1` route
and no workspace screen — journey 12 in `ATTESTLINE_USER_JOURNEYS.md`
was marked MISSING. This is the same engine-exists/UI-gap shape as
M59's citation repair.

## Decision

- `POST /v1/federate` accepts `repos` (`alias → repo_root`, 1–16
  entries) plus optional `prd_markdown`/`prd_path`. Aliases are
  validated against `[A-Za-z0-9][A-Za-z0-9_-]{0,63}` because they
  become citation path prefixes — a hostile alias could otherwise
  inject `../` into merged `file_path`s and poison downstream
  citation verification.
- Every repo root passes `_resolve_allowed_repo_root` (workspace
  boundary + per-org `workspace_roots`) before indexing; **one**
  out-of-scope root rejects the whole request with 403 rather than
  silently dropping a tenant's repo from the merged map.
- Maps come from the shared `RepoIndexCache` (`scope=org_id`), are
  merged via `merge_repo_maps`, and the merge is audit-logged
  (`repos_federated` with alias list + contract counts). When
  `prd_markdown` is present the federated map is drift-audited and
  the `DriftReport` rides along in `FederateResponse`.
- UI: `FederationView` under the Verify-adjacent nav (after
  Telemetry). `alias=path` lines parse client-side; results show
  contract counts, per-repo breakdown grouped by alias prefix, and
  the drift verdict when a spec was supplied. An empty spec buffer
  sends `prd_markdown: null` so no audit runs.

## Consequences

- Federation is compute-on-read: no persisted merged map to go
  stale; each call re-indexes through the cache.
- Alias collision is honest duplication, not an error — two aliases
  on one repo yields both prefixes (covered by test).
- Per-item repair granularity remains out of scope, same as M59.
