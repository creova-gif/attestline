# ADR-040: Citation repair endpoint + UI flow

## Status

Accepted — M59.

## Context

`ATTESTLINE_EVIDENCE_INSPECTOR_UX.md` §4 specs the citation-repair flow as
the design audit's top coverage gap: original → proposed correction →
evidence inspection → user approval, and never silently modify specs.
The engine existed CLI-side (`attestline fix-prd`, `fix_prd_markdown`,
`FixPrdResult` with `applied: false` by default) but had no `/v1` route
and no screen — the API→UI mapping table listed both as missing.

## Decision

- `POST /v1/fix-prd` accepts `prd_markdown`, `repo_root`, `prd_path`,
  and `apply` (default `false`). It resolves `repo_root` through the
  same `_resolve_allowed_repo_root` tenancy boundary as every other
  repo-touching endpoint, indexes via the shared cache, and runs
  `fix_prd_markdown`. Dry-run returns the `FixPrdResult` untouched.
- `apply: true` writes `updated_markdown` to `repo_root / prd_path`
  only when the resolved target stays inside the repo root
  (`is_relative_to`, directories rejected) — 422 on traversal. The
  write is audit-logged (`prd_repaired` with fix counts). No-change
  applies return `applied: true` without writing.
- UI: `RepairView` under the Verify nav section. "Check for repairs"
  is always a dry-run; proposed changes render as per-line
`-`/`+` pairs (the engine rewrites lines in place, so line counts
  match and index-pairing is exact), capped at 50 shown with the full
  proposal in a `<details>` block. "Apply N repair(s)" sends
  `apply: true`, then syncs the workspace spec buffer via `onApplied`
  and tells the user repairs earn the verified tick only after a
  fresh audit.

## Consequences

- The repair flow is honest about engine granularity: proposals are
  whole-document, apply is all-or-nothing — the spec's per-item
  Accept/Reject remains a documented gap, not silently faked.
- Apply writes the *server-side* spec file, which may differ from the
  browser buffer's origin; the UI states this explicitly.
- `FixPrdResult.applied` stays `false` until a real write happens —
  the hard rule against silent spec modification holds end-to-end.
