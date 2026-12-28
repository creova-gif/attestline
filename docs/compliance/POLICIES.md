# Information Security Policy Set — Creova / Attestline

Status: **draft for founder sign-off**. Once signed and dated below, these
policies are operative; until then they are documented intent (Stage-1
material, not yet evidence of operation).

Approved by: ______________  Date: ______  Review cycle: annual

## 1. Information Security Policy (A.5.1)

Creova protects the confidentiality, integrity, and availability of
Attestline and customer/org data by implementing the controls in
`STATEMENT_OF_APPLICABILITY.md`, maintaining them under the risk register
(`RISK_REGISTER.md`), and reviewing both annually or after any incident.

## 2. Roles & Responsibilities (A.5.2, A.5.4)

- **ISMS owner:** founder — risk acceptance, policy approval, review.
- **Operator:** founder — day-to-day control operation until first hire.
- On first hire: segregate code-approval and release duties (A.5.3 reactivates).

## 3. Access Control (A.5.15–5.18)

- Production access is least-privilege: admin token for deployment ops,
  org-scoped `alk_` keys for tenants, GitHub SSO for member sessions.
- Access grants/revocations are logged (`org_key_issued`, `org_key_revoked`).
- Credentials are never logged; keys stored SHA-256-keyed, shown once.

## 4. Change Management (A.8.32)

- All changes to `main` go branch → PR → required checks (test ×2, ui,
  docker, security-scan) → squash merge. Direct pushes are for docs/log
  maintenance only and recorded in PR_REVIEW_LOG.md.
- Emergency change path: fix-forward, retro-documented in CHANGELOG.

## 5. Acceptable Use (A.5.10)

Product infrastructure is used only for the Attestline service; no personal
workloads, no cryptomining, no third-party hosting.

## 6. Information Classification (A.5.12, A.5.13)

| Class | Examples | Handling |
|---|---|---|
| Secret | API tokens, private keys | env/secret stores only, never committed/logged |
| Confidential | org data, tenant artifacts | per-tenant isolation, encrypted transit |
| Internal | source, ADRs, runbooks | repo access control |
| Public | marketing site, README, Apache-2.0 code | publish freely |

## 7. Endpoint Policy (A.6.7, A.7.x, A.8.1)

- Full-disk encryption, screen lock ≤5 min, OS auto-updates on.
- Workstations wiped before disposal (A.7.14).
- No removable media for secrets (A.7.10).

## 8. Supplier & Cloud Services (A.5.19–5.23)

Approved suppliers: GitHub (code, CI, Pages hosting), PyPI/Docker Hub
(distribution), LLM providers (inference egress per documented inventory),
Stripe (billing — on activation). Reviewed annually; new supplier requires
founder approval + SoA update.

## 9. Incident Management (A.5.24–5.28)

1. **Detect:** audit-log events, user report, advisory.
2. **Classify:** security event vs incident (severity table in OPERATIONS.md).
3. **Respond:** contain → remediate → notify affected parties within 48h
   where data may be impacted.
4. **Record:** every incident gets an entry (date, cause, action, lesson) —
   appended to this file's Incident Log and used in the quarterly review.
5. **Learn:** A.5.27 — feed findings back to risk register and threat model.

### Incident Log

| Date | Summary | Severity | Action | Lesson |
|---|---|---|---|---|
| — | none recorded | — | — | — |

## 10. Business Continuity (A.5.29, A.5.30, A.8.13, A.8.14)

- Local-first artifact model: tenants' own stores are the record of truth.
- Org store requires a durable volume (DEPLOYMENT.md); backup runbook is a
  documented gap — owner to produce before pilot onboarding.
- Site rollback = redeploy of prior Pages artifact.

## 11. Compliance & Legal (A.5.31–5.34)

- Apache-2.0 licensing maintained; third-party licenses via package audit.
- PII handling documented in the Security view data-handling map; privacy
  notice to be published with first hosted-tenant onboarding.
- Trademark counsel engagement pending (external blocker).
