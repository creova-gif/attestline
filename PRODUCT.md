# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Two confirmed primary users of the same surface:

- **PMs and engineering leads** who need to know whether shipped code actually matches the spec — they read the same verdicts in plain language in the workspace Status view, without reading diffs.
- **Engineers and AI coding agents** who produce or audit the code — they drive Attestline through the CLI, MCP tool wiring, and CI gates while building.

## Product Purpose

Attestline verifies that shipped code matches the specification it was built against. It extracts spec contracts, indexes the repo, and reports drift, readiness, and audit findings where every claim is cited to an exact file and line. Success means a claim about the codebase can be checked, not trusted — "Generated ≠ verified."

## Positioning

The verifiable-claim mechanism: every finding carries a `file:line` citation and can be independently re-checked; verdicts are deterministic (no LLM in the audit core), so results are reproducible. The same evidence serves both engineering agents and PMs — one source of truth, two reading levels. Local-first: nothing leaves the machine except an explicit, inspectable, opt-in export or authorized submission.

## Operating Context

- `attestline` CLI and `attestline serve` FastAPI service + Next.js workspace UI (`ui/`)
- MCP tool wiring into coding agents: Claude, Codex, Cursor, Gemini, Goose adapters
- CI gates and the weekly benchmark workflow
- PyPI distribution (`pip install attestline`), Apache-2.0
- Deployed marketing/docs surface: `creova-gif.github.io/attestline` (GitHub Pages, `ui/` static export)

## Capabilities and Constraints

- Deterministic indexer + drift core, tamper-evident audit chain, reproducible benchmark harness
- Verdict feedback loop: `verdict` → `--export` → `--submit` (opt-in collection via `POST /v1/feedback/verdicts`)
- Python 3.11+; core deps only pydantic + fastapi; all else optional extras
- No telemetry, no trackers; data portable and exportable by design
- Canonical site URL: `creova-gif.github.io/attestline` (Pages). Sitemap/robots/metadata resolve it via `ui/lib/site.ts`; `NEXT_PUBLIC_SITE_URL` overrides if `attestline-app.vercel.app` (402 pending billing) returns.

## Brand Commitments

- **Name: Attestline** (repo directory predates the name; do not rename from it)
- Voice: scrupulously honest — the site labels its own unverified claims; "no trackers, no cookies" is true
- Taglines: "Spec. Verify. Ship." and "Generated ≠ verified."
- Comparison posture: capability-row honest, explicitly not an issue tracker

## Evidence on Hand

- `benchmarks/agent-arms/` — recorded comparative baseline: equipped agents 70/100 vs manual 10/100 across 3 tasks (qwen3.5; verdict axis limited by model, noted honestly)
- `benchmarks/verdict-collection/` — self-dogfood collection-loop evidence (laboratory tier, not external partner)
- `evals/dataset/` v1.2.0 — 9 sha256-pinned cases across seven product surfaces (drift, telemetry, flags, federation, ticket-sync, schedule, comms)
- `docs/design/ATTESTLINE_DISCOVERY.md` — capability registry backing all site claims

## Product Principles

1. Every claim cited — if a statement can't be traced to `file:line`, it doesn't ship.
2. Honesty is the differentiator — label the lab tier, the model limit, and the unverified claim.
3. One verdict, two readers — PMs and agents consume the same evidence, never divergent data.
4. Local-first and portable — customer data stays put; sharing is explicit, inspectable, revocable.
5. Deterministic core — audits reproduce; LLMs are opt-in extras, never the verdict.
