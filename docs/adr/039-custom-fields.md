# ADR-039: Custom Fields on Artifacts

## Status

Accepted — M58.

## Context

P5 lists custom fields alongside multiplayer and deeper integrations as
post-PMF scope. Of the three, custom fields is the only one that is
purely additive, fully deterministic, and needs no external service or
business decision — and it is the piece PM tools (Linear, Jira, Height)
treat as table stakes for a "workspace," not a "document store."
`Artifact.attrs` was already free-form JSON; what was missing was a
*typed, declarative contract* over it.

## Decision

`src/attestline/fields.py` adds field definitions scoped to
`(org_id, product, key)`:

- **Types**: `string`, `number` (bool explicitly rejected — it is an
  int subclass), `boolean`, `select` (requires ≥1 unique option).
- **Keys** must match `^[a-z][a-z0-9_]{0,63}$`.
- **Product scoping**: `product=""` is the org-wide default;
  `effective_fields` merges product-specific defs over org-wide ones by
  key, so a product can tighten or extend the org contract.

Definitions persist on all three `ArtifactStore` backends — file JSON
(`fields` array), SQLite (`artifact_fields` table), Postgres
(`artifact_fields` table in `_SCHEMA`) — behind three protocol methods:
`list_field_defs`, `upsert_field_def`, `delete_field_def`.

Validation runs inside `create_artifact`/`update_artifact` on every
backend via `_validate_attrs_for_product`:

- Only *declared* keys are checked; undeclared attrs pass through —
  custom fields constrain the keys they name, they do not wall off the
  attrs dict.
- `required` fields are enforced on **create** (`enforce_required`),
  not on update — an update may legitimately rewrite attrs wholesale.
- Violations raise `FieldDefinitionError` (a `ValueError`, distinct
  from `ArtifactStoreError`): API surfaces it as **422**, the CLI exits
  2 with the message — a client error, never a 500.

API surface: `GET /v1/fields` (any org credential), `PUT /v1/fields/{key}`
and `DELETE /v1/fields/{key}` (`product`/`org_id` query params) gated by
`_require_org_admin` — definitions change what every subsequent write
must satisfy, so they are org-admin operations like key issuance.
CLI: `attestline artifacts field-list|field-set|field-delete` reusing the
artifact store resolution (`--store`/`--backend`/`--org-id`).

## Consequences

- Attrs remain schemaless for keys nobody declared — additive, zero
  migration for existing artifacts.
- Required-field enforcement is create-time only; an org that needs
  stricter update semantics can tighten later without a schema change.
- Field defs are validated at write time but *not* retroactively —
  existing artifacts with now-invalid attrs keep their data; validation
  applies to new writes. (Deliberate: rewriting history silently would
  violate the evidence-native posture.)
- Multiplayer presence/comments and non-GitHub integrations remain
  genuinely post-PMF.
