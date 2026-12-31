# Deployment Guide

This guide covers building, configuring, and running the `attestline` FastAPI server in a production container environment.

## 1. Building and Running the Docker Container

The repository root includes a multi-stage [`Dockerfile`](../Dockerfile) based on `python:3.12-slim` that installs `attestline[server]` and runs `uvicorn api.server:app` as the non-root `attestline` user on port `8000`.

### Quickstart with Docker Compose

Copy [`.env.example`](../.env.example) to `.env`, set your secrets (such as `ATTESTLINE_API_TOKEN`), and start the service with Docker Compose:

```bash
cp .env.example .env
docker compose up --build
```

### Build the Image

```bash
docker build -t attestline:latest .
```

### Run the Container

Set `ATTESTLINE_API_TOKEN` for authenticated API requests:

```bash
docker run -d \
  --name attestline \
  -p 8000:8000 \
  -e ATTESTLINE_API_TOKEN="your-strong-api-token" \
  attestline:latest
```

> **Worker count and per-process state:** the rate limiter, index cache, and webhook deduplicator are **per-process** — more workers proportionally weaken limits and dedup. With the default file org backend, `WEB_CONCURRENCY` must stay `1` (`run_server` refuses otherwise): worker processes would clobber the JSON store. Set `ATTESTLINE_ORG_BACKEND=sqlite` or `postgres` for a multi-writer-safe org store — but note rate limits still apply per worker.

| Environment Variable | Description | Default |
| --- | --- | --- |
| `ATTESTLINE_API_TOKEN` | Bearer / `X-Attestline-Token` secret required by authenticated `/v1/*` endpoints. | Unset |
| `ATTESTLINE_RATE_LIMIT_PER_MIN` | Per-client request rate limit per minute. Exceeding the limit returns HTTP `429 Too Many Requests` with a `Retry-After` header (`/health` and `/readyz` probes are exempt). | Unset |
| `ATTESTLINE_TRUST_PROXY` | Opt-in flag to resolve client IP addresses from `X-Forwarded-For` for rate limiting behind trusted reverse proxies. | Unset |
| `ATTESTLINE_CORS_ORIGINS` | Comma-separated list of allowed CORS origins for the FastAPI server (CORS disabled when unset). | Unset |
| `GITHUB_TOKEN` | GitHub personal access token or installation token used by `POST /v1/publish` and `attestline publish` to post PR comments. | Unset |
| `LINEAR_API_KEY` | Linear API key used by `POST /v1/publish` and `attestline publish` to post issue comments. | Unset |
| `JIRA_API_TOKEN` | Jira API token used by `POST /v1/publish` and `attestline publish` to post issue comments. | Unset |
| `WEB_CONCURRENCY` | Positive integer number of `uvicorn` worker processes — must stay `1` with the file org backend; `sqlite` permits more (rate limits remain per-worker). | `1` |
| `ATTESTLINE_ORG_STORE` | Path to the org registry store enabling `alk_` org-key auth, per-tenant rate buckets, org cache scopes, and per-org `workspace_roots`. Point it at a writable volume — the workspace mounts read-only. | Unset (org keys disabled) |

