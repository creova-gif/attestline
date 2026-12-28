# Evidence Index — where an auditor looks

Maps ISO evidence requests → concrete artifacts in this repo/pipeline.
Everything listed exists today; nothing is aspirational.

| Auditor request | Evidence location |
|---|---|
| Security policy | `docs/compliance/POLICIES.md` |
| Threat model / risk treatment | `docs/THREAT_MODEL.md`, `docs/compliance/RISK_REGISTER.md` |
| Access control model | `src/attestline/tenancy.py`, THREAT_MODEL §Identity |
| Auth secrets handling | `tenancy.py` (SHA-256 keyed), audit no-credential test |
| Change management records | `docs/PR_REVIEW_LOG.md`, GitHub PR history, branch protection ruleset |
| CI security gates | `.github/workflows/` — test, ui, docker, security-scan required checks |
| Supply-chain controls | Actions pinned to SHA (repo-governance test), Dependabot, weekly gitleaks + pip-audit |
| Incident management | `POLICIES.md` §9 + Incident Log (records accrue from first incident) |
| Audit trail | `attestline.audit` structured event log (`auth_failure`, `admin_denied`, `repo_root_denied`, `rate_limited`, `webhook_signature_invalid`, org lifecycle) |
| Asset inventory | THREAT_MODEL §Assets + risk register R-01–R-12 |
| Backup/DR | `docs/OPERATIONS.md`, `docs/DEPLOYMENT.md` durable-volume contract (**runbook gap R-04**) |
| Secure development | `AGENTS.md` standards, `mypy --strict`, `ruff` (S rules), review checklist |
| Personnel security | N/A — solo founder (A.6 exclusions justified in SoA) |
| Physical security | N/A — no premises; endpoint policy POLICIES §7 |
| Webhook/ingress integrity | `api/server.py` HMAC verify + replay dedup |
| Egress control | SSRF guard `publisher.py::_validate_outbound_url`; egress inventory in Security view |
| Monitoring/health | `/health`, `/readyz` probes (rate-limit exempt) |
| Data model / records protection | `docs/DATABASE_DESIGN.md`, artifact audit spine |
| Cert-relevant honesty | `docs/RELEASE_READINESS.md` external blockers list; Security view "what we don't claim" |

## For the Stage-1 auditor

Suggested reading order: `ISMS_SCOPE.md` → `POLICIES.md` → this index →
`STATEMENT_OF_APPLICABILITY.md` → `THREAT_MODEL.md` → OPERATIONS.md.
The repo itself is the evidence — every claim resolves to a file, a
workflow, or a live endpoint.
