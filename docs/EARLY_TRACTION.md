# Early Traction & Pilot Readiness — Attestline

Customer-facing readiness: who to show, what to demo, how to onboard, what
to measure, how feedback loops back. Everything here maps to implemented
mechanics — no aspirational features listed as existing.

## Ideal customer profile (first segment)

**Engineering teams shipping AI-assisted code against a spec.** Specifically:
platform/PM orgs of 5–50 engineers where (a) specs live as PRD/RFC docs or
`PROJECT_SPEC.md`-style files, and (b) generated code volume has outpaced
human verification. The pain is concrete: a spec that quietly stops matching
the code, and citations nobody can check.

Two reading levels of the same truth: agents/eng run `attestline` in CLI/MCP/
CI; PMs read verdicts in the workspace.

## Product demonstration workflow

1. **Zero-install proof** — `pip install attestline && attestline demo`
   walks the full flow on a bundled sample: index → audit → cited verdicts
   → drift. ~30 seconds, no repo access required.
2. **On their repo** — `attestline index --repo .` then
   `attestline drift --prd PROJECT_SPEC.md`: real index of their code,
   real verdicts with `file:line` citations, deterministic (re-runnable in
   front of them — the re-run *is* the pitch).
3. **Workspace** — `attestline serve` + UI: org signup, `alk_` key, member
   view of Status/Readiness/Gate checklist; `seed_demo_workspace` populates
   a clearly-marked demo org (`demo_seed` attr, idempotent, never mixed
   with real data).
4. **CI gate** — `--fail-on-drift` exit code as the PR merge gate.
5. **The honest-labeling moment** — generated checklists/notes render in
   lavender `GENERATED — UNVERIFIED` until a human verifies. This is the
   trust differentiator; demo it explicitly.

## Pilot onboarding path

| Step | Mechanic |
|---|---|
| Org creation | `POST /v1/signup` (throttled, audit-logged) or `attestline orgs create` |
| API key | First `admin` `alk_` key returned once, stored hashed |
| Repo mount | `org_roots` — workspace roots the API may index |
| Team seats | Additional `member` keys with scoped permissions |
| First audit | index → audit → verdicts in Status view |
| CI gate | drift check on PRs via GitHub App or CLI step |

## Feedback capture (implemented)

- **Finding verdicts**: `POST /v1/feedback/verdicts` — users confirm or
  correct a finding; each verdict emits a `feedback_verdict` audit event
  and lands in `feedback.py`'s labels store. This is the correction loop
  that hardens verdict quality per-org.
- **Freeform feedback**: `parse_feedback` ingestion accepts structured
  feedback payloads.
- **Issues**: GitHub Issues on `creova-gif/attestline` (issue templates
  installed); the marketing site's Issues link is live.

## Activation metrics (definition, not targets)

Meaningful activation = a user reaches a cited verdict:

1. `install → index` completion (did the index build?)
2. `index → first audit` (did verdicts appear?)
3. `audit → CI gate wired` (is `--fail-on-drift` in their pipeline?)
4. Verdict precision signal — `feedback_verdict` corrections per 100
  findings (lower corrections = higher trust)
5. Weekly active orgs with a completed audit run

Instrumentation exists at the event layer (audit log + usage stamps);
dashboard rollups land with the first pilot cohort — no fabricated numbers
before then.

## Launch checklist status

| Item | State |
|---|---|
| Marketing site live + verified | ✅ `creova-gif.github.io/attestline` |
| Docs (CLI, contracts, HTTP API, MCP) | ✅ `/docs` + repo docs suite |
| Onboarding flow | ✅ Welcome/Onboarding views + signup endpoint |
| Demo path | ✅ `attestline demo` + seeded demo org |
| Feedback loop | ✅ verdicts endpoint + GitHub Issues |
| Pricing page | ✅ live on site (Team $29, Enterprise custom) |
| Billing live mode | 🔒 Stripe dashboard — operator |
| Canonical domain | ✅ Pages; Vercel return blocked on billing 402 |
| Support channel | ✅ GitHub Issues; dedicated email 🔒 operator |
| Design partner signature | 🔒 legal/operator |

## What pilots get us

Correction volume on `feedback_verdict` is the dataset-moat flywheel:
per-org exception models that make verdicts *more* right on that team's
codebase over time — switching cost built on value, never data hostage
(all stores exportable by design).
