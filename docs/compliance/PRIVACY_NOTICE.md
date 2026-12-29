# Privacy Notice — Attestline (draft)

Status: **draft — publish to the marketing site before first hosted tenant
onboards** (ISO A.5.34). Self-hosters operate their own data; this notice
covers the hosted service.

## What we collect

- **Account data:** org name, API keys (stored as SHA-256 hashes only),
  GitHub SSO identity (subject id, org membership) when SSO is enabled.
- **Service data:** artifacts you create (feedback, requirements,
  decisions), audit-run records, metered request counts.
- **Repository data:** when you connect repos, we index code structure
  under your registered workspace roots. We do **not** copy file contents
  to third parties; the Security view publishes the full egress inventory.
- **Operational logs:** security audit events (auth failures, admin
  actions, key lifecycle) — credential material is never logged.

## What we never collect

- File contents beyond on-demand reads capped at 256 KB that stay in
  your deployment's memory.
- Environment variables, files outside your workspace roots.
- Telemetry to us — the product's audit trail stays in your deployment.

## What we use it for

Operating the service: authentication, per-tenant isolation, metering,
drift findings, and the audit spine that is the product. We do not train
models on customer data and do not sell data. Third parties: hosting
(GitHub Pages), LLM providers only when you configure connectors, Stripe
when billing activates.

## Retention & deletion

- Artifacts: deleted on request via `DELETE /v1/artifacts/{id}`, audit-logged.
- **Offboarding:** `DELETE /v1/orgs/{org_id}?purge=true` dissolves the org,
  retires all keys, and deletes every artifact and field definition —
  the erasure path. Audit events for the action are retained in the
  deployment's log pipeline.
- Backups rotate out per BACKUP_RUNBOOK retention (4 weekly + 3 monthly).

## Your rights

Request export, correction, or deletion via the repo's issue tracker or
the contact on the security page. Deletion requests execute through the
dissolution path above and are audit-logged.

## Contact

Security reports: GitHub Security Advisories (see SECURITY.md).
General: repository issue tracker.
