# ADR-019: PostgreSQL org-registry backend for multi-replica deployments

- **Status:** Accepted
- **Owner:** Justin Mafie

## Context
The tenancy ladder shipped file (M23) and SQLite (M28) backends for the
`OrgStore` protocol. SQLite covers a single node's multi-writer case (uvicorn
workers, concurrent CLI), but hosted deployments need the registry shared
across replicas and services — org keys resolved by more than one machine
cannot live in a file on one machine. This is the persistence floor of the
accounts/billing layer noted in the ROADMAP: orgs, key hashes, roles,
workspace roots, and GitHub-org allowlists are exactly the tenant rows a
control plane needs.

## Decision
`PostgresOrgStore` (`src/attestline/pg_tenancy.py`) implements `OrgStore`
against PostgreSQL via `psycopg` (optional `attestline[postgres]` extra —
the driver stays out of the base install).

- Backend selection is `ATTESTLINE_ORG_BACKEND=postgres`; the connection
  string comes from `ATTESTLINE_PG_DSN` or `ATTESTLINE_ORG_STORE` itself
  (`--store`/`--to-store` are reinterpreted as the DSN, so
  `attestline orgs migrate --to postgres --to-store postgresql://...` moves a
  file or SQLite registry wholesale — key hashes carry over, plaintext keys
  keep resolving).
- Concurrency mirrors the SQLite backend's `BEGIN IMMEDIATE` semantics with
  PostgreSQL idioms: mutations run in explicit transactions and take
  `SELECT ... FOR UPDATE` on the org row, so concurrent root/allowlist
  swaps on the same org serialize. Key resolution is a single indexed
  lookup; `pg_advisory`-style global locks were rejected — per-org row
  locks give the needed serialization without cross-org contention.
- The connection reconnects transparently when closed or broken (API
  replicas outlive Postgres restarts), and `verify()` probes connectivity
  plus table presence for `/readyz`.
- `store_path` returns the DSN with the password redacted — registry
  identity appears in logs (migrate output) without leaking credentials.
- `run_server`'s `WEB_CONCURRENCY>1` gate treats postgres like sqlite
  (multi-writer safe). CI runs the backend's integration tests against a
  real Postgres service container via `ATTESTLINE_TEST_PG_DSN`; without it
  they skip.

## Consequences
- Hosted deployments can run org auth on any number of replicas; the file
  and sqlite backends remain the right choice for single-node installs.
- `psycopg` is only needed for this backend; `import attestline` stays
  dependency-free (the driver imports lazily when the backend is selected).
- The `orgs`/`org_keys`/`org_roots`/`org_github_orgs` schema is a stable
  foundation the billing/accounts layer can extend rather than replace.
