# ADR-031: Decision Log — Lifecycle and Supersession

## Status

Accepted — M50.

## Context

The `decision` artifact kind existed since M41 but had no semantics:
a decision was just another node. Product decision logs need two
properties the graph didn't enforce — a **status convention**
(proposed → accepted → superseded/deprecated) and **supersession**
(new decisions replace old ones without deleting history). Deleting
the old decision would break evidence chains pointing at it; silently
keeping both as "current" makes the log untrustworthy.

## Decision

`src/attestline/decisions.py` gives decisions real lifecycle semantics
on top of the existing store — no schema change, status lives in
`attrs` per the artifact convention:

- `attrs.status` is one of `proposed` (default), `accepted`,
  `superseded`, `deprecated`.
- `supersede_decision(store, org, old_id, new_id)` performs the
  transition: old gets `status=superseded` +
  `superseded_by=<new>` and an `artifact` evidence link; new gets
  `status=accepted` if it was `proposed`; `supersedes` is projected
  onto entries at read time.
- Guards: no self-supersession, no superseding with an already
  superseded decision, no supersession cycles (walks the successor
  chain, bounded), both artifacts must be `kind=decision` in the
  same org.
- `decision_log` returns `entries` (all decisions with resolved
  status/supersession fields), `current` (accepted + proposed),
  `historical` (superseded + deprecated), and `counts`.

Surfaces: `GET /v1/artifacts/decisions?org_id=&product=`,
`POST /v1/artifacts/decisions/supersede`, and
`attestline artifacts decisions` / `artifacts supersede`.

## Consequences

- History is preserved: a superseded decision keeps its evidence
  links and gains a pointer forward — "why did we change our mind"
  is answerable from the graph itself.
- `current` is always the trustworthy answer to "what did we decide";
  `historical` is the audit trail.
- Supersession is a store-level operation shared by API and CLI —
  tenancy boundary and kind checks apply identically on both paths.
