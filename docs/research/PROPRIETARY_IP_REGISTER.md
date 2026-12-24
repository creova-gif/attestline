# Proprietary IP & Provenance Register — Attestline

**Repository:** `pmcursor` · **License:** Proprietary (CREOVA / Justin Mafie, All Rights Reserved — see `LICENSE`)
**Last audited:** 2026-12-20 · **Review cadence:** every release and any dependency/dataset change

This register is the authoritative record of what Attestline owns, what it
depends on under third-party licenses, and where the open-core boundary lies.
It exists so commercial claims, dataset rights, and redistribution decisions
are always traceable to evidence — never asserted from memory.

## 1. Owned IP (proprietary, first-party)

| Asset | Location | Provenance | Notes |
| :--- | :--- | :--- | :--- |
| Deterministic contract indexer | `src/attestline/indexer.py`, `_multistack_indexer.py` | Authored in-repo | AST/regex extraction over Pydantic, Zod, OpenAPI, SQL, Next.js, Prisma, GraphQL, telemetry events, feature flags |
| Drift & verification engine | `src/attestline/drift.py`, `verification.py` | Authored in-repo | `file:line` citation resolution, fabrication detection, `fix_prd_markdown` |
| Evidence-chain data model | `src/attestline/artifacts.py`, `models.py` | Authored in-repo | SRC→INS→OPP→REQ→RMP→REL→EXP→DEC artifact kinds + link freshness |
| Tamper-evident audit log | `src/attestline/audit_log.py` | Authored in-repo | sha256 hash chain, rotation anchors, torn-tail recovery, checkpoint verification, sink-side secret redaction |
| Versioned benchmark corpus | `evals/dataset/` | Authored in-repo | `manifest.json` declares `dataset_version`, sha256-pinned case trees, per-case `provenance{source,license,data_rights}` |
| Finding-verdict taxonomy | `src/attestline/feedback.py` | Authored in-repo | Opt-in outcome labels + exception categories; leaves the machine only via explicit `verdict --export` or authorized `verdict --submit` to a designated endpoint |
| Benchmark & eval harness | `src/attestline/benchmarks.py`, `eval_runner.py`, `eval_dataset.py`, `agent_bench.py` | Authored in-repo | Schema-versioned run artifacts, environment tiers, `--fail-on-regression` CI gate |
| Keelway handoff client | `src/attestline/handoff.py` | Authored in-repo | MCP `tools/call` dispatch, receipt classification incl. `isError → gateway_error` |
| Product workspace (UI) | `ui/` | Authored in-repo | Next.js workspace views (dashboard, drift findings, verify, billing, federation, API access) |
| Brand & design system | `brand/`, `ui/` marketing routes, Paper file `01M8HJJWGKT3FYKC2JRK24V5VK` | Authored in-repo | Tokens, components, marketing site, pitch deck |

## 2. Third-party runtime dependencies

All dependencies are permissive-licensed; no GPL/AGPL contamination of the
distributed CLI or service. Verified against `pyproject.toml`.

| Package | License | Scope | Obligation |
| :--- | :--- | :--- | :--- |
| pydantic | MIT | core | retain notice |
| fastapi | MIT | core | retain notice |
| uvicorn | BSD-3-Clause | `server` extra | retain notice |
| anthropic | MIT | `llm` extra | retain notice; API keys are user-supplied |
| google-cloud-bigquery | Apache-2.0 | `bigquery` extra | retain notice + LICENSE |
| PyJWT | MIT | `github-app` extra | retain notice |
| psycopg | LGPL-3.0 | `postgres` extra | **LGPL — dynamic linking only; ship `psycopg[binary]`, never a patched copy; document source offer if distributing binaries** |
| tree-sitter grammars (bundled, if any) | MIT/varies | indexer | verify per-grammar license before vendoring |

Dev/test-only deps (pytest, ruff, mypy, httpx) are not distributed.

## 3. Open-core boundary

- **Source-available core:** the CLI, indexer, drift engine, audit log, MCP
  server, artifact stores, and eval harness ship in this repository under the
  CREOVA proprietary license. `pip install attestline` installs under that
  license; it is not Apache-2.0.
- **Commercial plane:** org registry, SSO/OIDC, billing entitlements
  (`billing.py`), Postgres backends, and the hosted data plane are the
  commercial tier. Nothing in the open CLI phones home; the data plane is
  opt-in via `ATTESTLINE_ORG_STORE`/API env vars.
- **Customer data:** artifacts, verdicts, and audit logs persist locally or in
  the customer's configured store. The unified `attestline export` bundle
  guarantees portability — switching value must be earned, never hostage.

## 4. Data rights & dataset provenance

- `evals/dataset/` cases carry `provenance{source,license,data_rights}` in the
  manifest; `attestline.eval_dataset` verifies every case tree against pinned
  sha256 hashes, so silent corpus edits are detected in CI.
- `attestline verdict` labels are user-owned, stored locally at `0600`, and
  only shared when the user explicitly exports them or submits them via
  `verdict --submit` to an endpoint they name. `POST /v1/feedback/verdicts`
  accepts only the schema-versioned export document and persists it
  org-partitioned at `0600`; `GET /v1/feedback/verdicts` returns the
  submitting org's own records so the partner can verify what was shared.
- **No customer data is used for training or shared datasets without explicit
  authorization** — the standing rule in `AGENTS.md` and
  `docs/research/RESEARCH_AGENDA.md`.

## 5. Marks & external claims

- "Attestline" wordmark/product name — CREOVA; no registry filing recorded yet.
- Credential prefixes `alk_`/`als_`/`alpre_` are Attestline-namespaced.
- Benchmark claims in docs cite recorded artifacts under `benchmarks/results/`
  with environment tiers (`synthetic`/`laboratory`/`pilot`/`production`) —
  methodology in `docs/evaluation/EVALUATION_METHODOLOGY.md`.

## 6. Open items

- [ ] Trademark review for the Attestline mark before commercial launch
- [x] `NOTICE` file aggregating third-party license texts for the PyPI distribution — root `NOTICE` covers all declared deps (core + every extra) and ships in the wheel via `license-files`
- [x] psycopg LGPL compliance check on the packaged wheel (dynamic link audit) — resolved: `psycopg[binary]` is an optional `postgres` extra resolved by pip at install time; attestline never vendors, links, or redistributes psycopg/libpq (guarded optional import in `src/attestline/pg_artifacts.py`). No LGPL obligations attach to the attestline wheel; finding documented in `NOTICE`
- [x] Design-partner data-sharing agreement template (verdict exports, telemetry) — `docs/partners/DATA_SHARING_AGREEMENT.md` (pending counsel review before partner use)
