# Design-Partner Pilot Runbook

How to give a design partner a working Attestline org. Two paths: **we host** (recommended — partner gets a URL and an `alk_` key) or **partner self-hosts** (they run the Docker Compose stack).

## Path A — Hosted pilot (recommended)

One single-node VM is sufficient — the architecture is single-writer by design (`SYSTEM_DESIGN.md`).

```bash
# On any VM with Docker, from a checkout of this repo:
docker compose up -d \
  -e ATTESTLINE_API_TOKEN="<strong-admin-token>" \
  -e ATTESTLINE_ORG_STORE=/orgs/orgs.json \
  -e ATTESTLINE_SIGNUP_ENABLED=0 \
  -e ATTESTLINE_AUDIT_LOG=/orgs/audit.jsonl
```

- `ATTESTLINE_API_TOKEN` is **required** with an org store — without it every unauthenticated request 401s and admin endpoints (org create/dissolve, roots) become unreachable.
- `ATTESTLINE_SIGNUP_ENABLED=0` keeps org creation admin-only — provision each partner by hand.
- Back up `/orgs` per `BACKUP_RUNBOOK.md` before first use.

Provision the partner (from the host or via admin token):

```bash
attestline orgs create --name "Partner Co" --store /orgs/orgs.json
# returns org_id + first admin alk_ key — shown exactly once; send over a secure channel
attestline orgs add-root --org-id <org_id> --root /repos/partner-repo
```

Then either mount a clone of the partner's repo read-only on the host, or give the partner the CLI against their own repo (index/drift/checklist/canvas/eval run fully local — **no server needed for the core value loop**).

### What the partner gets

1. `pip install attestline` → `attestline doctor` → `attestline index --repo .` → `attestline drift --prd PROJECT_SPEC.md` — works entirely local, zero data leaves their machine.
2. Workspace URL + their `alk_` key → `/workspace` org-scoped dashboard (status, drift, artifacts, audit view).
3. A feedback channel that ships real data: `attestline verdict --export` produces the schema-stamped JSON they submit to `POST /v1/feedback/verdicts`.

### Pilot teardown / partner offboarding

`attestline orgs delete --org-id <org_id> --purge` — retires all keys, clears cached indexes, deletes artifacts and field defs, and emits `org_dissolved` + `org_deleted` audit events. Hand the partner an export of their audit log (`attestline audit --org-id <org_id>`) before deletion.

## Path B — Partner self-hosts

Point them at `docs/DEPLOYMENT.md` (Docker Compose) plus the two warnings that matter most:

- `ATTESTLINE_API_TOKEN` must be set alongside `ATTESTLINE_ORG_STORE` (fail-closed auth).
- `ATTESTLINE_UI_PUBLIC=1` on the UI deployment, or every visitor inherits the admin token the proxy injects.

A self-hosted partner still needs *you* for: GitHub App credentials (if they want webhook drift), Stripe (only for paid tiers — community pilots don't), and SSO (`sso_members` — GitHub OAuth member sign-in; verify with them before promising it).

## Pilot success gates (from `EARLY_TRACTION.md`)

- Partner's own repo indexes and drifts within one session.
- At least one planted mismatch caught (run `attestline demo` first if their spec is clean).
- One `feedback_verdict` submission accepted — proves the correction flywheel.
- Zero fabricated citations in their `drift --md` report.
