# ISMS Scope Statement — options and recommendation

Decision pending founder sign-off. Both drafts below are defensible to a
Stage-1 auditor; they differ in coverage vs cost.

## Option A — Organization scope (recommended)

> The information security management system of **Creova** covers the
> development, operation, and support of the **Attestline** product,
> including its source code, CI/CD pipeline, SaaS API service, org registry,
> artifact/audit stores, marketing site, and all information assets and
> personnel of Creova that produce or operate them.

- Covers the whole revenue surface — an enterprise buyer asking "is your
  company 27001-certified?" gets a clean yes.
- Costs more audit time; physical/people controls mostly N/A today
  (remote-first, solo founder) and legitimately excluded in the SoA.

## Option B — Platform scope (narrower, faster)

> The ISMS covers the Attestline platform: the API service, org registry,
> artifact and audit stores, CI/CD pipeline that builds them, and the
> operational processes that keep them running.

- Faster to Stage 1; excludes marketing, hiring, billing ops.
- Weakness: buyers read the cert scope — "platform only" invites "so your
  company isn't certified?" Follow-on expansion audit required later.

## Recommendation

**Option A.** Solo-founder remote operation makes the excluded physical/
people controls honest N/As rather than audit findings, so org scope costs
little extra audit effort but reads correctly to enterprise diligence.

## Boundaries recorded either way

- **Physical:** no offices, no on-prem equipment; workstations + cloud
  providers are the environment. A.7 handled via exclusion + endpoint policy.
- **People:** founder-only today. A.6 controls documented as "activate on
  first hire" with the policy text already written.
- **Third parties in scope:** GitHub (code/CI), GitHub Pages (site hosting),
  PyPI/Docker Hub (distribution), LLM providers (inference egress),
  Stripe (billing, when activated), Vercel (blocked — see RELEASE_READINESS).
