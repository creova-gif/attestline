# Attestline — Integration UX Specification

**Status:** Design proposal — not implemented. All integration plumbing exists engine-side (GitHub App, webhooks, MCP, org keys, plugins, Action); **no integration screens exist in Paper or the shipped UI** — every screen below is a designed gap.
**Depends on:** `ATTESTLINE_DISCOVERY.md`, `ATTESTLINE_BRAND_GUIDELINES.md` §2, `ATTESTLINE_PAPER_AUDIT.md` §4 (integrations explicitly absent), `docs/API_REFERENCE.md`, `docs/THREAT_MODEL.md`, `README.md` §12–19.

---

## 1. Scope & capability truth

| Integration | Status | Evidence |
|---|---|---|
| GitHub App (manifest → convert → installation token; PR automation) | IU | `attestline github-app …`; `/v1/github-app/*` — **admin-only, 403 to org keys** |
| Repo selection / workspace roots (`attestline orgs add-root`, 403 outside roots) | IU | ADR-010; API_REFERENCE auth section |
| Linear / Jira sync (`ticket-sync`, `/v1/tickets/audit`, `/v1/webhooks/{linear,jira}`) | IU | Live sync unverified; HMAC secrets per provider |
| MCP server (`.mcp.json`, 7 stdio tools) | IU | `attestline mcp` |
| Org API keys (`pmk_…`, SHA-256 hashed, plaintext shown once) | IU | `attestline orgs`; `/v1/whoami` |
| Cursor / Claude plugins (`.cursor-plugin/`, `.claude-plugin/`, `validate-plugin`) | I | manifests v0.3.0; symlink install |
| CI (composite Action `attestline-drift`) | I | `.github/actions/` |
| All integration UI (install flows, connection cards, key mgmt, webhook logs) | M | nothing drawn |

## 2. Global connection model

Every integration renders a **connection card** with provider icon, name, status chip, last-event timestamp, and one primary action. Statuses (always icon + label):

| State | Trigger | Treatment |
|---|---|---|
| Connected | Healthy, verified via `/v1/whoami` or last successful event | Verified chip (phosphor) |
| Disconnected | Never configured or user-removed | Steel/unverified |
| Auth failed | `401` — bad token/secret/HMAC mismatch | Blocking chip + "Re-authenticate" |
| Permission denied | `403` — org key on admin route; repo outside `workspace_roots` | Blocking chip + which scope is missing |
| Rate limited | `429` + `Retry-After` | Drift (amber) chip + countdown from header |
| Syncing | Webhook/index in flight | In-progress (lavender-adjacent) spinner + elapsed |
| Partial | Some repos/projects connected, others failed | Amber chip + per-item sub-rows |
| Stale | No event within freshness window | "indexed at <commit>/<time>" steel label |
| Unavailable | `502` upstream (GitHub/Linear/Jira down) | Steel + "upstream error," never blames user config |

## 3. Screen specs (all MISSING — to design)

