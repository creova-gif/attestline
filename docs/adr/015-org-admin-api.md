# ADR-015: Admin-gated org management API (/v1/orgs*)

- **Status:** Accepted
- **Owner:** Justin Mafie

## Context
Org administration existed only as CLI surface (`attestline orgs`) — required
shell access to the host and, because lifecycle events emit in the CLI
process, never reached the server's persisted audit store (caveat documented
in ADR-014). The hosted multi-tenant direction needs org administration as an
API surface: the API Access product screen (design `64T-0`) requires listing
keys, issuing, revoking, and managing workspace roots without host access.

## Decision
Six endpoints, all reading/writing the existing `OrgStore` (file or sqlite
backend — no new storage primitives):

- `GET /v1/orgs` — admin: list orgs
- `POST /v1/orgs` — admin: create org; returns the org **and the plaintext
  initial key exactly once**
- `GET /v1/orgs/me` — org key: safe self-view of own org (keys metadata,
  roots); admin/open callers get 404 (they have no org context)
- `POST /v1/orgs/{org_id}/keys` — admin: issue key (plaintext once)
- `POST /v1/orgs/{org_id}/keys/{key_id}/revoke` — admin: revoke; the key id
  is verified against the path org first (cross-org key ids 404)
- `PUT /v1/orgs/{org_id}/roots` — admin: replace workspace roots (diff →
  add/remove one at a time through the registry so every change emits its
  lifecycle audit event)

**Safe projections:** `OrgView`/`OrgApiKeyView` expose key ids, labels,
timestamps, revocation state, and last-used — never `key_hash` or plaintext.
Plaintext appears only in `OrgCreateResponse`/`OrgKeyIssueResponse` at
issue time (stored hashed, same as the CLI).

**Admin-gated mutations:** all writes require `_require_admin`. An org key is
itself an org credential — allowing it to mint or revoke keys would let a
leaked key mint persistence keys (privilege self-perpetuation). Org keys get
read-only `/v1/orgs/me`.

**Audit closure:** because mutations now run in-server, `org_created`,
`org_key_issued`, `org_key_revoked`, and `org_roots_updated` emit through the
`attestline.audit` handler funnel into the audit store — closing the
cross-process caveat from ADR-014 for API-driven administration.

## Alternatives Considered
- **Org-key self-service key management** (design shows an org admin managing
  own keys): deferred — requires a role model distinguishing org admins from
  ordinary key holders, which does not exist yet. Read-only self-view ships
  now; self-service issue/revoke lands with the roles work.
- **`PATCH`-style root add/remove endpoints:** a single `PUT` with the full
  desired set is idempotent, simpler to audit (each delta emits its own
  registry lifecycle event), and matches how an admin thinks about the grant
  list.

## Consequences & Failure Modes
- Admin token compromise now carries org-mutation power — it already carried
  repo-index and cache powers; the audit store makes those visible.
- `issue_key` returns plaintext over the wire: requires TLS in real
  deployments (same constraint as every bearer-token API).
- Revoking the last key of an org leaves the org reachable but
  unauthenticatable — matches CLI semantics; org deletion is still CLI-only.
