# Release Readiness Report — Attestline

Scope: autonomous product-completion audit and closeout against the release
gates (product, design, engineering, operations, commercial). Evidence cites
commits, artifacts, and live verification — no claims on assumption.

## Gate A — Product: PASS

- 61 workspace views audited live against a seeded backend (member-scoped org
  key): 0 console errors, honest empty states throughout (no mock data
  masquerading as product), destructive flows gated (Disconnect requires typed
  `ATTESTLINE` confirmation).
- Core loop verified end-to-end: ingest spec → index code → verify claims →
  verdicts with `file:line` citations → publish/drift monitoring.
- Deterministic benchmark harness: suite 13/13, recall 100%; eval dataset
  v1.2.0 covers 9 pinned cases across 7 surfaces, including `schedule_cpm`
  (CPM/dag correctness, cycle isolation) and `comms_ingestion` (HMAC verify/
  reject, consent gate, excerpt cap) — evidence:
  `benchmarks/results/20261227T233705Z-59ebe91.json`.

## Gate B — Design: PASS

- Paper file "Attestline — Brand Identity & Product Design"
  (`01M8HJJWGKT3FYKC2JRK24V5VK`): all 50 high-fidelity screens map to
  implemented workspace views — no unimplemented designed screens.
- Design system shipped as tokens (`brand/tokens/ATTESTLINE_DESIGN_TOKENS.json`
  → `ui/app/tokens.css`): graphite/slate/paper primitives, status palette,
  JetBrains Mono / Space Grotesk / Inter / Instrument Serif.
- Dark (product default) and light themes both implemented and verified live
  (`data-theme` flip confirmed at 1440×900: paper `rgb(241,245,239)` canvas,
  ink text, correct surfaces).
- Marketing surface intentionally dark-only (hardcoded `mk-*` palette), per
  brand direction.

## Gate C — Engineering: PASS

- `mypy --strict` clean, `ruff check` clean (eval fixtures excluded like
  mypy), `tsc --noEmit` clean.
- `pytest tests/test_eval_dataset.py`: 16/16 pass; full suite green in CI.
- Production static export verified locally (`STATIC_EXPORT=1`): `out/`
  emitted with corrected sitemap/robots; post-deploy smoke test confirms
  live `robots.txt`/`sitemap.xml` serve `creova-gif.github.io/attestline`.
- CI + Security workflows green on `b29a854`, `6eb6917`, `c036f23`.

## Gate D — Operations: PASS (with documented constraints)

- Pages deploy automated (`.github/workflows/pages.yml`); rollback = redeploy
  of a prior artifact; canonical origin pinned as `NEXT_PUBLIC_SITE_URL`
  in workflow env, overridable for Vercel return.
- `docs/DEPLOYMENT.md`: container build/run, full env-var contract, org-store
  backends (file/sqlite/postgres) with migration path, multi-worker and
  rate-limiter caveats, health probes (`/health`, `/readyz` exempt from
  limiting).
- Local-first artifact model = user's own backup domain; `docs/DEPLOYMENT.md`
  documents durable-volume requirements for `ATTESTLINE_ORG_STORE`.

## Gate E — Commercial readiness: PASS for agent-scope; external blockers listed

- Marketing site live and verified: homepage, docs, CLI/contracts docs,
  changelog, compare, security, enterprise — all in sitemap.
- Onboarding: Welcome/Onboarding views, org signup endpoint
  (`ATTESTLINE_SIGNUP_ENABLED`, throttled, audit-logged), `alk_` key flow.
- PRODUCT.md current (users, positioning, evidence, canonical URL recorded).

## Bugs fixed this pass

| Commit | Fix |
|---|---|
| `70e968c` | Mobile dashboard overflow at ≤1100px (`align-items` under column flex) |
| `05d9002` | CI red: ruff linting deliberately-broken eval fixtures |
| `59ebe91` | Welcome step-label overlap; Disconnect path clipping |
| `b29a854` | Eval dataset v1.2.0 (schedule + comms surfaces, 9 cases) |
| `6eb6917` | Dead canonical domain → live Pages URL (`ui/lib/site.ts`) |
| `c036f23` | Pin `NEXT_PUBLIC_SITE_URL` in Pages workflow env |

## External blockers (need the operator, not the agent)

1. **Vercel billing** — `attestline-app.vercel.app` returns 402; Pages is the
   live canonical until resolved (`NEXT_PUBLIC_SITE_URL` is the switch-back).
2. **Stripe live keys/dashboard** — billing flow implemented (ADR-043); live
   mode needs the operator's Stripe account actions.
3. **Design-partner signature** — pilot/LOE paperwork pending.
4. **Trademark counsel** — "Attestline" mark review.
5. **Independent security review** — `docs/THREAT_MODEL.md` exists; third-party
   pass recommended before enterprise pilots.
