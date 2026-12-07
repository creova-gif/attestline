# Attestline — Product Strategy

**Status:** Design proposal — not implemented. Synthesizes `ATTESTLINE_DISCOVERY.md` (capability registry = ground truth) + `ATTESTLINE_BRAND_STRATEGY.md` (positioning).
**UI truth:** 1 Next.js screen wired to 3 endpoints; every product claim below is CLI/API-verified, UI-proposed.

---

## 1. Market position

| Element | Position |
|---|---|
| Category | Product Engineering Intelligence — the product-to-code alignment platform |
| The junction | PM tools record *intent*; eng tools record *implementation*. Attestline **verifies** whether the two still agree, citing `file:line` |
| Not | A project manager (Jira/Linear), docs tool (Notion), code assistant (Cursor/Copilot), or observability platform (LangSmith) |
| Tagline register | `Spec. Verify. Ship.` / `From product intent to engineering truth.` |
| Promise | Every claim about your product, cited to a file and a line |

**Defensible experience:** the **Living PRD** — a spec that continuously audits itself against indexed contracts and shows its own evidence (Paper `L-0`). Competitors would need a PRD system + a contract indexer + a citation verifier; each exists separately, nobody ships the loop.

## 2. ICP & audiences

| Tier | Audience | Pain | Line |
|---|---|---|---|
| Primary ICP | Technical PMs, heads of product, founders at 10–200 person cos on GitHub + Linear/Jira | Specs rot the day after sign-off | "The PRD that audits itself." |
| Secondary | Engineering managers / leads | Requirement surprises land at review | "Drift surfaces before the PR does." |
| Secondary | Engineers | "The spec said X" — no it didn't | "Every claim cited to a line of code." |
| Expansion | CTOs, QA, AI-native teams, enterprise compliance | Release risk is tribal knowledge | "Release readiness, computed." |
| OSS wedge | Indie developers | No PM to keep specs honest | "A PM's rigor, minus the PM." |

**Buyer vs. user split:** the PM/founder buys the workspace; the engineer must tolerate it inside GitHub/IDE. Design consequence: dark-first instrument UI for daily users, editorial light surface for marketing/docs buyers.

## 3. Business model

| Layer | Model | Status |
|---|---|---|
| Open-source CLI + GitHub Action/App | MIT, free — distribution and trust engine | Implemented (M1–M27) |
| Team SaaS workspace | $29–49/PM/mo — hosted workspace, org registry, API keys, tenancy | Engine implemented (M23–M27); hosted workspace + billing **in flight** |
| Upsell path | CLI → GitHub App PR gates → shared workspace dashboards | Design proposal only |

**Pricing-page implication:** pricing anchors to *seats of product ownership* (PMs), not repos — engineering surfaces stay free to avoid adoption friction. See marketing Pricing `ZO-0`.

## 4. The moat — the verification loop

| Claim | Evidence |
|---|---|
| Anti-hallucination is the product | Eval targets: **0 fabricated file paths**, ≥85% recall on intentional spec-vs-code mismatches — enforced by `attestline eval` |
| Deterministic, not vibes | AST/Tree-sitter contract indexing, not raw-repo-in-context (ADR-001); AI writes only labeled narrative (M17) |
| Citations are inspectable | `file:line` pills resolve to indexed contracts; fabricated citations are detected as a first-class finding |
| The loop | Index → Audit → Cite → Repair (`fix-prd`) → Gate (PR check) → Ship (readiness). Each stage produces evidence the next consumes |
| Why competitors can't copy cheaply | Requires all three of: PRD system, contract indexer, citation verifier — plus the eval discipline to claim "0 fabricated" |

**Brand alignment:** the turnstile mark (⊢ = "proves"), phosphor restraint, and the generated-vs-verified visual split all exist to make the moat *legible* in the UI.

## 5. Staged product truth

| Stage | Surface | Truth |
|---|---|---|
| Strong | CLI, library, eval harness, GitHub Action/App, MCP, FastAPI `/v1/*`, plugin manifests | Verified; M1–M27 complete |
| Thin | Next.js UI — single split-pane screen, 3 wired endpoints (`index`, `drift/audit`, `checklist`), no nav/auth/orgs/dashboards | Partial (`Workspace.tsx`, `SpecPane.tsx`, `ContractsPane.tsx`) |
| None | Onboarding, dashboards (readiness/coverage/flags/telemetry), citation-repair flow, billing, marketing site | Missing in UI; most engines exist CLI-side |
| Commercial | Hosted workspace, subscription billing | In flight (billing/accounts layer) |

**Strategic read:** the engine is ~28 milestones ahead of the interface. Design's job is not to decorate — it's to surface capabilities that already exist but have no screen (flags, telemetry, federation, history).

## 6. Design-driven roadmap

| Phase | Design deliverable | Unlocks | Depends on |
|---|---|---|---|
| Now | Token adoption proposal for `ui/` (engineering approval required) | Brand consistency in shipped UI | DISCOVERY §4 boundary |
| P1 | App shell + IA (Workspace/Verify/Index/Ship/Connect/Admin) on shells `D0-0`/`ZN-0`/`KV-0` | Navigation, multi-screen UI | Reviewed UI proposal PR |
| P1 | Living PRD workspace `L-0` → replace textarea-level SpecPane | Flagship differentiator | Endpoint fields per handoff spec |
| P2 | Onboarding `KT-0`/`R2-0` + connect/index/first-audit funnel | SaaS activation | Org registry UI surface |
| P2 | Missing engine screens: flags, telemetry, multi-repo, verification history | Monetizable dashboards | `/v1/*` endpoints exist (IU) |
| P3 | Citation-repair flow, offboarding, admin/billing/settings | Trust + SaaS completeness | Billing layer landing |
| P3 | Marketing site (9 artboards, p-H-0) + social (p-J-0) | Launch | Naming clearance check |

## 7. Naming architecture

One platform, named capabilities — no subproduct logos:

- **Attestline** platform · **Verify** drift audits/citations · **Canvas** spec workspace · **Ship** readiness/gates/notes · **Index** contract indexing/federation · **Connect** GitHub/Linear/Jira.
- CLI/API keep `attestline` verbatim. "Attestline" name collision with Cursor (Anysphere) is a **high** known risk — clearance not yet checked; do not claim it.

## 8. Strategy risks

| Risk | Severity | Mitigation |
|---|---|---|
| UI-vs-engine gap persists; SaaS ships as CLI wrapper | High | P1 shell + Living PRD first; dashboards reuse existing endpoints |
| Overclaiming in UI/marketing | High | Every metric cites a data source; label illustrative data; provenance rule is a hard visual law |
| Cursor name confusion | High | Distinct identity (graphite/phosphor, no purple); naming research pending |
| "PM tool" miscategory | Medium | Always pair with "product engineering intelligence" |
| AI-washing perception | Medium | Deterministic verification leads; AI is labeled, contained, never blended with evidence |