| Screen | Contents |
|---|---|
| **S-1 Integrations index** | Connection cards for GitHub App, Linear, Jira, MCP, plugins, CI, API keys; each shows state + last event |
| **S-2 GitHub App install** | 3-step flow mirroring CLI: (1) create app — emit `GET /v1/github-app/manifest` + "POST to github.com/settings/apps/new" deep link; (2) paste redirect `code` → `/v1/github-app/manifest/conversions` (credentials shown once, marked sensitive); (3) installation list + mint token via `/v1/github-app/installations/{id}/token`. Permission list displayed pre-install with per-scope explanation (least-privilege statement: checks+contents+pull_requests only; no code write) |
| **S-3 Repo selection** | Org `workspace_roots` list; per-repo toggle/index state; repos outside roots show the real `403` consequence ("server will refuse repo-touching endpoints") |
| **S-4 Linear/Jira setup** | Webhook URL to paste (`/v1/webhooks/{linear,jira}`), which signature header each provider sends (`Linear-Signature` / `X-Hub-Signature`), secret field (write-once, masked), test-delivery button; Jira fallback-to-Bearer shown as a weaker-auth warning |
| **S-5 MCP config** | Copyable `.mcp.json` block, the 7 tool names verbatim, per-tool permission note (all tools are read-only against `repo_root`; none mutate the repo) |
| **S-6 API keys** | Org key list (`pmk_…` prefix + `org_id` + created date, never hash/plaintext), issue-key flow (plaintext shown exactly once — per API_REFERENCE — with explicit "copy now, not stored"), revoke action; admin token shown as server-config only, not issuable from UI |
| **S-7 Plugin install** | Cursor: `ln -sfn … ~/.cursor/plugins/local/attestline` command block; Claude plugin manifest status; `validate-plugin` result card (VALID/INVALID + file list) |
| **S-8 CI setup** | Action YAML snippet with `step-summary`/`checklist` inputs annotated; link to `12O-0` for what the check output looks like |
| **S-9 Webhook activity log** | Per-endpoint delivery table: provider, delivery ID (`X-GitHub-Delivery`/`Linear-Delivery`/`X-Atlassian-Webhook-Identifier`), signature-valid result, dedup-replay flag, payload 2MB-limit note |

## 4. Permissions & least-privilege rules

- Every scope a connection requests is listed with a one-line reason before install/connect — no blanket "full access" copy.
- Admin-only surfaces are labeled in UI *before* the user tries: org-key users see GitHub App and cache-clear controls disabled with "Admin credential required" (mirrors real `403`s).
- Secrets are write-once: webhook secrets, private keys, and issued `pmk_` plaintext are never re-displayed; UI offers rotate/revoke, never reveal.
- Jira's Bearer-fallback path is rendered as a warning state, not a silent default.

## 5. States per screen

Empty ("no integrations yet" — index only), loading (per-card skeleton), error (auth-failed/permission-denied/unavailable per §2), partial (multi-repo or multi-project), stale, and **unverified** — a connection that has never completed a test delivery shows "Unverified — no event received," never a green state.

## 6. API → UI mapping

| Endpoint / surface | UI element |
|---|---|
| `GET /v1/whoami` | Credential resolver powering every card's auth state (admin / org-key / open) |
| `GET /v1/github-app/manifest`, `POST …/manifest/conversions`, `POST …/installations/{id}/token` | S-2 flow (admin-gated controls) |
| `POST /v1/webhooks/{github,linear,jira}` | S-4 webhook URLs + S-9 delivery log |
| `POST /v1/tickets/audit` | Linear/Jira "test sync" action |
| `POST /v1/index` | S-3 per-repo "Index now" |
| `attestline orgs` key issuance | S-6 (CLI-backed until a UI endpoint exists — flagged dependency) |
| `.mcp.json`, `attestline mcp` | S-5 config block |
| `validate-plugin` result | S-7 manifest card |
| `GET /health`, `/readyz` | Integration index header: server reachable (`cached_repos` count feeds S-3) |

## 7. Accessibility

- Status always icon + text; "connected" never green-alone (p-K-0 `F0-0`).
- Secrets fields: `type=password` semantics, copy buttons with visible focus ring and announced confirmation; one-time-plaintext view is a modal with an explicit dismiss.
- Deep links to provider admin (GitHub settings) open with `rel=noopener` and are keyboard-reachable.
- Rate-limit countdowns use `aria-live=polite`, not per-second announcements.

## 8. Engineering dependencies

- No delivery-log endpoint exists for S-9 — requires engineering work (webhook receipts are currently dedup-internal only).
- Key issuance is CLI (`attestline orgs`) only; S-6 needs an admin endpoint before build.
- `whoami` covers the credential, but no per-integration health endpoint exists — connection states beyond auth are derived client-side until one lands.
- All screens are new `ui/` routes → require a reviewed proposal PR (Discovery §4 boundary).