> **Set `ATTESTLINE_API_TOKEN` together with `ATTESTLINE_ORG_STORE`.** Once an org store is configured, every unauthenticated request fails closed with `401` — including admin operations such as `GET/POST/DELETE /v1/orgs`. An org-key (`alk_…`) alone cannot dissolve orgs or manage roots; without an admin token those endpoints become unreachable.
| `ATTESTLINE_SIGNUP_ENABLED` | Self-serve `POST /v1/signup` — public org creation returning the first `admin` `alk_` key once, throttled to 5/hour per client IP and audit-logged. Only meaningful when an org store is configured; set `0` to require admin-provisioned orgs (`attestline orgs create`) only. | `1` |
| `ATTESTLINE_ORG_BACKEND` | Org registry backend: `file` (single-writer JSON), `sqlite` (WAL, multi-worker/multi-process safe), or `postgres` (shared database for multi-replica deployments — `PostgresOrgStore`, requires `attestline[postgres]`). Switching backends is a two-step: first run `attestline orgs migrate --store /orgs/orgs.json --to sqlite --to-store /orgs/orgs.db` **while `ATTESTLINE_ORG_STORE` still points at the existing JSON store** (or pass `--store` explicitly as shown — otherwise the command reads the new, empty store as its source and imports nothing). It copies orgs, key hashes, roots, and usage stamps so existing `alk_` (and legacy `pmk_`) keys keep working. Then set `ATTESTLINE_ORG_BACKEND=sqlite` + `ATTESTLINE_ORG_STORE=/orgs/orgs.db` and restart. For postgres use `--to postgres --to-store postgresql://...` (a DSN, not a path). | `file` |
| `ATTESTLINE_PG_DSN` | Postgres connection string for the `postgres` org backend (alternative to putting the DSN in `ATTESTLINE_ORG_STORE`). The server reconnects transparently if the connection drops; multi-statement mutations serialize per-org via `SELECT ... FOR UPDATE` row locks. | Unset |
| `ATTESTLINE_EMBED_KEY` | API key for an OpenAI-compatible `/embeddings` endpoint — upgrades `/v1/semantic-audit` evidence retrieval from IDF keyword scoring to a hybrid that adds claim↔file cosine similarity (surfaces files sharing zero claim tokens). Embedding outages degrade to keyword scoring per claim. | Unset (keyword scoring) |
| `ATTESTLINE_EMBED_BASE` | Base URL for the embeddings endpoint — any OpenAI-compatible server (OpenAI, Azure, Ollama, vLLM). | `https://api.openai.com/v1` |
| `ATTESTLINE_EMBED_MODEL` | Embedding model name sent to the endpoint. | `text-embedding-3-small` |
| `ATTESTLINE_GITHUB_APP_ID` | GitHub App id enabling installation tokens + PR automation. | Unset |
| `ATTESTLINE_GITHUB_APP_PRIVATE_KEY` / `_PATH` | App private key (inline PEM or path) for JWT signing. | Unset |
| `ATTESTLINE_GITHUB_APP_AUTO_RUN` | `0` disables webhook-driven PR drift automation. | `1` |
| `ATTESTLINE_GITHUB_APP_PR_COMMENTS` | `0` disables failure-comment upserts on PRs. | `1` |
| `ATTESTLINE_GITHUB_API_BASE` | GitHub API base for Enterprise Server. | `https://api.github.com` |
| `PYTHONPATH` | Configured in the image as `/app/src:/app`. | `/app/src:/app` |

> **Note:** When running via `attestline.cli` / `api.server:run_server`, `WEB_CONCURRENCY` must be a positive integer (`>= 1`). When running `uvicorn` directly via the container entrypoint, `uvicorn` also reads `WEB_CONCURRENCY`.

---

## 2. Health and Readiness Probes

The server exposes two unauthenticated probe endpoints for container orchestrators (Kubernetes, ECS, Nomad, Docker `HEALTHCHECK`):

- **Liveness (`GET /health`)**
  - Returns HTTP `200` with `{"status": "ok"}`.
  - Used by the image's built-in `HEALTHCHECK` (`http://127.0.0.1:8000/health`).
- **Readiness (`GET /readyz`)**
  - When `ATTESTLINE_ORG_STORE` is configured, readiness also probes the store file and returns `503 {"detail": "org_store_unreadable"}` while it is unreadable or schema-invalid — a node with a broken registry reports not-ready instead of silently failing org-key requests.**
  - Returns HTTP `200` with `{"status": "ready", "cached_repos": <int>}`.
  - Indicates the application is ready to serve traffic and reports the number of cached repository indexes.
- **Cache Clear (`POST /v1/cache/clear`)**
  - Authenticated endpoint (requires `ATTESTLINE_API_TOKEN` when configured) that clears the in-memory `RepoIndexCache` so subsequent requests re-index repositories from disk.

Example Kubernetes probe configuration:

```yaml
livenessProbe:
  httpGet:
    path: /health
    port: 8000
  initialDelaySeconds: 10
  periodSeconds: 30
  timeoutSeconds: 5
readinessProbe:
  httpGet:
    path: /readyz
    port: 8000
  initialDelaySeconds: 5
  periodSeconds: 10
  timeoutSeconds: 5
```

