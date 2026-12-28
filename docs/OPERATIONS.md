# Operations — Attestline

Day-2 guide: deploy, observe, back up, upgrade, recover. Config reference
lives in `docs/DEPLOYMENT.md`; this doc is the operational runbook.

## Deployment topology

| Surface | Runtime | Deploy | Rollback |
|---|---|---|---|
| Marketing/docs site | Static `out/` | GitHub Actions → Pages (`pages.yml`) | Redeploy a prior `main` commit's artifact |
| Workspace UI | Next.js server | Vercel (**blocked: account 402**) | Vercel instant rollback |
| API | `uvicorn api.server:app` | Docker image (`Dockerfile`) | Re-run previous image tag |
| CLI | `attestline` wheel | PyPI (`release.yml`) | `pip install attestline==<prev>` |

Canonical origin: `NEXT_PUBLIC_SITE_URL` (workflow-pinned to
`creova-gif.github.io/attestline`; flip when Vercel billing returns).

## Health and probes

- `GET /health`, `GET /readyz` — liveness/readiness; exempt from rate
  limiting so orchestrators don't get throttled.
- Container: `HEALTHCHECK` against `/health` (see `Dockerfile`).
- Rate limiting: per-client, `ATTESTLINE_RATE_LIMIT_PER_MIN`, returns 429 +
  `Retry-After`. Per-process — see worker caveat in `DEPLOYMENT.md`.

## Observability

- Structured audit trail: every mutating endpoint writes `audit_log`
  entries (org, actor key role, action, outcome) — queryable via
  `/v1/audit-log`.
- Usage metering: per-org usage stamps surface in `/v1/dashboard` and the
  Billing view.
- No external error reporter is wired yet (Sentry slot is the documented
  future addition); until then, container stdout + audit log are the
  observability plane — honest, minimal, and complete for current scale.

## Backup

| Data | Tier | Backup |
|---|---|---|
| Org registry | file/sqlite | Copy the store file (stop writer or use `sqlite3 … .backup`) |
| Org registry | postgres | Standard `pg_dump` / managed-provider snapshots |
| Artifacts | file | Copy `ATTESTLINE_ARTIFACT_STORE` tree |
| Artifacts | pg | `pg_dump` |
| Index cache | any | **None — derived state, rebuilt from source** |

Restore: point the env vars at restored files/DSN and restart. No replay
procedures exist because durable state is small and explicit.

## Upgrade path

1. Additive-only schema policy (`DATABASE_DESIGN.md`) means upgrades never
   require a data migration step.
2. Backend switch (file→sqlite→postgres) is the documented two-step:
   `attestline orgs migrate`, flip env, restart.
3. Version bump: `CHANGELOG.md` + PyPI release + Pages redeploy are all
   automated on push to `main`.

## Secrets

All secrets arrive via env (`ATTESTLINE_API_TOKEN`, `alk_` keys,
`GITHUB_TOKEN`, Stripe, `ATTESTLINE_GITHUB_APP_PRIVATE_KEY`). Nothing is
read from files committed to the repo; `.env` is git-ignored. Keys are
shown once at creation and stored hashed.

## Incident basics

- **API down** → container restart; `/readyz` gates traffic on store
  availability.
- **Bad deploy** → Pages: redeploy previous artifact; API: previous image.
- **Store corruption (file tier)** → restore from backup; integrity is the
  operator's copy strategy, which is why postgres is the recommended tier
  for any real deployment.
- **Compromised `alk_` key** → orgs rotate endpoint revokes + reissues;
  audit log shows the actor.

## Known external dependencies

GitHub (webhooks, publish), Linear/Jira (publish), Stripe (billing),
Slack/Notion (comms opt-in), embeddings endpoint (optional enrichment —
graceful degradation to IDF).
