# ADR-042: Repo disconnect — root removal endpoint + API-access UI

## Status

Accepted — M61.

## Context

Journey 15 (`ATTESTLINE_USER_JOURNEYS.md`) specs disconnecting a repo:
warning sheet → revoke access → purge cache scope → evidence labeled
stale, history retained. The engine half existed (`remove_workspace_root`
on every `OrgStore`, `attestline orgs remove-root`, scope-aware
`RepoIndexCache.clear`) but there was no per-root HTTP route and no UI —
the only API path was `PUT /v1/orgs/{id}/roots`, deployment-admin only,
rewriting the whole list.

## Decision

- `POST /v1/orgs/{org_id}/roots/remove` takes `{root}` and calls
  `remove_workspace_root`, then `RepoIndexCache.clear_root(org_id, root)`
  which drops every cached entry for that org scope whose resolved path
  equals or sits under the removed root (a workspace root covers many
  indexed repos — exact-match clearing would leak them).
- Authz asymmetry is deliberate: `PUT /roots` stays deployment-admin
  because it can *grant* arbitrary paths; remove only *narrows*, so
  `_require_org_admin` (deployment admin or the org's own admin key)
  suffices. Member keys and foreign orgs get 403.
- Audit event `repo_disconnected` records org, resolved root, and the
  remaining roots.
- UI: ApiAccessView gains a **Connected repositories** card listing
  `workspace_roots`; admins get a per-root Disconnect button that
  expands an inline warning (drift/PR checks/citations stop, cache
  purged, links go stale on next freshness check, history retained)
  before Confirm. Org members see the list read-only.

## Consequences

- Disconnect is immediate and total for that tenant: the next
  repo-touching call 403s and no cached RepoMap survives.
- Evidence honesty holds: artifacts and `verified_at` stamps are
  retained; M46 freshness reports them `stale`/`unknown` rather than
  silently rewriting history.
- `PUT /roots` remains the only grant path — disconnect cannot be
  used to smuggle a root back in.
