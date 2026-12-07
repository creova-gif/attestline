# Attestline — Competitive & Landscape Research

**Status:** Research — Paper p-3-0 `BA-0` (brand research artboard) + 24-site Wappalyzer scan (per `ATTESTLINE_PAPER_WORKSPACE.md`) + registry-grounded positioning
**Claims rule:** competitor notes are public-surface observations; no private metrics asserted.

---

## 1. Landscape — who owns what

| Category | Players | What they track | Gap they leave |
|---|---|---|---|
| PM/intent tools | Linear, Jira, Productboard | Intent: tickets, roadmaps, requirements — **recorded, not verified** | No check that shipped code still matches the record |
| Docs/spec tools | Notion, Confluence | Narrative intent | Zero code coupling; specs rot silently |
| Eng intelligence | GitHub (Advanced Security/Code Scanning), CodeRabbit, SonarQube, Swarmia, Jellyfish | Implementation: code quality, review, velocity | Code-side only; no spec-side truth to compare against |
| AI dev tools | Cursor, Claude Code, Devin, Factory | Implementation: **generate** code fast | Agents assert; nothing proves assertions — and faster codegen accelerates spec drift |
| Flags/config | LaunchDarkly (Statsig, Unleash indexed by us) | Rollout state | Flags only, narrow slice of intent-vs-code |
| New same-name entrant | attestline.com — "Product Investment Intelligence" (FathomKey) | Product *investment* decisions | Decision-governance, not code-verification — but name/category confusion is real (see `ATTESTLINE_NAMING_RESEARCH.md`) |

## 2. Positioning map (intent ↔ implementation × record ↔ verify)

```
            RECORD                          VERIFY
INTENT   Jira · Linear · Productboard    ┌───────────┐
         Notion · Productboard            │ Attestline  │  ← alone
         attestline.com (decisions)         └───────────┘
IMPL.    GitHub · Swarmia · Jellyfish   SonarQube · CodeRabbit
         Cursor · Devin · Factory       LaunchDarkly (flags)
```

**Attestline occupies the empty quadrant-junction:** spans intent↔implementation, and *verifies* rather than records or generates. Every competitor would need to build both halves of the loop — contract indexer + spec system + citation verifier — which no one ships today.

## 3. Defensible experience

The Living PRD — a spec that continuously audits itself. Closest adjacents: Linear's "triage" (workflow, no code truth), CodeRabbit (code truth, no spec), LaunchDarkly (one contract type). **The moat is the loop, not any single feature.**

## 4. Wappalyzer scan — measured findings (24 dev-tool/AI-peer sites)

| Finding | Count | Implication |
|---|---|---|
| Next.js + Tailwind | 17/24 | Build marketing on the same — boring is correct |
| Radix/shadcn/Base UI component layer | widespread | Use it; don't invent a component stack |
| PostHog / Vercel Analytics | common in dev-tool set | Acceptable privacy-lite option if analytics needed |
| **Ad-tech (Meta Pixel, LinkedIn, Google Ads)** | **on Cognition, Devin, LangChain sites** | **"No trackers" is a real, verifiable differentiator** — peers demonstrably run pixels |
| Sanity CMS | ×4 | Headless-CMS option if marketing scales; overkill now |
| Lucide icons | near-universal | Adopt; matches our geometric 1.5px icon spec |
| GSAP/Three.js-heavy | several | Motion restraint differentiates — we stay at 100–240ms |

## 5. Visual-language differentiation

| Competitor | Visual language | Attestline contrast |
|---|---|---|
| Linear | Dark, purple-blue gradients, glow | Graphite + single phosphor accent, zero glow |
| Cursor (Anysphere) | Soft purple gradients, rounded | Sharp hairlines, terminal green, technical annotation — deliberately non-Cursor |
| GitHub | Blue, utilitarian light | Dark-first, citation-pill signature |
| SonarQube/CodeRabbit | Enterprise dashboards, badge-heavy | Evidence cards + `file:line` pills, not scoreboard chrome |
| Devin/Cognition | Editorial dark + agent framing | No agent mascot; deterministic instrument aesthetic |
| Jira/Atlassian | White SaaS, blue | Dark-first technical grid |
| attestline.com (PII) | Light enterprise-consulting surface | Dark engineering instrument — *visually separable, name isn't* |

**Differentiation verdict:** the graphite+phosphor+footnote system reads distinct from every neighbor — precision-instrument vs. gradient-SaaS.

## 6. White-space conclusion

- **Category white space:** spec↔code verification is unclaimed; every adjacent tool assumes the spec or assumes the code. Attestline's claim — "cites it, doesn't assert it" — has no direct incumbent.
- **Messaging white space:** "no trackers / evidence-verified marketing" is provable against peers running pixels.
- **Naming is the weak flank, not positioning:** two live same-name/adjacent products plus Cursor-adjacency mean the *position* is defensible but the *name* is contested — see naming doc.
- **Honest caution:** AI dev tools (Devin, Factory, Cursor agents) generate code faster than specs update — that's our tailwind *and* their potential expansion path. Ship the loop before they notice it.