---

## 3. Team Tenancy (org keys)

Set `ATTESTLINE_ORG_STORE` to a writable path (in compose, `/orgs/orgs.json` on the `attestline-orgs` volume) to enable per-organization API keys:

```bash
python3 -m attestline.cli orgs create --name Acme          # prints alk_... once (initial key is role=admin)
python3 -m attestline.cli orgs issue-key --org-id acme --role member   # read-only member key
python3 -m attestline.cli orgs add-root --org-id acme --root /workspace/acme-repo
python3 -m attestline.cli orgs show --org-id acme          # keys, roots, allowlist, SSO members
```

- Org keys authenticate as `Authorization: Bearer alk_...` alongside the admin token and get per-org rate-limit buckets and index-cache scopes.
- An org key can only reach repos under its registered `workspace_roots` (`orgs add-root`/`remove-root`); an org with no roots gets `403` on repo-touching endpoints. Admin tokens and open local mode are unaffected.
- Org keys get `403` on admin endpoints: `POST /v1/cache/clear`, `/v1/github-app/*`, and `GET /metrics` (Prometheus scrapers must carry the admin token).
- `GET /v1/whoami` reports which credential resolved (`admin` / `org-key` + `org_id` / `open`).
- Security decisions emit structured `event=` lines on the `attestline.audit` logger — route it to your log pipeline for auth-failure/denial alerting. Credential material is never logged. Events fired inside a request carry `request_id=` matching the `X-Request-ID` response header and the JSON request log line.
- Set `ATTESTLINE_AUDIT_LOG=/path/to/audit.jsonl` to persist those events and serve `GET /v1/audit-log` (org keys see only their own events; admin sees all). The file rotates to `<path>.1` at 32MB; reads are bounded to the last 8MB across both generations. Field values are `key=value` space-separated — emitters place `org_id` first so a later `org_id=` token inside a caller-controlled value cannot reattribute an event. The same store is queryable offline via `attestline audit [--org-id …] [--event …] [--since …]` (reads `ATTESTLINE_AUDIT_LOG`, or `--store` to override).
- Org keys carry a `role` (`admin`/`member`, default `member`; `orgs create` issues the org's first key as `admin`). An `admin` org key may issue and revoke keys *for its own org* via `POST /v1/orgs/{id}/keys` and `POST /v1/orgs/{id}/keys/{key_id}/revoke` — `GET /v1/whoami` reports the resolved `role`. `GET/POST/DELETE /v1/orgs` (org list/create/dissolve) and `PUT /v1/orgs/{id}/roots` (the tenant authorization boundary) stay deployment-admin-only regardless of role. `DELETE /v1/orgs/{id}?purge=true` or `attestline orgs delete --org-id X --purge` fully offboards a tenant — retires its keys, clears its cached indexes, and deletes its artifacts and field definitions, audit-logged as `org_dissolved`/`org_deleted`.
- New key material is returned exactly once at issuance and is never stored or served in plaintext afterward.
- The Next.js UI proxy (`ui/`) forwards a caller's `Authorization` header unchanged when present, and otherwise attaches `ATTESTLINE_API_TOKEN` server-side. If the UI is reachable beyond localhost and that env var holds an admin token, every visitor inherits admin powers — either leave `ATTESTLINE_API_TOKEN` unset in the UI deployment, or set `ATTESTLINE_UI_PUBLIC=1` so the proxy never attaches it (each user then connects their own `alk_…` org key, which scopes their session to that org's read-only view).

### GitHub OAuth SSO (member sign-in)

Members can sign in with GitHub instead of receiving `alk_` keys — the deployment verifies their GitHub-org membership and mints a signed, TTL-bound `als_` session token scoped to one Attestline org with `member` role.

