# ADR-027: Link Freshness — Point-in-Time Stamps, Reported Not Mutated

## Status

Accepted — M46.

## Context

M42 stamps `verified_at` when a link is confirmed against its target. That
stamp is a point-in-time claim: the contract file can be renamed, the
event deleted from the index, the artifact removed — and the stored link
would keep asserting "verified" forever. Two bad options existed:

- **Auto-clear on re-check** — silently rewriting history; a link that was
  true when made becomes indistinguishable from one that never verified.
- **Ignore staleness** — `verified_at` slowly decays into a lie.

## Decision

`check_link_freshness(store, org, link, repo_map=?, repo_root=?)` in
`artifacts.py` re-runs the M42 verifier against *current* state and returns
a `LinkFreshness` verdict without mutating the link:

| status | meaning |
|---|---|
| `verified` | still resolves |
| `stale` | was stamped, now fails (ref moved/vanished) — `detail` carries why |
| `inferred` | never stamped (`verified_at` null) |
| `unverifiable` | external refs can't be re-checked by construction |
| `unknown` | contract/telemetry link but caller supplied no repo context |

Freshness is computed on read — `GET /v1/artifacts/{id}/freshness`
(`repo_root` query param, org-workspace-root boundary enforced) and CLI
`artifacts freshness --artifact-id ... [--repo-root ...]` — never a
background sweep that rewrites stamps.

## Consequences

- `verified_at` remains an honest historical record; staleness is a
  *reported* property of (link, now), not a mutation of (link, then).
- Callers must opt into repo context; without it contract/telemetry
  links report `unknown` rather than guessing.
- UI/CLI surfaces can show "verified → stale" transitions explicitly.
