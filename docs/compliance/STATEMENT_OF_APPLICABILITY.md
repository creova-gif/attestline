# Statement of Applicability — ISO/IEC 27001:2022 Annex A

Status: ✅ implemented (evidence cited) · ◐ partial · ○ not implemented ·
N/A excluded (justification given — exclusions are legitimate but audited).

## A.5 Organizational (37)

| Control | Status | Evidence / justification |
|---|---|---|
| A.5.1 Policies for information security | ◐ | `POLICIES.md` drafted this suite; founder sign-off pending |
| A.5.2 Roles and responsibilities | ✅ | Single accountable owner documented in POLICIES.md §2 |
| A.5.3 Segregation of duties | N/A | Solo founder; noted for first-hire activation (R-11) |
| A.5.4 Management responsibilities | ✅ | Founder owns ISMS; review cadence in RISK_REGISTER.md |
| A.5.5 Contact with authorities | ◐ | Policy text; no incidents requiring contact to date |
| A.5.6 Contact with special interest groups | ○ | TODO: join relevant community (e.g., CVE/OSS security lists) |
| A.5.7 Threat intelligence | ◐ | Dependabot + gitleaks + pip-audit weekly; no dedicated feed |
| A.5.8 Security in project management | ✅ | Moat/security checks in AGENTS.md + CLAUDE.md agent rules |
| A.5.9 Inventory of information and assets | ◐ | Asset list in THREAT_MODEL.md; formal asset register TODO |
| A.5.10 Acceptable use | ◐ | POLICIES.md §5; N/A-limited with no employees |
| A.5.11 Return of assets | N/A | No personnel departures possible yet |
| A.5.12 Classification of information | ◐ | Classification scheme in POLICIES.md §6 |
| A.5.13 Labelling of information | ◐ | `GENERATED — UNVERIFIED` artifact labels; formal scheme TODO |
| A.5.14 Information transfer | ✅ | TLS-only, webhook HMAC, SSRF egress guard |
| A.5.15 Access control | ✅ | Org-key least privilege, admin gating, per-tenant isolation |
| A.5.16 Identity management | ✅ | `tenancy.py` org registry, GitHub SSO option |
| A.5.17 Authentication information | ✅ | SHA-256-keyed API keys, shown-once, revocable |
| A.5.18 Access rights | ✅ | `orgs add-root`/revoke-key; audit-logged lifecycle |
| A.5.19–5.22 Supplier relationships + ICT supply chain + cloud | ◐ | Supplier list in ISMS_SCOPE.md; formal review cadence TODO |
| A.5.23 Cloud services | ◐ | GitHub/Pages/PyPI usage documented; no formal cloud policy |
| A.5.24–5.27 Incident planning/assessment/response/learning | ◐ | Incident policy in POLICIES.md §9; no live incident record yet |
| A.5.28 Collection of evidence | ✅ | Structured `attestline.audit` event log; artifact audit spine |
| A.5.29 Security during disruption | ◐ | OPERATIONS.md rollback path; BCP TODO |
| A.5.30 ICT readiness for business continuity | ◐ | Local-first artifact model; backup runbook TODO (R-04) |
| A.5.31 Legal/regulatory/contractual | ◐ | Trademark counsel pending; license Apache-2.0 clear |
| A.5.32 Intellectual property rights | ✅ | Apache-2.0, LICENSE, license-files metadata fixed (`PEP 639`) |
| A.5.33 Protection of records | ✅ | Audit log events; artifact store immutability model |
| A.5.34 PII/privacy | ◐ | Data-handling map in Security view; formal privacy policy TODO |
| A.5.35 Independent review | ○ | External security review pending (documented blocker) |
| A.5.36 Compliance with policies | ◐ | PR review log + CI gates enforce; self-review checklist exists |
| A.5.37 Documented operating procedures | ✅ | OPERATIONS.md, DEPLOYMENT.md, PR_REVIEW_LOG.md |

## A.6 People (8) — mostly N/A, solo founder

| Control | Status | Justification |
|---|---|---|
| A.6.1 Screening | N/A | No hires; activate on first hire |
| A.6.2 Terms of employment | N/A | No employees |
| A.6.3 Security awareness/training | ◐ | Founder is sole operator; documented |
| A.6.4 Disciplinary process | N/A | No employees |
| A.6.5 Responsibilities after termination | N/A | No employees |
| A.6.6 Confidentiality/NDA | ◐ | Design-partner LOE pending signature |
| A.6.7 Remote working | ✅ | Remote-first; endpoint policy in POLICIES.md §7 |
| A.6.8 Event reporting | ◐ | SECURITY.md advisory channel documented |

