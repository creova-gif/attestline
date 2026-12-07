"use client";

import { useCallback, useEffect, useState } from "react";
import {
  ApiError,
  getAuditLog,
  getOrgMe,
  getSSOStatus,
  issueOrgKey,
  revokeOrgKey,
} from "@/lib/api";
import type { AuditEvent, OrgApiKeyView, OrgView } from "@/lib/types";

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

function shortDate(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toISOString().slice(0, 10);
}

function initials(label: string): string {
  const parts = label.trim().split(/[\s@._-]+/).filter(Boolean);
  if (parts.length === 0) return "?";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[1][0]).toUpperCase();
}

function download(filename: string, content: string, mime: string) {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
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

export default function OrgSecurityView({
  active = true,
  prdMarkdown,
  onOpenAuditLog,
  onOpenSecurity,
  onOpenDisconnect,
  onOpenApiAccess,
}: {
  active?: boolean;
  prdMarkdown: string;
  onOpenAuditLog?: () => void;
  onOpenSecurity?: () => void;
  onOpenDisconnect?: () => void;
  onOpenApiAccess?: () => void;
}) {
  const [org, setOrg] = useState<OrgView | null>(null);
  const [ssoGitHub, setSsoGitHub] = useState<boolean | null>(null);
  const [auditEvents, setAuditEvents] = useState<AuditEvent[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [keyLabel, setKeyLabel] = useState("");
  const [keyRole, setKeyRole] = useState<"admin" | "member">("member");
  const [keyFormOpen, setKeyFormOpen] = useState(false);
  const [issuedKey, setIssuedKey] = useState<string | null>(null);
  const [revokeTarget, setRevokeTarget] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [o, sso, log] = await Promise.allSettled([
        getOrgMe(),
        getSSOStatus(),
        getAuditLog({ limit: 8 }),
      ]);
      if (o.status === "fulfilled") {
        setOrg(o.value);
        setLoadError(null);
      } else {
        setLoadError(
          o.reason instanceof Error ? o.reason.message : String(o.reason),
        );
      }
      setSsoGitHub(
        sso.status === "fulfilled" ? sso.value.github_sso : null,
      );
      setAuditEvents(log.status === "fulfilled" ? log.value.events : null);
    } catch (exc) {
      setLoadError(exc instanceof Error ? exc.message : String(exc));
    }
  }, []);

  useEffect(() => {
    if (active) void load();
  }, [active, load]);

  const refreshOrg = async () => {
    try {
      setOrg(await getOrgMe());
    } catch {
      /* org state refresh is best-effort */
    }
  };

  const createKey = async () => {
    if (!org) return;
    setBusy("key");
    setActionError(null);
    setNote(null);
    try {
      const res = await issueOrgKey({
        org_id: org.org_id,
        label: keyLabel.trim(),
        role: keyRole,
      });
      setIssuedKey(res.api_key);
      setKeyLabel("");
      setKeyFormOpen(false);
      await refreshOrg();
      setNote(`Key issued (${res.key_id}) — copy it now, it is shown once.`);
    } catch (exc) {
      if (exc instanceof ApiError && exc.status === 403) {
        setActionError(
          "Issuing keys requires an admin-role org key — member keys cannot create keys.",
        );
      } else {
        setActionError(
          exc instanceof Error ? exc.message : String(exc),
        );
      }
    } finally {
      setBusy(null);
    }
  };

  const revokeKey = async (key: OrgApiKeyView) => {
    if (!org) return;
    setBusy(`revoke-${key.key_id}`);
    setActionError(null);
    setNote(null);
    try {
      await revokeOrgKey({ org_id: org.org_id, key_id: key.key_id });
      setRevokeTarget(null);
      await refreshOrg();
      setNote(`Key ${key.label || key.key_id} revoked.`);
    } catch (exc) {
      if (exc instanceof ApiError && exc.status === 403) {
        setActionError(
          "Revoking keys requires an admin-role org key — member keys cannot revoke keys.",
        );
      } else {
        setActionError(
          exc instanceof Error ? exc.message : String(exc),
        );
      }
    } finally {
      setBusy(null);
    }
  };

  const exportAudit = async () => {
    setNote(null);
    try {
      const res = await getAuditLog({ limit: 1000 });
      download(
        `attestline-audit-${new Date().toISOString().slice(0, 10)}.json`,
        JSON.stringify(res.events, null, 2),
        "application/json",
      );
      setNote(`Exported ${res.events.length} audit events.`);
    } catch (exc) {
      setNote(
        `Audit export failed: ${exc instanceof Error ? exc.message : String(exc)}`,
      );
    }
  };

  const exportSpec = () => {
    if (!prdMarkdown.trim()) {
      setNote("No spec markdown loaded — nothing to export.");
      return;
    }
    download("PROJECT_SPEC.md", prdMarkdown, "text/markdown");
    setNote("Specification exported.");
  };

  const activeKeys = org ? org.keys.filter((k) => !k.revoked) : [];
  const revokedKeys = org ? org.keys.filter((k) => k.revoked) : [];
  const members = org?.sso_members ?? [];

  return (
    <section className="pane-spec" aria-labelledby="orgsec-heading">
      <div className="pane-head">
        <h2 id="orgsec-heading" className="sr-only">
          Organization &amp; security
        </h2>
        <span className="tab on">Organization</span>
        <span className="meta-right">
          {org ? `${org.name} · ${org.plan}` : ""}
        </span>
      </div>

      <div className="scroll orgsec-wrap">
        {loadError ? (
          <p className="error-banner" role="alert">
            Could not load organization: {loadError}
          </p>
        ) : org === null ? (
          <p className="field-note">Loading organization…</p>
        ) : (
          <div className="orgsec-grid">
            <div className="orgsec-main">
              {/* Org profile */}
              <div className="orgsec-card">
                <div className="orgsec-card-head">
                  <span className="orgsec-card-title">Organization</span>
                  <Chip tone="info">PLAN: {org.plan.toUpperCase()}</Chip>
                </div>
                <div className="orgsec-org-row">
                  <span className="orgsec-avatar">
                    {initials(org.name)}
                  </span>
                  <div className="orgsec-org-meta">
                    <span className="orgsec-org-name">{org.name}</span>
                    <span className="orgsec-org-sub mono">
                      workspace created {shortDate(org.created_at)} ·{" "}
                      {org.workspace_roots.length} repo
                      {org.workspace_roots.length === 1 ? "" : "s"} connected
                      {" · "}
                      {org.usage_count}/
                      {org.monthly_request_quota} requests this period
                    </span>
                  </div>
                  <Chip
                    tone={
                      org.plan_status === "active" ? "ok" : "warn"
                    }
                  >
                    {org.plan_status.toUpperCase()}
                  </Chip>
                </div>
                <p className="field-note">
                  Org profile fields (name, plan) are managed through the API
                  and CLI — there is no in-app rename.
                </p>
              </div>

              {/* Members */}
              <div className="orgsec-card">
                <div className="orgsec-card-head">
                  <span className="orgsec-card-title">
                    Members · {members.length}
                  </span>
                  <span className="orgsec-card-note">
                    Membership is via GitHub SSO — there is no invite API
                  </span>
                </div>
                {members.length === 0 ? (
                  <p className="field-note">
                    No SSO members yet — identities appear here after a GitHub
                    SSO sign-in against this org.
                  </p>
                ) : (
                  <div className="orgsec-members">
                    {members.map((m) => (
                      <div key={m.subject} className="orgsec-member">
                        <span className="orgsec-avatar orgsec-avatar-sm">
                          {initials(m.subject)}
                        </span>
                        <div className="orgsec-member-meta">
                          <span className="orgsec-member-name mono">
                            {m.subject}
                          </span>
                          <span className="orgsec-org-sub">
                            {m.sign_in_count} sign-in
                            {m.sign_in_count === 1 ? "" : "s"} · last seen{" "}
                            {timeAgo(m.last_seen_at) ?? shortDate(m.last_seen_at)}
                          </span>
                        </div>
                        <Chip tone="info">SSO</Chip>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* API keys */}
              <div className="orgsec-card">
                <div className="orgsec-card-head">
                  <span className="orgsec-card-title">API keys</span>
                  <button
                    type="button"
                    className="int-link"
                    onClick={() => {
                      setKeyFormOpen((v) => !v);
                      setIssuedKey(null);
                    }}
                  >
                    {keyFormOpen ? "Close" : "+ Create key"}
                  </button>
                </div>

                {issuedKey ? (
                  <div className="orgsec-issued">
                    <span className="mono orgsec-issued-label">
                      pmk_… shown once — store it now
                    </span>
                    <div className="orgsec-issued-row">
                      <code className="orgsec-issued-key">{issuedKey}</code>
                      <button
                        type="button"
                        className="int-link"
                        onClick={() => {
                          void navigator.clipboard.writeText(issuedKey);
                          setNote("Key copied to clipboard.");
                        }}
                      >
                        Copy
                      </button>
                    </div>
                  </div>
                ) : null}

                {keyFormOpen ? (
                  <div className="orgsec-keyform">
                    <input
                      className="orgsec-input"
                      type="text"
                      placeholder="Label (e.g. CI drift gate)"
                      value={keyLabel}
                      onChange={(e) => setKeyLabel(e.target.value)}
                    />
                    <select
                      className="orgsec-input"
                      value={keyRole}
                      onChange={(e) =>
                        setKeyRole(e.target.value as "admin" | "member")
                      }
                    >
                      <option value="member">member — repo access only</option>
                      <option value="admin">
                        admin — keys, roots, GitHub orgs
                      </option>
                    </select>
                    <button
                      type="button"
                      className="btn ghost"
                      disabled={busy === "key"}
                      onClick={() => void createKey()}
                    >
                      {busy === "key" ? "Issuing…" : "Issue key"}
                    </button>
                  </div>
                ) : null}

                {org.keys.length === 0 ? (
                  <p className="field-note">
                    No API keys yet — issue one for CI or local CLI access.
                  </p>
                ) : (
                  <div className="orgsec-keys">
                    {[...activeKeys, ...revokedKeys].map((k) => (
                      <div
                        key={k.key_id}
                        className={`orgsec-keyrow${k.revoked ? " revoked" : ""}`}
                      >
                        <span className="mono orgsec-key-id">
                          pmk_…{k.key_id.slice(-4)}
                        </span>
                        <div className="orgsec-key-meta">
                          <span className="orgsec-key-label">
                            {k.label || "unlabeled"}
                          </span>
                          <span className="orgsec-org-sub">
                            created {shortDate(k.created_at)}
                            {k.last_used_at
                              ? ` · last used ${timeAgo(k.last_used_at)}`
                              : " · never used"}
                          </span>
                        </div>
                        <Chip tone={k.role === "admin" ? "warn" : "info"}>
                          {k.role.toUpperCase()}
                        </Chip>
                        {k.revoked ? (
                          <Chip tone="off">REVOKED</Chip>
                        ) : revokeTarget === k.key_id ? (
                          <span className="orgsec-revoke-confirm">
                            <button
                              type="button"
                              className="int-link orgsec-danger-link"
                              disabled={busy === `revoke-${k.key_id}`}
                              onClick={() => void revokeKey(k)}
                            >
                              {busy === `revoke-${k.key_id}`
                                ? "Revoking…"
                                : "Confirm"}
                            </button>
                            <button
                              type="button"
                              className="int-link"
                              onClick={() => setRevokeTarget(null)}
                            >
                              Keep
                            </button>
                          </span>
                        ) : (
                          <button
                            type="button"
                            className="int-link"
                            onClick={() => setRevokeTarget(k.key_id)}
                          >
                            Revoke
                          </button>
                        )}
                      </div>
                    ))}
                  </div>
                )}
                <div className="orgsec-card-foot">
                  <span className="field-note">
                    Keys are shown once at creation — only SHA-256 hashes are
                    stored.
                  </span>
                  <span className="mono orgsec-foot-stat">
                    {activeKeys.length} ACTIVE · {revokedKeys.length} REVOKED
                  </span>
                </div>
              </div>

              {/* Connected repositories */}
              <div className="orgsec-card">
                <div className="orgsec-card-head">
                  <span className="orgsec-card-title">
                    Connected repositories
                  </span>
                  {onOpenDisconnect ? (
                    <button
                      type="button"
                      className="int-link"
                      onClick={onOpenDisconnect}
                    >
                      Manage →
                    </button>
                  ) : null}
                </div>
                {org.workspace_roots.length === 0 &&
                org.github_orgs.length === 0 ? (
                  <p className="field-note">
                    No workspace roots or GitHub orgs configured.
                  </p>
                ) : (
                  <div className="orgsec-repos">
                    {org.workspace_roots.map((root) => (
                      <div key={root} className="orgsec-repo">
                        <span className="mono">{root}</span>
                        <Chip tone="ok">INDEXED</Chip>
                      </div>
                    ))}
                    {org.github_orgs.map((g) => (
                      <div key={g} className="orgsec-repo">
                        <span className="mono">github: {g}</span>
                        <Chip tone="info">ALLOWLISTED</Chip>
                      </div>
                    ))}
                  </div>
                )}
                <p className="field-note">
                  Workspace roots gate which local paths the API will index and
                  serve files from. Removing a root lives in the Disconnect
                  view; GitHub org allowlists are edited under API access.
                </p>
              </div>
            </div>

            <div className="orgsec-side">
              {/* Identity & SSO */}
              <div className="orgsec-card">
                <div className="orgsec-card-head">
                  <span className="orgsec-card-title">Identity &amp; SSO</span>
                  <Chip tone={ssoGitHub ? "ok" : "warn"}>
                    {ssoGitHub
                      ? "SSO ENFORCED"
                      : ssoGitHub === false
                        ? "SSO NOT CONFIGURED"
                        : "SSO STATUS UNKNOWN"}
                  </Chip>
                </div>
                <p className="field-note">
                  {ssoGitHub
                    ? "GitHub SSO is enabled — members authenticate via GitHub OAuth and land in this org automatically."
                    : ssoGitHub === false
                      ? "GitHub SSO is not configured on this deployment — org access currently relies on API keys only."
                      : "Could not reach the SSO status endpoint."}
                </p>
                <p className="field-note">
                  SCIM provisioning is not implemented — membership is created
                  on first SSO sign-in.
                </p>
              </div>

              {/* Webhook secrets */}
              <div className="orgsec-card">
                <div className="orgsec-card-head">
                  <span className="orgsec-card-title">Webhook secrets</span>
                  <Chip tone="info">HMAC-SHA256</Chip>
                </div>
                <div className="orgsec-secrets">
                  <div className="orgsec-secret">
                    <span className="mono">whsec_…configured</span>
                    <span className="orgsec-org-sub">
                      /v1/webhooks/github
                    </span>
                  </div>
                  <div className="orgsec-secret">
                    <span className="mono">whsec_…configured</span>
                    <span className="orgsec-org-sub">
                      /v1/webhooks/linear · /v1/webhooks/jira
                    </span>
                  </div>
                </div>
                <p className="field-note">
                  Secrets are deployment env vars
                  (ATTESTLINE_*_WEBHOOK_SECRET), not manageable in-app — rotate by
                  updating the env and redeploying. Inbound deliveries are
                  signature-verified; unsigned or bad-signature posts are
                  rejected.
                </p>
              </div>

              {/* Audit log tail */}
              <div className="orgsec-card">
                <div className="orgsec-card-head">
                  <span className="orgsec-card-title">Audit event log</span>
                  {onOpenAuditLog ? (
                    <button
                      type="button"
                      className="int-link"
                      onClick={onOpenAuditLog}
                    >
                      View full log →
                    </button>
                  ) : null}
                </div>
                {auditEvents === null ? (
                  <p className="field-note">Loading…</p>
                ) : auditEvents.length === 0 ? (
                  <p className="field-note">No audit events recorded yet.</p>
                ) : (
                  <div className="orgsec-audit mono">
                    {auditEvents.map((e, i) => (
                      <div key={i} className="orgsec-audit-row">
                        <span className="orgsec-audit-ts">
                          {e.timestamp.slice(0, 16).replace("T", " ")}Z
                        </span>{" "}
                        {e.event}
                      </div>
                    ))}
                  </div>
                )}
                <div className="orgsec-card-foot">
                  <span className="field-note">
                    Events are append-only records written by the API — the
                    store is bounded rotation, not indefinite retention.
                  </span>
                  <span className="mono orgsec-foot-stat">
                    {auditEvents?.length ?? 0} SHOWN
                  </span>
                </div>
              </div>

              {/* Export */}
              <div className="orgsec-card">
                <div className="orgsec-card-head">
                  <div>
                    <span className="orgsec-card-title">
                      Workspace data export
                    </span>
                    <p className="field-note">
                      Specs, audit history, and index manifests as portable
                      files — no lock-in.
                    </p>
                  </div>
                </div>
                <div className="orgsec-export-row">
                  <button
                    type="button"
                    className="btn ghost"
                    onClick={() => void exportAudit()}
                  >
                    ⇩ Audit log (.json)
                  </button>
                  <button
                    type="button"
                    className="btn ghost"
                    onClick={exportSpec}
                  >
                    ⇩ Spec (.md)
                  </button>
                </div>
                <p className="field-note">
                  Full-fidelity export (signed bundle) is not implemented —
                  these two downloads cover the portable data the API holds.
                </p>
              </div>

              {/* Danger zone */}
              <div className="orgsec-card orgsec-danger">
                <span className="mono orgsec-danger-label">
                  ⚠ DANGER ZONE
                </span>
                <div className="orgsec-danger-row">
                  <div>
                    <span className="orgsec-danger-title">
                      Delete workspace
                    </span>
                    <p className="field-note">
                      Workspace deletion is not exposed via the API. The
                      supported teardown is removing every workspace root
                      (Disconnect view) and revoking all keys (API access).
                    </p>
                  </div>
                  <button
                    type="button"
                    className="btn ghost"
                    disabled
                    title="Not supported via the API"
                  >
                    Delete workspace
                  </button>
                </div>
                <div className="orgsec-export-row">
                  {onOpenDisconnect ? (
                    <button
                      type="button"
                      className="int-link"
                      onClick={onOpenDisconnect}
                    >
                      Disconnect all repos →
                    </button>
                  ) : null}
                  {onOpenApiAccess ? (
                    <button
                      type="button"
                      className="int-link"
                      onClick={onOpenApiAccess}
                    >
                      Manage keys →
                    </button>
                  ) : null}
                </div>
              </div>

              {/* Data handling */}
              <div className="orgsec-card">
                <div className="orgsec-card-head">
                  <span className="orgsec-card-title">Data handling</span>
                  {onOpenSecurity ? (
                    <button
                      type="button"
                      className="int-link"
                      onClick={onOpenSecurity}
                    >
                      Full security page →
                    </button>
                  ) : null}
                </div>
                <p className="field-note">
                  Specs, contract indexes, cited file contents, and org
                  metadata are stored server-side; API keys are SHA-256 hashed;
                  webhook deliveries are HMAC-verified. See the Security view
                  for the full data-flow map and what is never sent.
                </p>
              </div>
            </div>
          </div>
        )}

        {actionError ? (
          <p className="error-banner" role="alert">
            {actionError}
          </p>
        ) : null}
        {note ? <p className="field-note">{note}</p> : null}
      </div>
    </section>
  );
}
