# Risk Register — Attestline ISMS

Method: likelihood 1–5 × impact 1–5 = score; ≥15 high, 8–14 medium, <8 low.
Treatment: mitigate / transfer / accept / avoid. Seeded from
`../THREAT_MODEL.md`; owner for every row is the founder until first hire.

| ID | Risk | L | I | Score | Treatment | Control refs | Evidence |
|---|---|---|---|---|---|---|---|
| R-01 | `ATTESTLINE_API_TOKEN` or org key leak → tenant data access | 2 | 5 | 10 | Mitigate | A.5.17, A.8.2, A.8.5 | SHA-256-keyed keys, shown-once, constant-time resolve, audit `auth_failure`/`admin_denied` events |
| R-02 | Webhook spoofing injects forged findings | 3 | 3 | 9 | Mitigate | A.5.15, A.8.16 | HMAC-SHA256 verify + delivery-id dedup + `webhook_signature_invalid` audit events |
| R-03 | Supply-chain compromise via CI dependency | 2 | 4 | 8 | Mitigate | A.5.21, A.8.25 | Actions pinned to SHA (enforced by test), Dependabot, weekly gitleaks + pip-audit + Ruff S rules |
| R-04 | Single-host org store loss | 2 | 4 | 8 | Mitigate | A.8.13, A.5.30 | File/sqlite/pg backends; durable-volume requirement documented in DEPLOYMENT.md; backup runbook needed |
| R-05 | Audit-log loss (log-based trail depends on deploy log pipeline) | 3 | 3 | 9 | Mitigate | A.8.15, A.5.28 | Documented as residual risk; collector routing is deployment's job — needs operator runbook |
| R-06 | Multi-worker state split weakens rate limiting/dedup | 3 | 2 | 6 | Accept | A.8.20 | Documented known limit; single-process default; sqlite backend for multi-writer |
| R-07 | SSRF via outbound publish/LLM connectors | 2 | 4 | 8 | Mitigate | A.8.20 | `_validate_outbound_url` blocks private/loopback/metadata ranges, https-only |
| R-08 | Prompt/context leakage to LLM egress | 3 | 4 | 12 | Mitigate | A.5.34, A.8.3 | Honest egress inventory in Security view; file-read cap 256KB; env vars and out-of-root never sent |
| R-09 | Unauthenticated public exposure | 2 | 5 | 10 | Mitigate | A.8.5 | Bind guard: token required for non-loopback binds |
| R-10 | Trademark/regulatory exposure on "Attestline" name | 3 | 3 | 9 | Transfer/accept | A.5.31 | Counsel engagement pending (external blocker) |
| R-11 | Solo-founder bus factor | 3 | 5 | 15 | Mitigate | A.5.30 | Docs suite (OPERATIONS/DEPLOYMENT/ARCHITECTURE) reduces single-point-of-knowledge; succession doc TODO |
| R-12 | Demo/seed data contaminating production evidence | 1 | 4 | 4 | Mitigate | A.5.33 | `seed_demo_workspace` marks `attrs.demo_seed`; idempotent; no mock data in production paths (verified audit) |

## Review cadence

Quarterly, or after any incident (`A.5.27`) or material architecture change.
Next review: set on adoption of this register.
