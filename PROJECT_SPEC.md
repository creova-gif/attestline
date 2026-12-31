# Attestline: Verification Infrastructure for Agent-Driven Product Teams

- **Model:** Open-Source CLI/GitHub App + Team SaaS ($29-$49/PM/mo)
- **Thesis Alignment:** #01 Cursor for Product Managers, #62 Enterprise AI Automation
- **Full Google Doc Spec:** [Attestline: Codebase-Aware AI IDE for Product Managers](https://docs.google.com/document/d/1yNfo6zNq6T2POAKWvcUkmFM7yxDONYvYq8_wYpoJuT0/edit?usp=drivesdk&ouid=110227624285917376281)

## 1. Goal & Problem
Keep PRDs, edge-case checklists, and sprint tickets synced to live Git PRs, AST schemas, and BigQuery/Langfuse telemetry with 100% file-path citations.

## 2. Target Customer (ICP) & Monetization
Technical PMs, Heads of Product, and startup founders at 10-200 person software companies using GitHub + Linear/Jira — plus the coding agents and CI gates those teams already run. Hybrid audience: agents drive the CLI/MCP/API surfaces; PMs read plain-language verdicts in the workspace Status view.

## 3. Tech Stack
Python FastAPI + Tree-sitter AST indexer, Next.js split-pane UI, Anthropic Claude, GitHub Webhooks.

## 4. Evaluation & Acceptance Thresholds
0 fabricated file paths/symbols; >= 85% recall on intentional spec-vs-code schema mismatches.

## 5. Key Architectural Decision (ADR-001)
Index explicit code contracts (Pydantic/Zod/OpenAPI/SQL/ADRs) via Tree-sitter rather than stuffing raw repos into context.

## 6. Day 1–5 Quickstart
- [ ] Set up indexer/, api/, web/, and evals/ directories
- [ ] Build Tree-sitter/Pydantic extractor outputting a JSON map of models, routes, and ADRs
- [ ] Implement check_spec_drift(prd_md, repo_map) flagging mismatches with exact file:line citations
- [ ] Test on a public FastAPI repo and verify zero hallucinated file paths

## 7. Acceptance Cards
1. Card: `protects=spec-vs-code citation fidelity; fails_when=a drift claim cites a file:line that does not exist or does not back the claim; no_claim=semantic intent equivalence beyond contract extraction`
2. Card: `protects=tenant isolation on org-key endpoints; fails_when=an alk_ key reaches a repo outside its workspace_roots or another org's artifacts; no_claim=post-quantum credential resistance`
3. Card: `protects=audit trail integrity; fails_when=verify_audit_chain finds a broken hash link or dropped privileged event; no_claim=tamper-proof logs under a fully compromised host`
4. Card: `protects=billing-free community operation; fails_when=core index/drift/checklist paths require Stripe to be configured; no_claim=PCI attestation of the checkout flow`

## 8. Rollback Strategy
Single-binary CLI + single-node FastAPI: rollback is `git revert` + redeploy of the prior image; the org store migrates only forward via `orgs migrate`, so rollback pins the previous store file or sqlite backup per `docs/BACKUP_RUNBOOK.md`. Artifact stores are content-addressed and additive — no destructive schema migration exists to reverse. Feature-level rollback uses the flags surface (`attestline flags`) rather than deploys.

## 9. Out of Scope / Non-Goals
- Training on customer code or spec content — data is never reused for model improvement (Lawful Data Rights policy).
- Pen-test-grade adversarial hardening of the hosted tier — pending independent security review (see `docs/RELEASE_READINESS.md`).
- Multi-region active-active; the architecture is single-writer per deployment tier by design (`docs/SYSTEM_DESIGN.md`).
- Regulated-data certifications (HIPAA/PCI) — explicitly disclaimed on `/security`.