1. Create a GitHub OAuth App with authorization callback URL `<api-base>/v1/auth/github/callback` and set `ATTESTLINE_GITHUB_OAUTH_CLIENT_ID` / `ATTESTLINE_GITHUB_OAUTH_CLIENT_SECRET`. `GET /v1/auth/status` reports `github_sso: true` once both are set.
2. Set `ATTESTLINE_PUBLIC_URL` to this API's external base URL (the OAuth `redirect_uri` host) and `ATTESTLINE_UI_URL` to the UI base URL — the callback redirects there with the session token in a URL fragment (`#sso_token=…`), which never reaches server logs or the proxy's access log.
3. Per org, allowlist the GitHub-org slugs whose members may sign in — same tenant boundary as workspace roots, so it stays deployment-admin-only: `PUT /v1/orgs/{id}/github-orgs` or `orgs set-github-orgs --org-id acme --github-org my-company`.
4. Optional: `ATTESTLINE_SSO_TTL_HOURS` (default 12), `ATTESTLINE_SSO_SECRET` (falls back to a key derived from `ATTESTLINE_API_TOKEN`, then to a per-process ephemeral secret — set it explicitly when sharing a store across workers or to survive restarts), `ATTESTLINE_GITHUB_OAUTH_BASE` + `ATTESTLINE_GITHUB_API_BASE` for GitHub Enterprise Server.
5. Sessions are member-role credentials only: admin keys still come from `orgs issue-key`. Sign-ins emit `sso_session_minted` / `sso_denied` on the `attestline.audit` funnel like every other security event.
6. Each sign-in upserts an entry in the org's SSO member directory (`subject`, first/last seen, sign-in count), visible on `GET /v1/orgs`, `/v1/orgs/me`, and the Members section of the API Access UI. Sessions are stateless — the directory records who has signed in; it is not a revocation list.

---

## 4. Webhook Secrets & Security Best Practices

### Required Webhook Secrets

Configure provider-specific HMAC secrets as environment variables (via your secret manager, never baked into images or `.env` files in git):

| Provider | Endpoint | Environment Variable | Signature Header |
| --- | --- | --- | --- |
| GitHub | `POST /v1/webhooks/github` | `ATTESTLINE_WEBHOOK_SECRET` | `X-Hub-Signature-256` |
| Linear | `POST /v1/webhooks/linear` | `ATTESTLINE_LINEAR_WEBHOOK_SECRET` | `Linear-Signature` |
| Jira | `POST /v1/webhooks/jira` | `ATTESTLINE_JIRA_WEBHOOK_SECRET` | `X-Hub-Signature` |
| Stripe | `POST /v1/billing/webhook` | `ATTESTLINE_STRIPE_WEBHOOK_SECRET` | `Stripe-Signature` |

- For **GitHub** and **Linear**, requests fail with HTTP `401` if the signature header does not match the configured secret.
- For **Jira**, if `ATTESTLINE_JIRA_WEBHOOK_SECRET` is set, requests are verified against `X-Hub-Signature`. If unset, the endpoint falls back to requiring `ATTESTLINE_API_TOKEN` via `Authorization: Bearer <token>` or `X-Attestline-Token`.

### Non-Loopback Bind Requirement

`api.server.run_server()` refuses to bind to any non-loopback host (anything other than `127.0.0.1`, `localhost`, or `::1`, such as `0.0.0.0`) unless `ATTESTLINE_API_TOKEN` is set to a non-empty value. Always provision a strong `ATTESTLINE_API_TOKEN` in containerized and network-exposed deployments.

### 2MB Webhook Payload Cap

All webhook endpoints (`/v1/webhooks/github`, `/v1/webhooks/linear`, `/v1/webhooks/jira`) enforce a strict **2MB** (`2 * 1024 * 1024` = `2,097,152` bytes) payload cap via `_read_bounded_webhook_body`:

- Checked against both the `Content-Length` header and the actual streamed request body.
- Oversized requests are rejected with HTTP `413` (`Webhook payload exceeds 2MB limit`).
- If deploying behind a reverse proxy or ingress controller (NGINX, Envoy, ALB), configure an upstream body-size limit of `2m` as defense-in-depth.

### Additional Hardening

- Configure `ATTESTLINE_RATE_LIMIT_PER_MIN` to enforce per-client rate limiting (returning `429 Too Many Requests` with `Retry-After`; `/health` and `/readyz` probes are exempt).
- Enable `ATTESTLINE_TRUST_PROXY` only when running behind a trusted reverse proxy or load balancer so rate limiting resolves client IPs from `X-Forwarded-For` instead of the proxy socket address. Leave it unset when directly exposed to prevent `X-Forwarded-For` spoofing.
- `GET /metrics` requires the admin token when auth is configured — point your Prometheus `bearer_token`/`authorization` at `ATTESTLINE_API_TOKEN`.
- Run as the non-root `attestline` user (configured in `Dockerfile`).
- Terminate TLS at your ingress or load balancer; do not expose plaintext HTTP to the public internet.
- Mount only the workspace directories you intend to audit, and avoid storing secrets in repository files.

