# ADR-016: Roles on org API keys (admin / member)

- **Status:** Accepted
- **Owner:** Justin Mafie

## Context
ADR-015 shipped org administration as an API gated entirely behind the
deployment-admin token: an org key — even one belonging to the people who run
that org — could not issue, revoke, or manage its own org's keys or workspace
roots. The ADR explicitly deferred "org-key self-service key management" to a
role model, and the designed members/security screens assume org admins can
act within their own tenancy without holding the deployment token.

## Decision
`OrgApiKey` gains `role: Literal["admin", "member"]`, defaulting to `member`
so every pre-existing store (JSON file and SQLite) loads unmodified.

- **Bootstrap:** `create_org` issues the org's initial key with `role=admin`,
  so a new org is self-administrable from its first credential.
- **Issuance:** `issue_key(org_id, label, role)` accepts a role; the API
  request model `OrgKeyIssueRequest` exposes it, and the CLI gains
  `attestline orgs issue-key --role {admin,member}`.
- **Gating:** `_require_org_admin(org_id)` authorizes a caller when it is the
  deployment-admin token **or** an org key with `role=admin` bound to that
  `org_id`. `POST /v1/orgs/{id}/keys` and `POST .../keys/{key_id}/revoke`
  use this gate. `PUT .../roots` stays `_require_admin`: workspace roots are
  the tenant authorization boundary, and letting an org-admin key rewrite it
  would let a tenant self-grant another tenant's repositories on a shared
  deployment. Deployment-level endpoints (`GET/POST /v1/orgs`) remain
  deployment-admin only.
- **whoami** reports the presented key's `role` so the UI can split
  deployment-admin, org-admin, and member surfaces.
- **SQLite:** `org_keys` gains `role TEXT NOT NULL DEFAULT 'member'`; stores
  created before this change are migrated with a guarded `ALTER TABLE` on
  open (same pattern as ADR-010's roots migration).

## Alternatives Considered
- **Full RBAC (permissions matrix, custom roles):** the design only needs two
  capabilities — "manage this org" vs "read this org". A literal two-value
  role keeps the store schema and gate trivially auditable; a permission
  table can be introduced later without changing the on-disk shape (roles can
  become a lookup key).
- **Keep deployment-admin-only mutations:** pushes every org's day-two key
  operations back onto the host operator and keeps the self-service UI dead.

## Consequences & Failure Modes
- An org-admin key can mint additional admin keys for its own org — expected
  delegation, bounded to that org only. Revocation of the last admin key
  locks the org out of self-service until the deployment admin intervenes
  (acceptable: the deployment token is the recovery path).
- Self-service deliberately excludes workspace-root changes: org admins
  delegate *credentials within* a tenancy, the deployment admin alone sets
  *what the tenancy can reach*. A future "grant ceiling" (deployment-admin-
  approved paths an org admin may activate) could relax this without
  weakening the boundary.
- Pre-role SQLite rows read back as `member` — previously all org keys were
  read-only-equivalent, so this preserves the effective access level.
- The `attestline.audit` lifecycle events (`org_key_issued`, `org_key_revoked`,
  `org_roots_updated`) now record which actor performed them via the existing
  `org_id`/`request_id` attribution — no new audit surface needed.
