# ADR-014: Persisted audit log store and org-scoped /v1/audit-log

- **Status:** Accepted
- **Owner:** Justin Mafie

## Context
`api.server._audit()` emits security-relevant events (`auth_failure`,
`admin_denied`, `repo_root_denied`, `rate_limited`, `webhook_signature_invalid`)
on the `attestline.audit` logger, and the org registries emit lifecycle records
(`org_created`, `org_key_issued`, `org_key_revoked`, `org_roots_updated`) on the
same channel. Neither was queryable: events existed only in log output, so a
tenant admin — or an operator investigating an incident — had no in-product way
to answer "what security events touched my org?" The hosted multi-tenant
direction requires exactly that surface.

## Decision
- **`FileAuditStore`** (`src/attestline/audit_log.py`): append-only JSON Lines
  store implementing a small `AuditStore` protocol (`append`/`query`). Frozen
  pydantic `AuditEvent` records (`event`, `timestamp`, `org_id`, `fields`);
  `org_id` is promoted out of `fields` so tenant scoping does not depend on
  field naming. Single-line appends are atomic on POSIX — the same trade-off
  the org registry's file backend makes; reads are bounded by
  `MAX_READ_BYTES` (8 MiB tail) and field values are capped at 500 chars.
- **One funnel:** `AuditStoreLogHandler` attaches to the `attestline.audit`
  logger when a store is configured and parses `event=<name> key=value` lines
  back into records. `_audit` no longer writes to the store directly — the
  logger is the single emission point, so server security events *and*
  registry lifecycle records persist through the same path with zero changes
  to `tenancy.py`. Configuring a store also sets the channel level to INFO
  (registry `.info` records are otherwise suppressed at the default level).
- **`GET /v1/audit-log`**: `AuditLogResponse{configured, events}` —
  `configured=false` when no store is set so the UI can show setup guidance
  rather than an empty list. Org API keys are scoped to their own org's
  events (`org_id` query param is ignored for them); the admin token — and
  open-mode dev deployments — may filter on any org. Filters: `event`,
  `org_id`, `since` (ISO-8601), `limit` (clamped 1–500, newest first).
- **Self-referential:** reading the log emits `audit_log_read` (attributed to
  the caller's org when known) — access to the security log is itself
  auditable.
- **Org attribution:** `rate_limited` now records the org id when the
  rate-limit bucket is org-keyed; previously only the bucket prefix was
  logged.
- **Config:** `ATTESTLINE_AUDIT_LOG=<path>` via `default_audit_store()`;
  `create_app(audit_store=...)` accepts an injected store for tests.

## Alternatives Considered
- **Direct store calls everywhere:** threading `append` through `tenancy.py`
  would require plumbing a new dependency through both registries and the CLI
  for events that already flow through the logger — rejected in favor of the
  single-funnel handler.
- **SQLite/Postgres backend:** the `AuditStore` protocol leaves room, but
  JSONL is append-atomic without coordination, diffable, and matches the
  deployment shapes the org store already supports. Cross-process CLI
  lifecycle events still emit only in the CLI process — a shared DB backend
  would be needed to unify those; noted as future work.
- **`_require_admin` for the whole endpoint:** rejected — org self-service
  (a tenant reading its own security trail) is the primary use case for a
  hosted SaaS; admin sees all, org sees own.

## Consequences & Failure Modes
- Events written by a *different process* (e.g. `attestline orgs` CLI) never
  reach the server's store — the endpoint shows what the server observed.
- Parsing `key=value` log lines is conservative: only `event=`-prefixed lines
  persist, and a space-containing value must be the last field of the format
  string (true for all current producers; new `_audit` call sites should keep
  spacey values last).
- The store is unbounded on disk — retention/rotation is an operator concern
  (the UI design already specifies retention tiers).
- Handler errors surface via `logging.raiseExceptions` (stderr) and never
  break the request path.
