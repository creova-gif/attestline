# Attestline

[![CI](https://github.com/creova-gif/attestline/actions/workflows/ci.yml/badge.svg)](https://github.com/creova-gif/attestline/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)
[![Version](https://img.shields.io/badge/version-v0.7.0-blue.svg)](CHANGELOG.md)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![Coverage >= 80%](https://img.shields.io/badge/coverage-%3E%3D80%25-brightgreen.svg)](.github/workflows/ci.yml)

Attestline checks product requirements documents against repositories. It indexes Pydantic models, Zod schemas, Prisma schemas (`.prisma`), GraphQL schemas (`.graphql`/`.gql`), FastAPI routes, Next.js App Router routes, OpenAPI specs, SQL DDL tables, and architecture decision records. It also indexes telemetry events for PostHog, Vercel Analytics, Langfuse, and BigQuery, then flags contract drift and fabricated `file:line` citations.

Attestline is verification infrastructure for agent-driven product teams — built for a hybrid audience. Coding agents, CI, and handoff gateways drive it through the CLI, MCP server, FastAPI surface, and GitHub Action; product managers read the same verdicts as plain-language answers in the workspace **Status** view — *is the spec still true, what changed, where did each requirement go, what shipped*. The deterministic core produces verdicts agents can act on and humans can audit; every claim resolves to a file and a line, or it is flagged as fabricated.

```mermaid
flowchart LR
    PRD["PRDs (Markdown)"] --> Indexer["AST & Contract Indexer"]
    Tickets["Linear & Jira Tickets"] --> Indexer
    Diffs["Git Diffs"] --> Indexer

    Indexer --> Drift["Drift Audits"]
    Indexer --> Checklist["Edge-Case Checklists"]
    Indexer --> Flags["Feature Flag Checks"]
    Indexer --> Release["Release Notes"]

    Drift --> Outputs["MCP / FastAPI / GitHub Action"]
    Checklist --> Outputs
    Flags --> Outputs
    Release --> Outputs
```

## The verification line

Attestline is one product in the Sorvex Labs verification line — tools that make claims about software provable:

- **Attestline** — prove the code matches *what was specified*: spec↔code verification, every claim cited to a `file:line`.
- **[keelway-verify](https://github.com/creova-gif/keelway)** — prove what AI agents *did*: signed run bundles, tool calls, approvals, and verify outcomes, gated in CI.

Both are built on the same evidence spine: Merkle-chained, DLP-redacted run records.

## Architecture and adapted patterns

Attestline adapts plugin packaging and CLI conventions from [`cursor/plugins`](https://github.com/cursor/plugins) and workflow gates from [`garrytan/gstack`](https://github.com/garrytan/gstack).

| Source | Upstream file | Attestline file |
|:---|:---|:---|
| `cursor/plugins` | `schemas/plugin.schema.json` and `scripts/validate-plugins.mjs` | [.cursor-plugin/plugin.json](.cursor-plugin/plugin.json), [.claude-plugin/plugin.json](.claude-plugin/plugin.json), and [src/attestline/plugin_validator.py](src/attestline/plugin_validator.py) |
| `cursor/plugins` | `cli-for-agent/skills/cli-for-agents/SKILL.md` | [src/attestline/cli.py](src/attestline/cli.py) |
| `cursor/plugins` | `agent-compatibility/README.md` | `SpecAlignmentScore` in [src/attestline/drift.py](src/attestline/drift.py) |
| `garrytan/gstack` | `office-hours/SKILL.md` | [skills/pm-office-hours/SKILL.md](skills/pm-office-hours/SKILL.md) |
| `garrytan/gstack` | `spec/SKILL.md` | [skills/pm-spec/SKILL.md](skills/pm-spec/SKILL.md) |
| `garrytan/gstack` | `review/SKILL.md` and `ship/SKILL.md` | [skills/pm-drift/SKILL.md](skills/pm-drift/SKILL.md) and [skills/pm-ship-readiness/SKILL.md](skills/pm-ship-readiness/SKILL.md) |

## Run the CLI

1. Index repository contracts into JSON.
	```bash
	PYTHONPATH=src python3 -m attestline.cli index --repo . --json
	```
2. Audit a PRD for schema, route, and telemetry drift plus fabricated `file:line` citations (pass `--sarif` for SARIF 2.1.0 output compatible with GitHub Code Scanning).
	```bash
	PYTHONPATH=src python3 -m attestline.cli drift --prd PROJECT_SPEC.md --repo . --md
	```
3. Repair shifted `file:line` citations and mismatched field types in a PRD. Pass `--write` to apply changes.
	```bash
	PYTHONPATH=src python3 -m attestline.cli fix-prd --prd PROJECT_SPEC.md --repo . --dry-run
	```
4. Map a git diff to impacted contracts and PRD references.
	```bash
	PYTHONPATH=src python3 -m attestline.cli pr-impact --prd PROJECT_SPEC.md --repo . --base main
	```
5. Generate an interactive split-pane HTML spec canvas (supports an optional `EdgeCaseChecklist` inspector pane in `web/canvas.py`, with WCAG 2.1 AA landmarks, skip-to-workspace navigation, `:focus-visible` rings, and live filter announcements).
	```bash
	PYTHONPATH=src python3 -m attestline.cli canvas --prd PROJECT_SPEC.md --repo . --output canvas.html
	```
6. Validate the Cursor and Claude plugin manifests.
	```bash
	PYTHONPATH=src python3 -m attestline.cli validate-plugin --repo .
	```
7. Run the evaluation benchmark.
	```bash
	PYTHONPATH=src python3 -m attestline.cli eval --json
	```
8. Audit a Linear or Jira ticket against repository contracts.
	```bash
	PYTHONPATH=src python3 -m attestline.cli ticket-sync --id ENG-42 --title "Add auth" --body-file ticket.md --repo .
	```
9. Generate a codebase-cited edge-case checklist from repository contracts and an optional PRD.
	```bash
	PYTHONPATH=src python3 -m attestline.cli checklist --repo . --prd PROJECT_SPEC.md
	```
10. Start the FastAPI server locally (requires `attestline[server]`).
	```bash
	PYTHONPATH=src python3 -m attestline.cli serve --host 127.0.0.1 --port 8000
	```
11. Synthesize diff-grounded release notes and a PRD scope coverage matrix.
	```bash
	PYTHONPATH=src python3 -m attestline.cli release-notes --prd PROJECT_SPEC.md --repo . --base main --version v0.1.0
	```
12. Start the MCP server for Cursor/Claude MCP integration (configured via [.mcp.json](.mcp.json)), exposing 8 tools (`attestline_index`, `attestline_drift`, `attestline_checklist`, `attestline_ticket_sync`, `attestline_release_notes`, `attestline_flags`, `attestline_semantic_audit`, `attestline_telemetry_verify`).
	```bash
	PYTHONPATH=src python3 -m attestline.cli mcp
	```
13. Extract feature flags or audit PRD flag & rollback coverage against a repository.
	```bash
	PYTHONPATH=src python3 -m attestline.cli flags --repo . --prd PROJECT_SPEC.md
	```
14. Index and merge contracts across multiple repositories into a unified federated `RepoMap` (optionally auditing a PRD).
	```bash
	PYTHONPATH=src python3 -m attestline.cli federate --repos api=./backend web=./frontend --prd PROJECT_SPEC.md
	```
15. Verify observed runtime telemetry samples (`JSON` array or `NDJSON`) against indexed `TelemetryContract` definitions.
	```bash
	PYTHONPATH=src python3 -m attestline.cli telemetry-verify --repo . --events-file events.json
	```
	Or fetch live samples from a telemetry source instead of a file. Langfuse uses `LANGFUSE_HOST`/`LANGFUSE_PUBLIC_KEY`/`LANGFUSE_SECRET_KEY`; BigQuery uses `ATTESTLINE_BQ_PROJECT`/`ATTESTLINE_BQ_DATASET`/`ATTESTLINE_BQ_TABLE` and requires `attestline[bigquery]` plus Application Default Credentials:
	```bash
	PYTHONPATH=src python3 -m attestline.cli telemetry-verify --repo . --source langfuse --limit 200
	PYTHONPATH=src python3 -m attestline.cli telemetry-verify --repo . --source bigquery
	```
16. Compute an organization alignment summary across contracts, feature flags, drift, scope coverage, and edge-case checklists.
	```bash
	PYTHONPATH=src python3 -m attestline.cli dashboard --repo . --prd PROJECT_SPEC.md
	```
17. Run environment, plugin, and configuration diagnostics.
	```bash
	PYTHONPATH=src python3 -m attestline.cli doctor --repo .
	```
18. Drive the installable GitHub App flow: emit a creation manifest (POST it to `https://github.com/settings/apps/new`), exchange the redirect `code` for app credentials, and mint installation tokens (requires `attestline[github-app]` plus `ATTESTLINE_GITHUB_APP_ID` and `ATTESTLINE_GITHUB_APP_PRIVATE_KEY`/`_PATH`). When the app is configured, `attestline serve` also runs pull-request automation: on `pull_request` events (`opened`, `synchronize`, `reopened`, `ready_for_review`), `merge_group` `checks_requested` (merge queues), and `check_run` `rerequested` (the Re-run button) it downloads the head-SHA tarball, indexes it, computes drift against the repo's spec (checked at `ATTESTLINE_PRD_PATH` candidates: `PROJECT_SPEC.md`, `PRD.md`, `docs/PRD.md`, `.attestline/prd.md`), and posts a GitHub check run on the head commit. Failing runs also upsert a `<!-- attestline-drift -->` comment on the PR with findings and remediation (`ATTESTLINE_GITHUB_APP_PR_COMMENTS=0` disables). Disable automation with `ATTESTLINE_GITHUB_APP_AUTO_RUN=0`; point at GitHub Enterprise with `ATTESTLINE_GITHUB_API_BASE`.
	```bash
	PYTHONPATH=src python3 -m attestline.cli github-app manifest --webhook-url https://pm.example.com/v1/webhooks/github
	PYTHONPATH=src python3 -m attestline.cli github-app convert --code <redirect-code>
	PYTHONPATH=src python3 -m attestline.cli github-app token --installation-id 12345
	```
19. Launch the interactive Next.js split-pane UI in `ui/` (Living PRD + repository contracts over the FastAPI backend; see `ui/README.md`).
	```bash
	cd ui && npm install && ATTESTLINE_API_URL=http://localhost:8000 npm run dev
	```
18. Publish a drift report or comment to GitHub PRs, Linear issues, or Jira issues (supports `--dry-run`).
	```bash
	PYTHONPATH=src python3 -m attestline.cli publish --provider github --target owner/repo#42 --body-file report.md --dry-run
	```
19. Summarize a drift audit into a PM-facing narrative — Claude-powered when `attestline[llm]` and `ANTHROPIC_API_KEY` are configured, deterministic template otherwise. Ship recommendation and risk lists are always computed deterministically.
	```bash
	PYTHONPATH=src python3 -m attestline.cli summarize --prd PROJECT_SPEC.md --repo .
	```

## FastAPI Server & GitHub Action

Install the optional server dependencies before running `serve` or starting [api/server.py](api/server.py), or build the production container image using [Dockerfile](Dockerfile) (see [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)):

```bash
pip install 'attestline[server]'
```

Claude-powered summaries (optional; falls back to a deterministic template when absent):

```bash
pip install 'attestline[llm]'
export ANTHROPIC_API_KEY=...
```

For local container development, copy [.env.example](.env.example) to `.env` and start the server with Docker Compose:

```bash
cp .env.example .env
docker compose up --build
```

### Configuration

- `ATTESTLINE_API_TOKEN`: Bearer token for API authentication. Required when binding `serve` to a non-loopback host (anything other than `127.0.0.1`, `localhost`, or `::1`).
- `ATTESTLINE_ORG_STORE`: Path to the multi-tenant org registry JSON (default `.attestline/orgs.json` for the `attestline orgs` CLI). When set on the server, per-org API keys (`alk_...`) authenticate alongside `ATTESTLINE_API_TOKEN` and bind an `org_id` to the request — with per-tenant rate-limit buckets, an org-scoped index cache, and admin-registered `workspace_roots` gating which repos each org can reach, and `403` on admin-only endpoints (`/v1/cache/clear`, `/v1/github-app/*`).
- `ATTESTLINE_WEBHOOK_SECRET`: HMAC secret used to verify incoming GitHub webhook signatures.
- `ATTESTLINE_LINEAR_WEBHOOK_SECRET`: HMAC-SHA256 secret used to verify incoming Linear webhook signatures (`Linear-Signature`).
- `ATTESTLINE_JIRA_WEBHOOK_SECRET`: HMAC-SHA256 secret used to verify incoming Jira webhook signatures (`X-Hub-Signature`); falls back to Bearer `ATTESTLINE_API_TOKEN` when unset.
- `ATTESTLINE_RATE_LIMIT_PER_MIN`: Per-client request rate limit per minute (returns HTTP `429 Too Many Requests` with `Retry-After` when exceeded; `/health` and `/readyz` probes are exempt).
- `ATTESTLINE_TRUST_PROXY`: Opt-in flag to resolve client IP addresses from `X-Forwarded-For` for rate limiting behind trusted reverse proxies (disabled by default).
- `ATTESTLINE_CORS_ORIGINS`: Comma-separated list of allowed CORS origins for the FastAPI server (CORS middleware is disabled when unset).
- `WEB_CONCURRENCY`: Number of Uvicorn worker processes.

### Endpoints

- `GET /health`
- `GET /readyz` (readiness probe with cached repo count)
- `GET /v1/whoami` (resolve the presented credential — admin token, org key + `org_id`, or open)
- `GET /metrics` (Prometheus-format request and repo cache metrics; admin-only when auth is configured)
- `POST /v1/cache/clear` (clear cached repository indexes)
- `POST /v1/drift/audit`
- `POST /v1/webhooks/github`
- `POST /v1/webhooks/linear` (`Linear-Signature` HMAC-SHA256, `ATTESTLINE_LINEAR_WEBHOOK_SECRET`)
- `POST /v1/webhooks/jira` (`X-Hub-Signature` HMAC-SHA256 via `ATTESTLINE_JIRA_WEBHOOK_SECRET` or Bearer `ATTESTLINE_API_TOKEN`)
- `POST /v1/tickets/audit`
- `POST /v1/checklist`
- `POST /v1/canvas`
- `POST /v1/release-notes`
- `POST /v1/flags/audit`
- `POST /v1/telemetry/verify`
- `POST /v1/index`
- `GET /v1/github-app/manifest`
- `POST /v1/github-app/manifest/conversions`
- `POST /v1/github-app/installations/{installation_id}/token`
- `POST /v1/publish` (publish comments to GitHub PRs, Linear issues, or Jira issues)
- `GET /v1/dashboard`

### Composite GitHub Action

Use [.github/actions/attestline-drift/action.yml](.github/actions/attestline-drift/action.yml) in CI workflows to run automated drift and PR impact checks on pull requests. It supports `step-summary` (default `"true"`) to write the Markdown drift report to `GITHUB_STEP_SUMMARY` and `checklist` (default `"false"`) to append a codebase-cited edge-case checklist. Set `semantic-audit: "true"` to additionally judge each normative spec claim against code evidence — set `ANTHROPIC_API_KEY` as a step env for LLM verdicts (the run is deterministic evidence-only without it), and `semantic-fail-on-missing` (default `"true"`) fails the step when the spec describes behavior the code does not implement.

## Evaluation results

Run `PYTHONPATH=src python3 -m attestline.cli eval --json` to execute [src/attestline/eval_runner.py](src/attestline/eval_runner.py) against the seeded FastAPI and Pydantic fixture. The fixture contains 5 contract mismatches and 2 fabricated citations. For throughput and latency benchmarking, run [evals/benchmark.py](evals/benchmark.py) (`run_performance_benchmark`).

| Metric | Target | Result |
|:---|:---|:---|
| Schema and route mismatch recall | `>= 85.0%` | `100.0%` (`5/5`) |
| Unflagged fabricated file citations | `0` | `0` (`2/2` caught) |
| Plugin manifest and component check | `VALID` | `VALID` (`6/6` files) |

## Install the plugin in Cursor

Link this repository into your local Cursor plugins folder:

```bash
mkdir -p ~/.cursor/plugins/local
ln -sfn "$(pwd)" ~/.cursor/plugins/local/attestline
```

## Contributing

Contributions are welcome! See [CONTRIBUTING.md](CONTRIBUTING.md) for local setup, quality gates, and the pull request workflow, and [SECURITY.md](SECURITY.md) for vulnerability reporting. Attestline is Apache-2.0 open source. See [LICENSE](LICENSE).

## References

- [Product specification](PROJECT_SPEC.md)
- [ADR-001 on AST contract indexing](docs/adr/001-contract-first-repo-indexing.md)
- [ADR-002 on plugin and skill architecture](docs/adr/002-cursor-plugin-and-gstack-skill-architecture.md)
- [Roadmap](docs/ROADMAP.md)
- [API reference](docs/API_REFERENCE.md)
- [Deployment guide](docs/DEPLOYMENT.md)
- [Security policy](SECURITY.md)
- [Engineering standards](AGENTS.md) and [threat model](docs/THREAT_MODEL.md)
