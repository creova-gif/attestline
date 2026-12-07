# ADR-017: GitHub OAuth SSO minting org-scoped session tokens

- **Status:** Accepted
- **Owner:** Justin Mafie

## Context
The hosted multi-tenant direction (ADR-015/016) still onboards members by
handing out `pmk_` API keys — the deployment admin or an org admin must mint
and distribute a key per person. The designed sign-in surface assumes SSO.
GitHub is the natural first provider: the deployment already models GitHub
identity (App manifest, installation tokens) and every tenant's users have
GitHub accounts.

## Decision
GitHub OAuth sign-in mints **`pms_` session tokens** — HMAC-signed,
TTL-bound, member-role credentials — instead of `pmk_` keys.

- `Org.github_orgs` (new store field, both backends + SQLite
  `org_github_orgs` table) is the membership boundary: the deployment admin
  sets which GitHub org slugs may SSO into each Attestline org
  (`PUT /v1/orgs/{id}/github-orgs`, `orgs set-github-orgs`), gated exactly
  like workspace roots — a tenant cannot widen its own boundary.
- `GET /v1/auth/github/authorize` 302s to GitHub with an HMAC-signed,
  freshness-bound `state`, and also drops a `attestline_sso_state`
  `HttpOnly; SameSite=Lax` cookie echoing it — the callback requires the
  cookie to match, binding the flow to the initiating browser (login-CSRF:
  a harvested callback URL cannot plant a session in someone else's
  browser). The callback exchanges the code,
  reads `/user` + `/user/orgs`, and intersects slugs with `github_orgs`
  mappings: one match mints a session; many mint a 5-minute `prec_`
  pre-session the UI resolves via `POST /v1/auth/github/select`; zero →
  `#sso_error=no_org`.
- Sessions carry `{sub: github_login, org: org_id, exp}` — no server-side
  session table. `_require_auth` accepts `pms_` after admin-token and
  `pmk_` resolution and returns the bound `org_id`; `whoami` reports
  `auth="sso"`, `role="member"`, `subject=<login>`.
- Sessions are **member-only**: SSO is member onboarding. Admin keys remain
  issued by deployment/org admins — a leaked OAuth client secret cannot
  mint admin access.
- The minted token travels in the URL **fragment** (`#sso_token=…`), which
  never reaches server logs, referers, or the Next proxy's access log.
- Secret chain: `ATTESTLINE_SSO_SECRET` → derived from the API token →
  ephemeral per-process (sessions die on restart; documented).
- GHES supported via `ATTESTLINE_GITHUB_API_BASE` / `ATTESTLINE_GITHUB_OAUTH_BASE`.

## Alternatives Considered
- **SSO mints `pmk_` keys:** keys never expire and can only be returned
  once — a returning user would either accumulate live credentials until
  someone revokes them, or be locked out. Sessions expire on their own;
  keys remain for CI/automation.
- **OIDC-generic first:** broader reach, but needs discovery/JWKS plumbing
  and a claims-mapping model before any provider works. GitHub OAuth is one
  API pair and covers the actual tenant population; OIDC can layer on the
  same session-token mechanism later (the verifier is the only
  provider-specific piece).
- **Server-side session table:** revocation-free expiry is the goal; a table
  adds a store + sweep for marginal benefit while sessions default to a
  12-hour TTL (`ATTESTLINE_SSO_TTL_HOURS`, minimum 1, no maximum).

## Consequences & Failure Modes
- Issued sessions can only be invalidated by rotating `ATTESTLINE_SSO_SECRET`
  (kills all sessions) or deleting the org (resolve fails → 401). Removing a
  `github_orgs` mapping blocks *new* sign-ins only — existing sessions live
  out their TTL.
- `GET /user/orgs` reads the first page (100 orgs); a user in >100 GitHub
  orgs whose match falls past page one gets `no_org` — acceptable, noted.
- SSO events (`sso_session_minted`, `sso_denied` with reason) flow through
  the `attestline.audit` funnel into the persisted store like every other
  security event.
