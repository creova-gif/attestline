# Attestline — Marketing Website Spec

**Status:** Live in the `ui/` app's marketing routes (consolidated 2026-12-23; original static `site/` shipped at M56, removed to end parallel-copy drift) — 8 pages from the 9-artboard spec (install CTA + footer pattern covers OY-0); Paper artboards remain the visual reference
**Evidence:** `ATTESTLINE_PAPER_AUDIT.md` §1 · `ATTESTLINE_BRAND_STRATEGY.md` §4 · `ATTESTLINE_PAPER_WORKSPACE.md` (Wappalyzer scan)
**Claims rule:** every statement below must trace to the capability registry (`ATTESTLINE_DISCOVERY.md` §2) or be labeled *illustrative*.

---

## 1. Positioning & narrative arc

Category line: **product engineering intelligence** — never bare "PM tool."
Narrative: *Product intent → Engineering implementation → Verifiable evidence → Release confidence.*
The site's job is to make a technical PM believe one thing: **every claim is cited to a file and a line.** The demo *is* the argument — show real `attestline drift` output, not a mock.

## 2. Page-by-page spec (Paper p-H-0)

| Artboard | Page | Content spec | Primary CTA |
|---|---|---|---|
| `8P-0` | Hero | Nav (Docs / Changelog / Compare / FAQ / GitHub). H1 `Spec. Verify. Ship.` Sub: "Index what your code declares. Audit every requirement against it. Cite evidence to the line." Live terminal card running a *real* `attestline drift` capture (labeled "actual output"). | Install command block |
| `KU-0` | Features | 3 feature blocks: Contract indexing · Drift audit + citation check · Edge-case checklists. Plus the AI-honesty block: "Generated output is always labeled Generated — unverified." | See docs |
| `15H-0` | How It Works | 4 steps mirroring README commands 1–4: `index` → `drift` → `fix-prd` → ship gate. Each step shows real flags (`--json`, `--sarif`). Diagram in instrumentation style, no illustration. | Run it locally |
| `ZO-0` | Pricing | OSS free (MIT). Team $29/workspace/mo self-serve (Stripe Checkout + portal, cancel at period end); Enterprise custom. Community tier free. Billing shipped in M62 — page updated post-launch. | GitHub / workspace Billing view |
| `OY-0` | Install & Footer | Command block: `pip install attestline` + `attestline index --repo . --json`. Trust signals: MIT, SARIF/Code Scanning, no telemetry in CLI. Footer: GitHub, docs, security policy. | Copy install |
| `X0-0` | Docs | Left sidebar IA (§5), content pane, "On this page" rail. Light theme, `indigo-doc` citation links. | — |
| `X1-0` | Changelog | Entries cite `[REQ-n]` + PR# — changelog *is* a verification artifact. Version badges mono. | — |
| `16C-0` | Comparison | Honest matrix vs Jira/Linear ("they record intent, we verify agreement"), GitHub Code Scanning ("code-only, no spec side"), Cursor/Copilot ("assert vs cite"). No competitor trash-talk; capability rows only. | Install |
| `16D-0` | FAQ | Is it an AI product? (deterministic first, LLM optional behind `attestline[llm]`) · Where does data go? (local-first; server optional) · Pricing status · vs Cursor naming note. | — |

## 3. CTA strategy

| Tier | CTA | Rationale |
|---|---|---|
| Primary | `pip install attestline` copy-block | Install-first, **no forced signup** — matches dev-tool norm; repo is MIT |
| Secondary | GitHub repo + GitHub App manifest flow | `attestline github-app manifest` exists; real path |
| Tertiary | Docs / changelog | Proof-of-rigor for evaluators |

Never: "Book a demo" as the only path, email gate before install, fake live counters.

## 4. "No trackers" differentiator

Wappalyzer scan (24 peers): ad-tech pixels (Meta/LinkedIn/Google Ads) on **Cognition, Devin, LangChain**; PostHog/Vercel Analytics common in dev-tools. Commit publicly: **zero ad-tech, no third-party trackers, no cookies on marketing.** If analytics are added later, self-hosted or privacy-respecting only — and the footer says what runs. For a product that sells *verifiable claims*, a tracker-heavy site is self-refuting.

## 5. Tech stack recommendation

- **Next.js + Tailwind** — dominant in peer scan (17/24) and matches in-repo `ui/` (Next.js 16, React 19); one toolchain, shared token pipeline.
- **Radix/shadcn + Lucide** — near-universal in the scan; keeps component layer boring and accessible.
- Fonts via `next/font` (all four faces are OFL — no license risk).
- Static-first (SSG); docs can be MDX in-repo so changelog entries stay diffable.
- Motion: token ramp only (100/160/240ms); no GSAP/Three.js — restraint is the brand.

## 6. States & empty states

| State | Spec |
|---|---|
| Terminal demo offline/blocked | Static pre-rendered transcript; still labeled "actual output from v0.3.0" |
| Pricing pre-launch | "Planned" badge + waitlist; never a dead checkout |
| Changelog <3 entries | Show all; no filler rows |
| Docs article missing | 404 styled as a drift finding ("this page drifted from the index") — on-voice, honest |
| JS disabled | Site fully readable; terminal card is pre-rendered HTML |

## 7. Forbidden on this site (hard rules)

Fabricated metrics, testimonials, or logos · "10x" · "AI magic" · unlabeled mock output presented as real · accuracy claims without a source · competitor disparagement · countdown/urgency chrome.

## 8. Open items

- Domain undecided — `attestline.com` is occupied by an unrelated product (see `ATTESTLINE_NAMING_RESEARCH.md`); do not promise it in copy.
- `pip install attestline` works only once the PyPI name is claimed (currently unregistered — verified 404); README meanwhile documents the `PYTHONPATH=src python3 -m attestline.cli` path, which the copy block must mirror until launch.
- Copy approval: founder sign-off on pricing-row wording before build.
