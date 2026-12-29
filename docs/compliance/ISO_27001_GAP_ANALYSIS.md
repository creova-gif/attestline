# ISO/IEC 27001:2022 Gap Analysis — Attestline / Creova

Basis: clauses 4–10 + Annex A (93 controls). Verdicts cite evidence; nothing
is claimed on intent alone.

## Clause-by-clause

| Clause | Requirement | Status | Evidence / gap |
|---|---|---|---|
| 4 Context & scope | Org context, interested parties, ISMS scope | ◐ | ISMS_SCOPE.md drafted, awaiting founder choice/sign-off |
| 5 Leadership | Commitment, policy, roles | ◐ | POLICIES.md drafted; signature pending (R: owner) |
| 6 Planning | Risk assessment & treatment, objectives | ✅ | RISK_REGISTER.md + THREAT_MODEL.md; SoA complete |
| 7 Support | Resources, competence, awareness, comms, documented info | ◐ | Solo founder; docs suite is the documented-info system |
| 8 Operation | Operational planning, risk assessment, treatment | ◐ | Controls operate (access, logging, CI gates); missing: operating records accrual period |
| 9 Performance eval | Monitoring, internal audit, management review | ○ | No internal audit or management review yet — required before Stage 1 |
| 10 Improvement | Nonconformity, corrective action, continual improvement | ◐ | PR review log + CHANGELOG act as nonconformity record; formal corrective-action log to add |

## Annex A summary

32 implemented · 43 partial · 1 not implemented · 17 excluded (justified).

### Blocking gaps before Stage 1

1. **Clause 9** — no internal audit or management review records
2. **A.5.24–27** — incident process documented but has zero operating
   records (fine — must show the *mechanism* works if an incident occurs)
3. **A.5.35** — independent review: external security review pending
   (already a documented external blocker)

Closed this pass: A.8.13 backup runbook, A.5.9 asset register, A.8.10
tenant-deletion path (org dissolution shipped: `DELETE /v1/orgs/{id}`,
`attestline orgs delete --purge`).

### Strengths to lead with

- Change management is genuinely mature: protected main, 5 required CI
  checks, PR review log, ADR trail (43 records)
- Evidence-native product: audit events, artifact spine, verdict log —
  A.5.28/A.8.15 are the product's core function, not bolt-ons
- Honest-claims posture: "what we don't claim" section is exactly what
  auditors reward over aspirational security pages

## Roadmap to application

| Phase | Work | Owner |
|---|---|---|
| Now | Founder signs POLICIES.md, chooses scope (ISMS_SCOPE.md) | founder |
| Now | Write backup runbook (close R-04), asset register, corrective-action log | agent can draft |
| 0–3 mo | Operate the ISMS — records accrue passively (CI runs, PR log, audit events, any incidents) | both |
| ~3 mo | Internal audit (contractor/consultant for independence) + management review | external |
| After | Stage 1 (documentation) then Stage 2 (implementation) with accredited body | cert body |

Then layer ISO 42001 per `ISO_42001_NOTES.md`.
