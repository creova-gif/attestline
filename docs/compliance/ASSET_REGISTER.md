# Asset Register — Attestline ISMS (ISO A.5.9)

Owner of every asset: founder. Classification per POLICIES.md §6.
Review: quarterly with the risk register.

## Information assets

| ID | Asset | Class | Location | Custodian |
|---|---|---|---|---|
| IA-01 | Tenant artifacts (feedback, requirements, decisions, verdicts) | Confidential | artifact store (file/sqlite/pg) | deployment operator |
| IA-02 | Org registry (orgs, key hashes, roots, SSO members, billing state) | Confidential | org store | deployment operator |
| IA-03 | Audit event stream | Confidential | `attestline.audit` logger → deployment log pipeline / `ATTESTLINE_AUDIT_LOG` | deployment operator |
| IA-04 | Customer repository contents indexed under workspace roots | Confidential | customer-side filesystem + in-process index cache | tenant |
| IA-05 | Source code, ADRs, runbooks | Internal | this repo | founder |
| IA-06 | Marketing site content | Public | `ui/` → GitHub Pages | founder |
| IA-07 | Eval datasets, benchmark results | Internal | `benchmarks/`, `tests/` | founder |

## Secrets (never the register's business to name values — only locations)

| ID | Secret | Class | Location |
|---|---|---|---|
| SE-01 | `ATTESTLINE_API_TOKEN` | Secret | env of deployment host only |
| SE-02 | Org API keys (`alk_*`) | Secret | SHA-256 hashes only in org store; plaintext shown once at issue |
| SE-03 | GitHub App private key + webhook secrets | Secret | env of deployment host |
| SE-04 | LLM provider keys | Secret | env of deployment host |
| SE-05 | Stripe keys | Secret | env (unconfigured — activates with billing) |

## Systems & services

| ID | System | Type | Notes |
|---|---|---|---|
| SY-01 | Attestline API service | In scope | FastAPI app, container or process |
| SY-02 | GitHub (code, CI, Pages) | Supplier | repo + Actions + Pages hosting |
| SY-03 | PyPI / Docker Hub | Supplier | distribution channels |
| SY-04 | LLM providers | Supplier | inference egress per documented inventory |
| SY-05 | Stripe | Supplier | billing — on activation |
| SY-06 | Founder workstation(s) | Endpoint | full-disk encryption, auto-updates (POLICIES §7) |
