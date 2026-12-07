# ADR-032: Keelway Handoff — Gated Tasks With Tape Receipts

## Status

Accepted — M51.

## Context

The evidence chain ended at the requirement: Attestline could prove a
requirement was real, scored, fresh, and release-ready — but turning
"approved requirement" into "engineering task" was a manual copy-paste
into a tracker, severing the evidence chain exactly where the
directive says it must not break. Keelway (sibling
`keelway-mcp-gateway`) is a fail-closed MCP gateway: Cedar policy
authorization, P-10 human-approval gates, and a SHA-256 hash-chained
execution tape recording every decision.

## Decision

`src/attestline/handoff.py` bridges requirement artifacts to Keelway:

- `handoff_requirement` packages the artifact — title, body, attrs,
  and the full stored evidence-link snapshot (kind/ref/verified_at) —
  as the `task` argument of an MCP `tools/call` against
  `{ATTESTLINE_KEELWAY_URL}/mcp` with `ATTESTLINE_KEELWAY_TOKEN` bearer
  auth. The federated tool name comes from `ATTESTLINE_KEELWAY_TOOL`
  (e.g. `tasks__create_task`) or `--tool`.
- Every call sends a W3C `traceparent` header; the trace ID is
  recorded in `attrs.handoff` and returned as the receipt handle —
  it is the correlation key into the gateway's tape
  (`keelway trace inspect --trace-id ...`).
- Outcomes map honestly: JSON-RPC `result` → `dispatched`;
  `-32005` → `approval_denied` (P-10 gate); `-32000` → `policy_denied`;
  `-32004` → `budget_exceeded`; other errors → `gateway_error`;
  transport failure → `unreachable` (recorded, not raised).
- `dispatched` attempts add an `external` evidence link
  `keelway:<trace_id>` — unverifiable by construction, which is the
  honest label for a remote receipt.
- Surfaces: `POST /v1/artifacts/{id}/handoff` (503 when gateway
  unconfigured) and `attestline handoff <artifact_id>` (exit 0 only on
  `dispatched`).

## Consequences

- The moat completes its loop: feedback → insight → requirement →
  verified code evidence → score → freshness → release gate →
  **Keelway-gated engineering task with a hash-chained tape receipt**.
- Attestline never asserts the task exists — it records exactly what
  the gateway decided, with the trace ID needed to audit the tape.
- Denied/failed handoffs are first-class recorded states on the
  artifact, not silent errors.
