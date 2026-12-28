# Database Design — Attestline

Attestline has two persistent stores: the **org registry** (tenancy) and
the **artifact store** (product data). Both ship in three tiers — file,
SQLite, Postgres — selected by `ATTESTLINE_ORG_BACKEND` /
`ATTESTLINE_ARTIFACT_STORE` configuration.

## Org registry

Tables (sqlite tier in `tenancy.py`, postgres tier in `pg_tenancy.py`):

| Table | Purpose |
|---|---|
| `orgs` | Org id, display name, plan/billing state, creation stamps |
| `org_keys` | `alk_` API key records — **hashed**, role (`admin`/`member`), usage stamps |
| `org_roots` | Workspace roots mounted per org (repo paths the API may index) |
| `org_github_orgs` | GitHub org slug ↔ Attestline org mapping (indexed by slug) |
| `sso_members` | SSO-linked membership records |

File tier: same model as a single JSON document (`{"orgs": [...]}`),
single-writer with an interprocess lock. Migration path: `attestline orgs
migrate --to sqlite|postgres` copies orgs, key hashes, roots, and usage
stamps — existing keys keep working.

## Artifact store

Tables (`artifacts.py` sqlite tier, `pg_artifacts.py` postgres tier):

| Table | Purpose |
|---|---|
| `artifacts` | One row per artifact: `org_id`, `artifact_id`, `kind`, `product`, payload JSON, stamps. Indexed on `(org_id, kind)` and `(org_id, product)` |
| `artifact_links` | Typed edges between artifacts (e.g. verdict → evidence run) |
| `artifact_fields` | Projected scalar fields for filtering/aggregation without parsing payloads |

File tier: JSON documents under `ATTESTLINE_ARTIFACT_STORE` keyed by
org/kind/id — the default for local and CLI use.

## Index cache

The workspace code index (symbols, model contracts, routes, spec bullets)
is **derived state**: cached per workspace root + org, rebuildable from
source at any time. It is intentionally not in the durable stores.

## Integrity and retention

- Keys are never stored plaintext; usage metering stamps last-use only.
- Artifacts are append-first; disconnect/purge flows (`DisconnectView`,
  ADR-042) delete an org's rows across all tables — retention vs purge is
  an explicit user choice, never silent.
- Comm excerpts are capped at ingestion (payload minimization by design).

## Concurrency

| Tier | Writers | Mechanism |
|---|---|---|
| file | 1 | process-level lock; `WEB_CONCURRENCY=1` enforced |
| sqlite | many procs | WAL mode |
| postgres | many replicas | `SELECT … FOR UPDATE` per-org serialization |

## No-migration policy

Schema evolves additively: new artifact `kind` values and new nullable
columns. `CREATE TABLE IF NOT EXISTS` is the migration mechanism at every
tier; destructive migrations do not exist in this codebase by design.
