"use client";

import { useEffect, useState } from "react";
import { getOrgMe, getSSOStatus, getWhoAmI } from "@/lib/api";
import type { OrgView, SSOStatus, WhoAmI } from "@/lib/types";

function timeAgo(iso: string | null | undefined): string | null {
  if (!iso) return null;
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) return null;
  const mins = Math.max(0, Math.round((Date.now() - then) / 60000));
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins}m ago`;
  const hours = Math.floor(mins / 60);
  if (hours < 24) return `${hours}h ago`;
  return `${Math.floor(hours / 24)}d ago`;
}

function initials(subject: string): string {
  const parts = subject.trim().split(/[\s@._-]+/).filter(Boolean);
  if (parts.length === 0) return "?";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[1][0]).toUpperCase();
}

function Chip({
  tone,
  children,
}: {
  tone: "ok" | "warn" | "info" | "off";
  children: React.ReactNode;
}) {
  const cls =
    tone === "ok"
      ? "org-chip org-chip-ok"
      : tone === "warn"
        ? "org-chip org-chip-warn"
        : tone === "info"
          ? "org-chip org-chip-info"
          : "org-chip";
  return <span className={cls}>{children}</span>;
}

interface CapabilityRow {
  capability: string;
  detail: string;
  admin: boolean;
  orgAdmin: boolean;
  member: boolean;
  sso: boolean;
}

// Derived from api/server.py authz helpers:
//   _require_admin      → deployment admin token only (org keys get 403)
//   _require_org_admin  → deployment admin OR org key with role=admin
//   _require_auth       → any valid org credential (key or SSO session)
const CAPABILITIES: CapabilityRow[] = [
  {
    capability: "Index repos · run audits · read findings",
    detail: "POST /v1/index · /v1/drift · /v1/audit-runs · artifacts · spec files",
    admin: true,
    orgAdmin: true,
    member: true,
    sso: true,
  },
  {
    capability: "View org profile · usage · audit log",
    detail: "GET /v1/orgs/{id} · /v1/audit-log · /v1/whoami",
    admin: true,
    orgAdmin: true,
    member: true,
    sso: true,
  },
  {
    capability: "Issue & revoke API keys",
    detail: "POST /v1/orgs/{id}/keys · …/keys/{key_id}/revoke",
    admin: true,
    orgAdmin: true,
    member: false,
    sso: false,
  },
  {
    capability: "Edit custom field contracts",
    detail: "PUT/DELETE field-contract endpoints",
    admin: true,
    orgAdmin: true,
    member: false,
    sso: false,
  },
  {
    capability: "Manage billing",
    detail: "checkout · portal · cancel · resume",
    admin: true,
    orgAdmin: true,
    member: false,
    sso: false,
  },
  {
    capability: "Remove a workspace root",
    detail: "DELETE /v1/orgs/{id}/roots/{root}",
    admin: true,
    orgAdmin: true,
    member: false,
    sso: false,
  },
  {
    capability: "Add workspace roots",
    detail: "PUT /v1/orgs/{id}/roots — deployment admin only",
    admin: true,
    orgAdmin: false,
    member: false,
    sso: false,
  },
  {
    capability: "Manage GitHub org allowlist",
    detail: "PUT /v1/orgs/{id}/github-orgs",
    admin: true,
    orgAdmin: false,
    member: false,
    sso: false,
  },
  {
    capability: "GitHub App credentials",
    detail: "manifest · code conversion · installation token",
    admin: true,
    orgAdmin: false,
    member: false,
    sso: false,
  },
  {
    capability: "Deployment metrics · cache clear",
    detail: "GET /metrics · POST /v1/cache/clear",
    admin: true,
    orgAdmin: false,
    member: false,
    sso: false,
  },
];

function Mark({ allowed }: { allowed: boolean }) {
  return allowed ? (
    <span className="roles-mark roles-mark-ok">✓</span>
  ) : (
    <span className="roles-mark">—</span>
  );
}

export default function MembersRolesView({
  active = true,
  onOpenApiAccess,
  onOpenOrg,
  onOpenBilling,
}: {
  active?: boolean;
  onOpenApiAccess?: () => void;
  onOpenOrg?: () => void;
  onOpenBilling?: () => void;
}) {
  const [org, setOrg] = useState<OrgView | null>(null);
  const [me, setMe] = useState<WhoAmI | null>(null);
  const [sso, setSso] = useState<SSOStatus | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!active) return;
    let cancelled = false;
    setError(null);
    getOrgMe()
      .then((o) => {
        if (!cancelled) setOrg(o);
      })
      .catch((e: unknown) => {
        if (!cancelled)
          setError(e instanceof Error ? e.message : "Failed to load org");
      });
    getWhoAmI()
      .then((w) => {
        if (!cancelled) setMe(w);
      })
      .catch(() => {});
    getSSOStatus()
      .then((s) => {
        if (!cancelled) setSso(s);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [active]);

  const members = org?.sso_members ?? [];
  const keys = org?.keys.filter((k) => !k.revoked) ?? [];
  const adminKeys = keys.filter((k) => k.role === "admin").length;
  const memberKeys = keys.length - adminKeys;

  const authLabel =
    me?.auth === "admin"
      ? "deployment admin token"
      : me?.auth === "org-key"
        ? `org key · ${me.role ?? "member"}`
        : me?.auth === "sso"
          ? "SSO session"
          : me?.auth === "open"
            ? "open (no auth configured)"
            : "not signed in";

  return (
    <div className="roles-view">
      <div className="roles-head">
        <div>
          <h1 className="roles-title">Members &amp; roles</h1>
          <p className="roles-sub">
            {org ? org.name : "Organization"} · {members.length} SSO{" "}
            {members.length === 1 ? "member" : "members"} · {keys.length}{" "}
            active {keys.length === 1 ? "key" : "keys"}
          </p>
        </div>
        <div className="roles-head-right">
          <Chip tone="info">YOU: {authLabel}</Chip>
          {sso && (
            <Chip tone={sso.github_sso ? "ok" : "warn"}>
              GITHUB SSO {sso.github_sso ? "CONFIGURED" : "NOT CONFIGURED"}
            </Chip>
          )}
        </div>
      </div>

      {error && <div className="roles-error">{error}</div>}

      <div className="roles-grid">
        <section className="roles-card">
          <div className="roles-card-head">
            <h2>SSO members</h2>
            <span className="roles-count mono">
              {members.length} recorded
            </span>
          </div>
          {members.length === 0 ? (
            <p className="roles-empty">
              No SSO members yet. Members are provisioned automatically on
              first GitHub sign-in — there are no invites, names, or emails
              stored.
            </p>
          ) : (
            <ul className="roles-member-list">
              {members.map((m) => (
                <li key={m.subject} className="roles-member">
                  <span className="roles-avatar" aria-hidden="true">
                    {initials(m.subject)}
                  </span>
                  <div className="roles-member-main">
                    <div className="roles-member-subject mono">
                      {m.subject}
                    </div>
                    <div className="roles-member-meta mono">
                      {m.sign_in_count} sign-in
                      {m.sign_in_count === 1 ? "" : "s"}
                      {timeAgo(m.last_seen_at)
                        ? ` · last seen ${timeAgo(m.last_seen_at)}`
                        : ""}
                    </div>
                  </div>
                  <Chip tone="info">member</Chip>
                </li>
              ))}
            </ul>
          )}
          <p className="roles-note">
            SSO members get member-level access to their org&apos;s data. Role
            assignment is not per-member — it comes from the credential type.
          </p>
        </section>

        <section className="roles-card">
          <div className="roles-card-head">
            <h2>API keys</h2>
            <button
              type="button"
              className="roles-link"
              onClick={onOpenApiAccess}
            >
              Manage →
            </button>
          </div>
          {keys.length === 0 ? (
            <p className="roles-empty">
              No active API keys. Issue one from API access to give scripts
              and CI member- or admin-level access.
            </p>
          ) : (
            <ul className="roles-key-list">
              {keys.map((k) => (
                <li key={k.key_id} className="roles-key">
                  <div className="roles-key-main">
                    <div className="roles-key-label">
                      {k.label || k.key_id}
                    </div>
                    <div className="roles-key-meta mono">
                      {k.key_id} · created {k.created_at.slice(0, 10)}
                      {k.last_used_at
                        ? ` · used ${timeAgo(k.last_used_at)}`
                        : " · never used"}
                    </div>
                  </div>
                  <Chip tone={k.role === "admin" ? "warn" : "info"}>
                    {k.role}
                  </Chip>
                </li>
              ))}
            </ul>
          )}
          <p className="roles-note mono">
            {adminKeys} admin · {memberKeys} member
          </p>
        </section>
      </div>

      <section className="roles-card roles-matrix-card">
        <div className="roles-card-head">
          <h2>What each credential can do</h2>
          <span className="roles-count mono">
            from api/server.py authz
          </span>
        </div>
        <div className="roles-table-wrap">
          <table className="roles-table">
            <thead>
              <tr>
                <th>Capability</th>
                <th>Deploy admin</th>
                <th>Org admin key</th>
                <th>Org member key</th>
                <th>SSO member</th>
              </tr>
            </thead>
            <tbody>
              {CAPABILITIES.map((row) => (
                <tr key={row.capability}>
                  <td>
                    <div className="roles-cap">{row.capability}</div>
                    <div className="roles-cap-detail mono">{row.detail}</div>
                  </td>
                  <td>
                    <Mark allowed={row.admin} />
                  </td>
                  <td>
                    <Mark allowed={row.orgAdmin} />
                  </td>
                  <td>
                    <Mark allowed={row.member} />
                  </td>
                  <td>
                    <Mark allowed={row.sso} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="roles-note">
          Four credential types exist: the deployment admin token, org API
          keys (admin or member), and SSO sessions (member-equivalent). There
          are no Owner/Viewer roles, no per-member assignments, and no custom
          roles — Paper&apos;s four-tier matrix and seat counts don&apos;t
          exist in the backend.
        </p>
      </section>

      <div className="roles-footer">
        <span>
          Role changes happen by issuing or revoking keys — every change is
          audit-logged.
        </span>
        {onOpenBilling && (
          <button type="button" className="roles-link" onClick={onOpenBilling}>
            Billing →
          </button>
        )}
        {onOpenOrg && (
          <button type="button" className="roles-link" onClick={onOpenOrg}>
            Organization →
          </button>
        )}
      </div>
    </div>
  );
}
