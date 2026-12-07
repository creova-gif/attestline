# Attestline — Brand Strategy & Positioning

**Status:** Concept exploration — awaiting approval
**Depends on:** `ATTESTLINE_DISCOVERY.md` (capability registry is the ground truth for all claims)

---

## 1. Core strategy

| Element | Definition |
|---|---|
| **Purpose** | Make product intent verifiable against engineering reality. |
| **Mission** | Give product teams a workspace where every requirement is backed by code-grounded evidence — or visibly flagged when it isn't. |
| **Vision** | A world where "the spec says X" and "the code does X" are the same sentence. |
| **Category** | Product Engineering Intelligence — the product-to-code alignment platform. |
| **Promise** | Every claim about your product, cited to a file and a line. |
| **Archetype** | The Auditor (Sage × Ruler): precise, calm, incorruptible by narrative. |
| **Personality** | Precise, evidence-driven, quietly confident, technical without being cold. Never breathless, never "AI magic." |
| **Values** | Evidence over assertion · Citations over summaries · Explicit uncertainty over confident guess · One platform, not ten dashboards |

**The one-line story:** Product intent → Engineering implementation → Verifiable evidence → Release confidence.

## 2. Differentiation (defensible, grounded in the registry)

Attestline is **not** a project manager (Jira/Linear), **not** a docs tool (Notion), **not** a code assistant (Cursor/Copilot), and **not** an observability platform (LangSmith). It occupies the unclaimed junction:

> **PM tools track *intent*. Engineering tools track *implementation*. Attestline is the verification layer that proves — with `file:line` citations — whether the two still agree.**

Defensible experience: **the Living PRD** — a spec that continuously audits itself against indexed contracts and shows its own evidence. Competitors would need both a PRD system *and* a contract indexer *and* a citation verifier; each exists separately, nobody ships the loop.

## 3. Positioning statement

*For technical PMs, founders, and engineering leads at software companies whose specs drift from shipped code, **Attestline** is the product-to-code alignment platform that verifies every requirement against indexed repository contracts — unlike project trackers that record intent and AI assistants that assert it, Attestline cites it.*

## 4. Messaging hierarchy

**North-star tagline (Direction A register):**
- `Spec. Verify. Ship.`
- `From product intent to engineering truth.`
- `Know what's specified. Verify what's built.`
- `Your PRD should know what your code knows.`

**Supporting claims (all registry-backed):**
- Index what your code actually declares — models, routes, schemas, telemetry, ADRs.
- Catch drift before review does — mismatched fields, dead citations, missing flags.
- Zero fabricated citations is a test, not a slogan — our eval suite enforces it.
- Works where engineering works — CLI, GitHub Action, MCP, IDE plugins.

**Forbidden in brand voice:** "AI-powered magic," unverifiable accuracy claims, fabricated testimonials, "10x," chatbot-first framing.

## 5. Audience-specific messaging

| Audience | Their pain | Our line |
|---|---|---|
| Product managers | Specs rot the day after sign-off | "The PRD that audits itself." |
| Technical PMs | Drowning in schema diffs and stale docs | "Evidence, not archaeology." |
| Founders | Can't tell if the product matches the pitch | "See what you actually shipped." |
| Engineering managers | Requirement surprises land at review time | "Drift surfaces before the PR does." |
| Engineers | "The spec said X" — no it didn't | "Every claim cited to a line of code." |
| CTOs | Release risk is tribal knowledge | "Release readiness, computed." |
| AI-native teams | Agents write code faster than specs update | "Your agents drift too. We measure it." |
| QA | Edge cases live in someone's head | "Checklists generated from the code itself." |
| Enterprise | Audit trails for compliance | "Verification history with citations." |
| Indie developers | No PM to keep specs honest | "A PM's rigor, minus the PM." |

## 6. Brand narrative (long form, ~90 words)

Software drifts. A PRD is written, engineering builds, and somewhere in between the truth forks — a field renamed, a route dropped, a flag forgotten. Nobody notices until a customer does. Attestline closes that gap continuously: it indexes the contracts your code actually declares, audits every requirement against them, and cites its evidence to the exact file and line. Not summaries. Not confidence scores without receipts. Citations. Product clarity. Engineering evidence. Release confidence.

## 7. Naming architecture (proposal, not approved)

One platform, named capabilities — avoid product fragmentation:

- **Attestline** (the platform; wordmark lowercase `attestline` in product contexts)
- **Verify** — drift audits + citation checks (the engine; also the verb)
- **Canvas** — the split-pane spec workspace (matches existing `canvas` naming)
- **Ship** — release readiness, gates, notes
- **Index** — contract indexing + repo federation
- **Connect** — GitHub/Linear/Jira integrations
- CLI/API keep `attestline` verbatim.

Do **not** launch subproduct logos. One symbol, capability names set in the wordmark face.

## 8. Competitive position (map sketch)

Axes: *intent ↔ implementation* (x), *record ↔ verify* (y).

- Jira/Linear/Notion/Productboard: intent + record (upper-left).
- GitHub/SonarQube/CodeRabbit: implementation + verify, code-only (lower-right).
- Cursor/Copilot/Devin: implementation + generate.
- LaunchDarkly: implementation + verify, flags only.
- **Attestline alone at the junction: spans intent↔implementation, and verifies rather than records.**

Detail in `ATTESTLINE_COMPETITOR_DESIGN_RESEARCH.md` (to be written in Sprint 02).

## 9. Brand risk register

| Risk | Severity | Mitigation |
|---|---|---|
| Name confusion with Cursor (Anysphere) | High | Naming research; lean into "PM" ownership; visual identity deliberately non-Cursor (no purple, no their glyph geometry) |
| "PM" reads as Project Management | Medium | Category line must always pair: "product engineering intelligence," never bare "PM tool" |
| Overclaiming accuracy | High | Every metric in UI/marketing must cite a data source; label illustrative data |
| AI-washing | Medium | Deterministic verification is the lead story; AI is a supporting actor |
