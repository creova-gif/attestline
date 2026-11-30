# ADR-024: Artifact Graph UI — Verified vs Inferred Evidence Pills

## Status

Accepted — M43.

## Context

M41/M42 gave the artifact store an API and CLI, but the web workspace — the
surface the directive says must be independently usable — had no access to
org artifacts. The Paper design's flagship screens hinge on evidence being
visible *inline* ("every claim carries its proof"), which only works if the
UI renders verification state as a first-class visual property rather than
a metadata footnote.

## Decision

`ArtifactsView` (a `Workspace`-section nav view) renders the org's artifact
graph:

- **Kind filter chips** across the eight artifact kinds with live counts;
  filtering is client-side on one fetch — the graph is small and the chips
  must stay interactive.
- **Verified vs inferred pills** on every evidence link — `verified` (green)
  when `verified_at` is stamped, `inferred` otherwise. This is the
  directive's "explicitly distinguish" requirement made a visual primitive,
  matching the `chip.v`/`chip.u` treatment drift statuses already use.
- **Inline link forms** — kind, ref, note, and a `Verify` checkbox that
  surfaces a repo-root field only when the kind needs one
  (`contract`/`telemetry`); defaults to the workspace repo root. Failed
  verification surfaces the API's 422 detail — nothing is stored silently.
- **Proxy `DELETE`** — the `[...path]` route previously forwarded
  GET/POST/PUT only; artifact unlink/delete required adding `DELETE`
  (forwarded verbatim, same auth precedence).

## Consequences

- Artifact cards reuse `.req` with a new `.selected` state (accent border)
  rather than abusing `.blocking`/`.drift` semantic colors.
- The view degrades explicitly: store-unconfigured (404) and
  unauthenticated (401) render guidance, not an empty list masquerading as
  an empty org.
