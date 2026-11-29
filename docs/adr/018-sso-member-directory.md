# ADR-018: SSO member directory — sign-ins upsert an org member record

- **Status:** Accepted
- **Owner:** Justin Mafie

## Context
ADR-017 made SSO sessions fully stateless: a `pms_` token is HMAC-signed
claims, minted and forgotten. That keeps sign-in simple but leaves org
admins blind — `GET /v1/orgs/{id}` lists API keys, while GitHub sign-ins
leave no record. The designed members surface (`5E2-0`) needs a real
member directory; rendering only `pmk_` keys there would mislabel the
people who actually signed in.

## Decision
Each successful sign-in **upserts a member record** on the org:
`OrgSSOMember {subject, first_seen_at, last_seen_at, sign_in_count}`
stored as `Org.sso_members` (file backend) and a new `sso_members` SQLite
table keyed `(org_id, subject)`. Both mint sites (`/callback` single-org
and `/select`) call `OrgStore.record_sso_sign_in(org_id, login)`.

- The directory is **bookkeeping, not a session mechanism** — sessions
  remain stateless `pms_` tokens; nothing here enables revocation. A
  member record answers "who has signed in", not "who may sign in" (that
  stays `github_orgs` + GitHub membership).
- Recording failure cannot break sign-in: the endpoint catches
  `OrgRegistryError` and emits `sso_member_record_failed` — the minted
  session is still delivered.
- `sso_members` rides the existing `OrgView` projection, so
  `GET /v1/orgs/{id}` and `/v1/orgs/me` expose it — member-visible like
  the key list (GitHub logins are not secrets; the same `subject` already
  appears in `whoami` and `sso_session_minted` audit events).
- Old stores deserialize with an empty directory; the SQLite table is
  `CREATE TABLE IF NOT EXISTS` — no `ALTER` migration needed. Backend
  migration (`orgs migrate`) carries member records with everything else.

## Consequences
Org admins gain a member list (UI Members section, `sso-member(s)` count
in `orgs list`) without a new endpoint. Removing a member is deliberately
absent — members self-expire by session TTL and re-join via GitHub
membership; a revocation surface would be a separate decision.
