# ADR-021: Per-org usage metering and monthly request quota

- **Status:** Accepted
- **Owner:** Justin Mafie

## Context
The tenancy ladder (M23–M36) gives every deployment orgs, keys with roles,
SSO sessions, and three registry backends — but nothing *counts* tenant
traffic. The billing/accounts layer on the roadmap needs a usage floor:
a per-org, per-period counter persisted where the org already lives, and an
enforcement hook on the credential-resolution path every request crosses.

Two design pressures shaped this: (1) metering must ride the existing
`resolve_key` call — a separate metering RPC per request would double store
writes on the hot path; (2) `pms_` SSO sessions never touch `resolve_key`,
so they would silently bypass both counting and enforcement.

## Decision
`Org` gains `usage_period` (`YYYY-MM`, UTC), `usage_count`, and
`monthly_request_quota` (`0` = unlimited), persisted on all three backends —
file fields, SQLite columns, Postgres columns, each with transparent
`ALTER TABLE ... ADD COLUMN` migration for pre-existing stores.

- `resolve_key` already stamps `last_used_at` inside its lock/transaction;
  metering piggybacks on that same write — one extra `CASE` expression on
  SQL backends (`UPDATE orgs SET usage_period=?, usage_count = CASE WHEN
  usage_period != ? THEN 1 ELSE usage_count + 1 END`), `model_copy` on file.
- `OrgStore.record_metered_request(org_id)` meters session-authenticated
  requests (the same counter, minus the key stamp); `_require_auth` calls it
  for verified `pms_` sessions — sessions enforce *and* count, no bypass.
- `_enforce_quota_for_org` runs inside `_require_auth` after credential
  resolution on the *assigned* slot (`resolve_key_metered` /
  `record_metered_request` return the count this request's own increment
  took — `UPDATE ... RETURNING` on SQL, the `_metered` result on file):
  `assigned > quota` → `429 Monthly request quota exceeded` plus a
  `quota_exceeded` audit event. Request `quota+1` is the first denied;
  checking the assigned slot (not a re-read) means two requests splitting
  the last slot can't both see the other's increment and both get denied.
- `PUT /v1/orgs/{id}/quota` and `orgs set-quota` are deployment-admin only —
  the quota is billing policy, not something a tenant may raise on itself.

## Alternatives Considered
- **Token-bucket rate limiting** — `rate_limit.py` already exists, but it is
  per-process memory: replicas diverge and restarts reset it. The counter
  belongs in the org store where all replicas share it.
- **Metering middleware on the HTTP layer** — would double-count retries and
  could not distinguish metered org traffic from admin traffic; resolving
  the credential *is* the tenancy boundary, so it is the right choke point.
- **Separate `usage` table/collection** — a hot-path JOIN per request for no
  benefit; the counter is small, contention is per-org, and `FOR UPDATE` /
  `BEGIN IMMEDIATE` already serialize org mutations.

## Consequences & Failure Modes
Metering is **best-effort, fail-open**: a counter write failure on the
session path audits `metering_failed` and still serves the request —
quota enforcement must never be an availability boundary, matching the
`sso_member_record_failed` posture (file-backend saves roll back the
in-memory increment so store and registry cannot disagree). The file
backend re-reads the store when another process rewrote it
((mtime, size) stamp), so `attestline orgs` CLI writes are not clobbered
by a running server's next save — sqlite/postgres read live rows and
never had this window. Quota and usage survive `orgs migrate` across
backends (`import_org` carries the fields), and `usage_count` drifts
visible in `OrgView`/`orgs show` are the intended operator surface —
no separate usage API is needed at this layer.
