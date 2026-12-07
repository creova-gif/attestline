# Execution Intelligence Moat — Strategic Initiative

**Status:** Direction approved by product owner; phased build-out pending.
**Goal:** Transform Attestline from a spec-vs-code drift tool into an AI-native
project *execution intelligence* platform — differentiated by accumulated
execution knowledge, predictive intelligence, and verified outcomes that
generic task-management competitors cannot immediately reproduce.

## Competitive frame

Researched set: Linear, Jira, Asana, ClickUp, Monday.com, Motion, and emerging
AI PM tools. None combine a verified code/spec evidence layer with project
execution history. Attestline's wedge is that it already indexes the *engineering
substrate* (contracts, requirements, ADRs, drift findings) — the execution
graph can be grounded in demonstrable facts rather than self-reported status.

## Capability map (initiative → existing foundation → gap)

| # | Capability | Existing foundation | Gap to build |
|---|------------|--------------------|--------------|
| 1 | Project execution graph (objectives → tasks → deps → requirements → decisions → people → repos → outcomes) | `RepoMap` contracts, Living PRD requirements, ADRs, `OrgDashboardSummary`, federation aliases | Entity/link model + graph store; join tickets (`tickets.py`) to requirements |
| 2 | Evidence-backed risk prediction calibrated on outcomes | `DriftReport`, `ReleaseNotesReport`, gate checklist verdicts, audit-run history (`run_history.py`) | Outcome labels (did the release ship? did drift regress?), calibration dataset, scoring model |
| 3 | Scheduling, dependency analysis, resource allocation, critical path | Ticket audit (`audit_ticket_against_repo`), edge-case checklists, scope coverage | Dependency extraction from PRD/tickets, CPM solver, allocation view |
| 4 | Persistent organizational decision memory w/ source attribution | ADR indexer (status, citations), `fix_prd` repair trail, audit log | Decision records store, supersession links, retrieval in agent workflows |
| 5 | Deep integrations (GitHub, comms, docs, calendar, eng workflow) | GitHub App (manifest/token/webhooks/PR automation), Linear/Jira publish + ticket audit, MCP server, plugin manifests | Slack/Notion/calendar connectors; comms ingestion with consent |
| 6 | Verification layer: reported vs demonstrable progress | Drift findings, `/v1/repo/file` evidence, verification history, gate checklist | Progress-claim detector (ticket says done → contract actually exists/cited) |
| 7 | Execution playbooks that improve via verified usage | `agent/run` workflows (release-check, spec-review) | Playbook store, outcome feedback loop, per-org learned adjustments |
| 8 | Privacy-preserving benchmarks / delivery intelligence | Org-scoped audit runs, alignment scores | Opt-in cohort aggregation, k-anonymity floor, differential-privacy export |

## Pricing & measurement

- Price on **organizational execution value** (repos monitored, verified
  outcomes, seats not required for read-only stakeholders) — not per-collaborator.
- North-star metrics: delivery accuracy (predicted vs actual), planning-time
  reduction, admin-effort reduction, dependency-detection rate, prediction
  calibration (Brier/log-loss on risk scores), logo retention.
- **Data portability:** export RepoMap, reports, decision memory, and audit
  history as open formats (JSON/Markdown/SARIF). No proprietary lock-in formats.

## Sequencing (proposed)

1. **Verification layer (6)** — cheapest, builds on existing evidence infra;
   makes every other claim trustworthy.
2. **Execution graph (1)** — the data model everything else joins to.
3. **Decision memory (4)** — ADRs already indexed; needs persistence + links.
4. **Risk prediction (2)** — requires outcome labels; starts once (1)/(6) emit them.
5. **Scheduling/CPM (3), playbooks (7), benchmarks (8)** — follow once the graph
   and outcome data exist.

## Guardrails

- Preserve the approved Paper UI/UX — new capabilities land as views/sections,
  not redesigns.
- Every claim in the UI stays evidence-backed; no fabricated confidence.
- Org isolation rules (ADR-006/007/010) extend to every new store.
- Privacy: benchmarks are opt-in, aggregated, and k-anonymized.
