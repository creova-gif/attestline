# ADR-012: Org-Registry Backend Migration

## Status

Accepted — 2026-12-01

## Context

ADR-011 added a SQLite org-registry backend behind `ATTESTLINE_ORG_BACKEND`,
but switching backends initially required re-creating every org and re-issuing
every `pmk_` key. Plaintext keys are shown once and only SHA-256 hashes persist,
so a backend switch forced a full tenant key rotation — an unacceptable
operational hazard for a documented upgrade path.

## Decision

`migrate_registry(source, dest)` plus `attestline orgs migrate
--to file|sqlite --to-store PATH` copies every `Org` — including key hashes,
labels, revocation flags, `last_used_at`, and workspace roots — between
backends via a new `import_org` method on the `OrgStore` protocol. Existing
plaintext keys keep resolving on the destination because resolution compares
hashes, not plaintext.

Two deliberate constraints:

- **The destination must be empty.** Importing into a populated store is
  refused rather than merged — a merge would silently conflate two registries
  and make "which orgs exist" ambiguous to operators.
- **Per-org commits.** Each `import_org` commits independently (a single
  transaction in the SQLite backend), so a mid-copy failure leaves the
  destination partially populated. This is documented: operators re-run against
  a fresh store rather than expecting automatic rollback, which would require
  snapshotting the destination and adds complexity for a rare one-time
  operation.

The source is read through the normal `--store`/`--backend` configuration, so
the migration must run **before** `ATTESTLINE_ORG_STORE`/`ATTESTLINE_ORG_BACKEND`
are switched — DEPLOYMENT.md shows the explicit `--store` form.

The copy is audit-logged as `org_store_migrated` with org and key counts.

## Consequences

- Backend adoption is non-destructive: no key rotation, no tenant-visible
  change.
- Migration is a one-shot offline operation — it is not a synchronization
  mechanism. Organizations created on the source after migrating are not
  copied.
- The empty-destination rule means a failed or interrupted migration requires
  deleting the partial destination store and re-running — predictable, but
  manual.