## A.7 Physical (14) — mostly N/A, no premises

| Control | Status | Justification |
|---|---|---|
| A.7.1–7.6 Perimeters/entry/offices/monitoring/env threats/secure areas | N/A | No office or server room; hosting is GitHub/cloud IaaS (their certs) |
| A.7.7 Clear desk/screen | ◐ | Endpoint policy §7 |
| A.7.8 Equipment siting | N/A | No on-prem equipment |
| A.7.9 Off-premises assets | ◐ | Laptop encryption policy §7 |
| A.7.10 Storage media | ◐ | No removable media policy needed today; noted |
| A.7.11–7.12 Utilities/cabling | N/A | No facility |
| A.7.13 Equipment maintenance | ◐ | Personal endpoints; OS auto-update policy |
| A.7.14 Secure disposal | ◐ | Policy §7 (wipe before disposal) |

## A.8 Technological (34)

| Control | Status | Evidence / justification |
|---|---|---|
| A.8.1 User endpoint devices | ◐ | Endpoint policy §7; MDM N/A solo |
| A.8.2 Privileged access rights | ✅ | Admin token vs org keys; admin-only endpoint set |
| A.8.3 Information access restriction | ✅ | Per-tenant isolation, workspace-root containment |
| A.8.4 Access to source code | ✅ | GitHub org controls; branch protection on main |
| A.8.5 Secure authentication | ✅ | Hashed keys, constant-time compare, GitHub SSO |
| A.8.6 Capacity management | ◐ | Rate limiting + 2MB caps; no capacity plan doc |
| A.8.7 Malware protection | ◐ | Endpoint policy; OSS supply-chain scanning in CI |
| A.8.8 Technical vulnerability mgmt | ✅ | Dependabot, pip-audit, security-scan CI workflow |
| A.8.9 Configuration management | ✅ | Env-var contract in DEPLOYMENT.md; infra-as-code workflows |
| A.8.10 Information deletion | ◐ | Data model local-first; retention policy TODO |
| A.8.11 Data masking | N/A | No production PII at scale; test fixtures synthetic |
| A.8.12 Data leakage prevention | ◐ | Egress inventory + SSRF guard; DLP tooling N/A at size |
| A.8.13 Information backup | ○ | **Gap** — backup runbook needed (R-04); user-side is local-first |
| A.8.14 Redundancy | ◐ | Single-node by design; documented constraint; Pages multi-edge for site |
| A.8.15 Logging | ✅ | `attestline.audit` event stream; GitHub Actions logs |
| A.8.16 Monitoring activities | ◐ | Health probes `/health` `/readyz`; no alerting dashboard |
| A.8.17 Clock synchronization | ◐ | NTP on endpoints/CI; log timestamps UTC |
| A.8.18 Privileged utility programs | ✅ | Admin-only endpoints gated; CI runs least-privilege token |
| A.8.19 Software installation | ◐ | Endpoint policy; container image reproducible |
| A.8.20–8.23 Network security/services/segregation/web filtering | ◐ | Bind guard, TLS, per-tenant isolation; no LAN to segment |
| A.8.24 Cryptography | ✅ | SHA-256, HMAC-SHA256, RS256 JWT; TLS transport |
| A.8.25 Secure development lifecycle | ✅ | PR→CI→protection flow; security-scan; threat model |
| A.8.26 Application security requirements | ✅ | THREAT_MODEL.md + SECURITY.md + audit events |
| A.8.27 Secure architecture/engineering | ✅ | ARCHITECTURE.md, SYSTEM_DESIGN.md, 43 ADRs |
| A.8.28 Secure coding | ✅ | mypy strict, ruff S rules, code review policy |
| A.8.29 Security testing | ✅ | security-scan CI; eval suite; audit-log no-credential test |
| A.8.30 Outsourced development | N/A | All in-house/agent-authored under founder review |
| A.8.31 Dev/test/prod separation | ✅ | Test fixtures marked `attrs.demo_seed`; CI isolation |
| A.8.32 Change management | ✅ | **Strong** — protected main, required checks, squash-merge PR log |
| A.8.33 Test information | ✅ | Synthetic fixtures only; no production data in tests |
| A.8.34 Protection during audit testing | ◐ | Read-only audit endpoints; formal audit-test policy TODO |

## Summary

- Implemented: 30 · Partial: 44 · Not implemented: 2 · Excluded N/A: 17
- **Blocking gaps for Stage 1:** backup runbook (A.8.13), incident records
  process in operation (A.5.24–27 evidence accrual), asset register formalization
  (A.5.9), external review (A.5.35 — already a documented external blocker)
- No control claimed implemented without a repo artifact or workflow behind it.
