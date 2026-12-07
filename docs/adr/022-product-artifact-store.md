# ADR-022: Org-Scoped Product Artifact Store

## Status

Accepted — M41.

## Context

The CREOVA directive expands Attestline from a verification engine into an
evidence-native PM workspace. The audit (`docs/product/CURRENT_STATE_AUDIT.md`)
found the load-bearing gap: **orgs persist, but nothing a PM produces is a
durable org-owned entity** — specs, findings and releases are computed
per-request and vanish. Feedback→requirement→release traceability requires a
persistent artifact layer before any of the PM modules can exist.

The differentiating requirement: artifacts must carry *typed evidence links* —
references to other artifacts, verified code contracts (`file:line`), telemetry
events, or external sources — so the traceability chain is structural, not
prose. JPD "insights," Canny votes and Dovetail themes all end at the
requirement boundary; our links keep the chain alive into implementation.

## Decision

`src/attestline/artifacts.py` defines:

- **`Artifact`** — `artifact_id` (`KIND-hex`, e.g. `REQ-9f3a2b`), `org_id`,
  `kind` (source | insight | opportunity | requirement | roadmap_item |
  experiment | release | decision), `title`, `body`, `product` (workspace
  slug), `attrs` (kind-specific payload — scoring fields, AC lists, external
  ids), `links`, timestamps, `created_by`.
- **`EvidenceLink`** — `{kind: artifact|contract|telemetry|external, ref,
  note, verified_at?}`. `verified_at` stamps links confirmed against their
  target; unverified links stay visible but distinguishable — the "explicitly
  distinguish verified from inferred" requirement made a schema field.
- **`ArtifactStore` protocol** — every method takes `org_id`: tenant isolation
  is enforced at the store boundary, so no API/CLI path can read across orgs.
- **Three backends** mirroring the org-registry ladder: `FileArtifactStore`
  (JSON, mtime-stamp reload + save-failure rollback — the fixes CodeRabbit
  forced into `OrgRegistry` are the baseline here), `SQLiteArtifactStore`
  (WAL, `BEGIN IMMEDIATE`, links in a child table with `ON DELETE CASCADE`),
  `PostgresArtifactStore` (`pg_artifacts.py`, same DSN family — shares the
  org store's database in sibling tables).
- **Selection**: `ATTESTLINE_ARTIFACT_BACKEND` → falls back to
  `ATTESTLINE_ORG_BACKEND` → `file`. Enabled whenever the org registry is
  configured or the store env is set — artifacts ride the tenancy floor.
- **API** (`/v1/artifacts*`): CRUD + link/unlink, org-key and `pms_` session
  bound to their own org (requested `org_id` ignored — no cross-tenant
  escape), deployment admin targets any org via body/query `org_id` or the
  `default` org. All mutations audit (`artifact_created/updated/deleted/
  linked/unlinked`); all traffic rides existing metering/quota.
- **CLI**: `attestline artifacts create|list|show|update|link|unlink|delete`
  with `--store/--backend` matching `orgs` conventions.

## Traceability mapping (directive chain)

```
customer problem → Source(+Insight) → Opportunity → Requirement
  (+contract links = implementation, +telemetry = outcome)
  → Release artifact binds shipped Requirement set
```

Engineering-task linkage lands with the Keelway handoff (P3) as an
`external`/`artifact` link carrying the gateway's tape receipt ref.

## Consequences

- The entity model is deliberately one table — kind-specific shape lives in
  `attrs` (JSON), which keeps the schema stable while modules grow;
  structured fields (prioritization scores, AC lists) get columns later only
  if they prove hot.
- Links store `ref` strings, not foreign references — a contract link must
  not go stale when a file moves; verification (re-resolving refs) is a
  separate concern layered on read paths later.
- Postgres and org tables can coexist in one DSN — `artifacts`/
  `artifact_links` names are namespaced and unclaimed.
- Not built yet (documented non-goals): cross-org artifact search,
  link-target verification at write time, artifact versioning/branching.