---

## 5. GitHub Code Scanning (SARIF)

You can export drift audit findings in SARIF 2.1.0 format using `attestline drift --sarif` and upload the resulting file to GitHub Code Scanning:

```bash
PYTHONPATH=src python3 -m attestline.cli drift --prd PROJECT_SPEC.md --repo . --sarif > attestline-drift.sarif
```

In a GitHub Actions workflow, upload `attestline-drift.sarif` with `github/codeql-action/upload-sarif` (requires `security-events: write` permission):

```yaml
- name: Run Attestline drift audit (SARIF)
  run: PYTHONPATH=src python3 -m attestline.cli drift --prd PROJECT_SPEC.md --repo . --sarif > attestline-drift.sarif

- name: Upload SARIF to GitHub Code Scanning
  uses: github/codeql-action/upload-sarif@v3
  with:
    sarif_file: attestline-drift.sarif
```

---

## 6. Billing (Stripe)

Paid plans are sold through Stripe Checkout; the Community tier is free.
Every billing write path fails closed — with no Stripe env configured,
checkout/portal/cancel return `503` and webhooks return `503`, while
reads (`/v1/billing/plans`, `/v1/billing/summary`) keep working.

### Stripe setup

1. In the Stripe Dashboard create one **Product** per sellable plan and a
   recurring **Price** for Team — $29/month (`price_…`). Enterprise is
   custom-priced via sales and has no self-serve checkout.
2. Set environment variables:

   | Variable | Value |
   | --- | --- |
   | `ATTESTLINE_STRIPE_SECRET_KEY` | `sk_live_…` (or `sk_test_…`) |
   | `ATTESTLINE_STRIPE_WEBHOOK_SECRET` | `whsec_…` from step 3 |
   | `ATTESTLINE_STRIPE_PRICE_TEAM` | the Team price id (`price_…`) |

3. Create a webhook endpoint pointing at
   `https://<your-host>/v1/billing/webhook` subscribed to:
   `checkout.session.completed`, `customer.subscription.created`,
   `customer.subscription.updated`, `customer.subscription.deleted`.
   Copy its signing secret into `ATTESTLINE_STRIPE_WEBHOOK_SECRET`.
4. In Stripe → Settings → Billing → Customer portal, enable the portal
   features you want subscribers to reach (payment methods, invoices,
   cancel). `/v1/billing/portal` links straight into it.

### How entitlement works

- `checkout.session.completed` records the org's plan + Stripe
  customer/subscription ids (from checkout metadata).
- `customer.subscription.*` events are authoritative: `active`,
  `trialing`, and `past_due` keep the paid plan; `unpaid`, `incomplete`,
  `canceled`, and `deleted` downgrade the org to `community`. The raw
  Stripe status and `cancel_at_period_end` are mirrored onto the org and
  surfaced in `/v1/billing/summary` and the workspace Billing view.
- Quota enforcement: an org's explicit `monthly_request_quota` > 0 wins;
  otherwise the plan quota applies **only when Stripe is configured**
  (community 10k, team 100k, enterprise unlimited requests/month).
  Self-hosted deployments without `ATTESTLINE_STRIPE_SECRET_KEY` keep
  explicit-quota-only enforcement.
- Cancellation is always at period end (`POST /v1/billing/cancel`);
  `POST /v1/billing/resume` withdraws it. Benefits continue until Stripe
  sends `customer.subscription.deleted`, which performs the downgrade.

### Testing locally

Use Stripe test mode + the Stripe CLI:

```bash
stripe listen --forward-to localhost:8000/v1/billing/webhook
# copy the printed whsec_… into ATTESTLINE_STRIPE_WEBHOOK_SECRET
stripe trigger checkout.session.completed
stripe trigger customer.subscription.updated
```
