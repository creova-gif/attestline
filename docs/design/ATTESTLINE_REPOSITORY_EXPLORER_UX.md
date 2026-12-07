# Attestline — Repository Explorer UX Specification

**Status:** Design proposal — not implemented. Shipped today: the read-only `ContractsPane.tsx` list inside the single workspace screen (4 groups, citation `code` spans, no search/filter/nav). No dedicated Paper artboard exists; nearest references are the `L-0` API-surface region and technical components `8N-0`.
**Depends on:** `ATTESTLINE_DISCOVERY.md`, `ATTESTLINE_BRAND_GUIDELINES.md`, `ATTESTLINE_DESIGN_COMPLETION_MATRIX.md`, `ATTESTLINE_EVIDENCE_INSPECTOR_UX.md`, `docs/API_REFERENCE.md`
**Paper:** none dedicated — this doc is the spec of record for a missing screen (audit §4 gap).

---

## 1. Purpose

The explorer browses what `attestline index` extracted from a repository — the `RepoMap`: models (Pydantic, Zod, Prisma, GraphQL, SQL DDL, OpenAPI), routes (FastAPI, Next.js App Router), telemetry events (PostHog, Vercel Analytics, Langfuse, BigQuery), and ADRs. Its job is *trust in the index*: the user must always know what was indexed, what was skipped, and how fresh it is.

## 2. Anatomy

|| Region | Contents |
|---|---|---|
|| Context header | repo selector, branch, short commit SHA, "indexed at `<sha>` · `<relative time>`", Re-index button |
|| Facet sidebar | Models `n` · Routes `n` · Telemetry `n` · ADRs `n` · Flags `n` (proposed — not in `RepoMap` today) · Indexed files `n` |
|| Contract list | grouped rows: name, kind badge, `file:line` citation pill; expand → fields/routes/props inline |
|| Detail | selecting a row opens the Evidence Inspector card (`ATTESTLINE_EVIDENCE_INSPECTOR_UX.md`) |

**Search / filter / group:** free-text across names and paths; filter chips by contract kind and source framework; group-by toggle (kind [default] · directory). Framework filter needs a discriminator the API doesn't return (gap, §6).

**Source nav:** every citation pill offers "Open source" — file viewer at pinned commit, or editor/GitHub-blob deep link (open question, §8).

## 3. Index freshness

- Header is the freshness contract: `indexed at <commit>` + relative age, steel when HEAD ≠ indexed commit, with a "stale — re-index" banner.
- Server-side index cache is per-org (ADR-007/010); `GET /readyz` exposes `cached_repos` for warm/cold indication.
- Re-index action maps to `POST /v1/index` (fresh fetch) or `POST /v1/cache/clear` + re-index (admin-only; org keys get 403 → show lock + reason, never a dead button).

## 4. States

|| State | Rendering |
|---|---|---|
|| Not indexed | empty state: "Index a repository to see its models, routes, telemetry, and ADRs" (shipped copy) + Index CTA |
|| Indexing | synchronous `POST /v1/index` → spinner + "Indexing contracts…", `aria-busy`, no fake progress bar |
|| Indexed | counts strip + grouped lists (shipped pattern) |
|| Partial index | files that failed AST parse → "skipped" group with per-file reason + banner "Indexed `n` files · `m` skipped — results may undercount" (needs API field) |
|| Unsupported syntax | skipped rows show reason (e.g., "unrecognized decorator", "dynamic route builder") — evidence, not silence |
|| Stale | HEAD moved → steel treatment on the whole list + re-index CTA; individual citations unchanged (they're still true *of that commit*) |
|| Empty repo | "0 files indexed — check `repo_root`" |
|| Error | 404 repo missing, 422 bad payload → alert banner per `API_REFERENCE` error codes; 429 → retry-after countdown |
|| Permission-denied | 403 workspace-roots (ADR-010) → lock icon + "outside allowed roots"; admin-only actions hidden, not just disabled |

## 5. API → UI mapping

|| Endpoint / command | Surface element |
|---|---|---|
|| `POST /v1/index` → `RepoMap` | all groups, counts, `indexed_files` |
|| `GET /readyz` | cache warm indicator in header |
|| `POST /v1/cache/clear` | re-index flow (admin-only) |
|| `attestline flags` / `POST /v1/flags/audit` | Flags facet — proposed; flag extraction today is an audit output, not a `RepoMap` section |
|| `attestline telemetry-verify` / `POST /v1/telemetry/verify` | per-event verified/observed badge on telemetry rows (proposed) |
|| `attestline federate` | multi-repo selector + per-repo grouping (proposed; merged `RepoMap`) |
|| `GET /v1/whoami` | drives admin-vs-org affordances (hide cache-clear for org keys) |

## 6. Known gaps

|| Item | Designed | Missing |
|---|---|---|---|
|| Commit SHA / branch / timestamp | header spec'd | no git fields on `RepoMap` |
|| Partial-index reporting | skipped-files group spec'd | `indexed_files` lists successes only; needs `skipped_files[{path, reason}]` |
|| Framework discriminator | filter chips spec'd | `ModelContract` has `base_classes` but no `source_kind`; routes/telemetry similar |
|| Flags facet | facet spec'd | flags surface only via `flags` audit, not index output |
|| Source preview | deep-link spec'd | no file-content endpoint |
|| Federated view | repo selector spec'd | merged `RepoMap` exists CLI-side; no UI shape |

## 7. Accessibility (WCAG 2.2 AA)

- Facet sidebar is a `nav` landmark; contract list is a tree/grid with arrow-key roving tabindex; expanded rows use `aria-expanded`.
- Search input has visible `<label>` + `role="status"` result count announcement ("42 contracts, 6 skipped").
- Kind badges and skipped reasons are icon + text, never color alone; tabular figures for all counts.
- `prefers-reduced-motion`: list filtering and row expansion are instant; no scroll-linked animation.

## 8. Engineering dependencies & open questions

**Needs from engineering:** `git_sha`/`indexed_at` on `RepoMap`; `skipped_files` with parse-failure reasons; `source_kind` discriminator per contract; a read-only source endpoint for previews (or confirmation that deep links suffice).
**Open:** source nav target — in-app viewer, `vscode://` link, or GitHub blob URL at pinned commit? Is the explorer a standalone route or the evidence pane's group-by mode? How are federated repos presented — merged namespace or per-repo tabs?
