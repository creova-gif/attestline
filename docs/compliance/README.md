# Compliance Program — Attestline / Creova

ISO/IEC 27001:2022 first, ISO/IEC 42001:2023 (AIMS) layered after.

| Document | Purpose |
|---|---|
| `ISO_27001_GAP_ANALYSIS.md` | Clause 4–10 + Annex A readiness verdict, remediation roadmap |
| `ISMS_SCOPE.md` | Two scope options + recommendation (pending founder decision) |
| `RISK_REGISTER.md` | Information-security risk register (seeded from `../THREAT_MODEL.md`) |
| `STATEMENT_OF_APPLICABILITY.md` | All 93 Annex A controls: applicable? implemented? evidence |
| `POLICIES.md` | Information security policy set (owner: founder, review: annual) |
| `EVIDENCE_INDEX.md` | Where each control's audit evidence lives in this repo/pipeline |
| `ISO_42001_NOTES.md` | AI-management-system layer — what 42001 adds over 27001 |
| `BACKUP_RUNBOOK.md` | Org/artifact store backup + verified-restore procedure (A.8.13) |
| `ASSET_REGISTER.md` | Formal asset register (A.5.9) |
| `CORRECTIVE_ACTION_LOG.md` | Nonconformity log + operating records (clause 10) |
| `PRIVACY_NOTICE.md` | Draft privacy notice for hosted service (A.5.34) |

## Honest status

This suite is **Stage-1 preparation material**, not certification. ISO
certification requires: (a) the ISMS operating over time — typically 3+ months
of records — (b) an internal audit, (c) a management review, and (d) a
two-stage audit by an accredited certification body. Documents here mark what
is **implemented and evidenced** vs **documented intent** vs **not started** —
conflating those categories is the fastest way to fail a Stage 1 review.

## Immediate external dependencies

- Founder signs off policies and scope statement (below)
- Certification body selection (accredited: e.g. ANAB/UKAS register)
- Internal audit — must be demonstrably independent-ish of implementation;
  for a solo founder this usually means a contractor or consultant
- ~3 months of operating records (incident log, access reviews, change log —
  most already produced passively by GitHub branch protection + CI + audit log)
