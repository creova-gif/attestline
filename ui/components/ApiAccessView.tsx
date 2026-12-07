"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  createOrg,
  getOrgMe,
  getWhoAmI,
  issueOrgKey,
  listOrgs,
  removeOrgRoot,
  revokeOrgKey,
  setOrgGitHubOrgs,
  setOrgRoots,
} from "@/lib/api";
import type { OrgView, WhoAmI } from "@/lib/types";
import MemberTable from "@/components/MemberTable";

function KeyTable({
  org,
  admin,
  onRevoke,
  busy,
}: {
  org: OrgView;
  admin: boolean;
  onRevoke: (keyId: string) => void;
  busy: boolean;
}) {
  if (org.keys.length === 0) {
    return <p className="empty-note">No keys issued for this org.</p>;
  }
  return (
    <>
      {org.keys.map((key) => (
        <div className="api-key" key={key.key_id}>
          <span className="rid mono">{key.key_id}</span>
          <span className="api-key-meta">
            <span className={`chip ${key.revoked ? "d" : "v"}`}>
              {key.revoked ? "revoked" : "active"}
            </span>{" "}
            <span className={`chip ${key.role === "admin" ? "w" : ""}`}>
              {key.role}
            </span>{" "}
            {key.label ? <span className="cite">{key.label}</span> : null}
          </span>
          <span className="api-key-usage field-note">
            issued {key.created_at}
            {key.last_used_at ? ` · last used ${key.last_used_at}` : ""}
          </span>
          {admin && !key.revoked ? (
            <button
              type="button"
              className="btn ghost"
              disabled={busy}
              onClick={() => onRevoke(key.key_id)}
            >
              Revoke
            </button>
          ) : null}
        </div>
      ))}
    </>
  );
}

export default function ApiAccessView({
  active = true,
  onOpenSignIn,
}: {
  active?: boolean;
  onOpenSignIn?: () => void;
}) {
  const [who, setWho] = useState<WhoAmI | null>(null);
  const [orgs, setOrgs] = useState<OrgView[]>([]);
  const [selected, setSelected] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [revealedKey, setRevealedKey] = useState<string | null>(null);
  const [newOrgName, setNewOrgName] = useState("");
  const [keyLabel, setKeyLabel] = useState("");
  const [keyRole, setKeyRole] = useState<"admin" | "member">("member");
  const [rootsText, setRootsText] = useState("");
  const [confirmDisconnect, setConfirmDisconnect] = useState<string | null>(
    null,
  );
  const [githubOrgsText, setGithubOrgsText] = useState("");
  const latestRequest = useRef(0);
  const rootsDirty = useRef(false);
  const githubOrgsDirty = useRef(false);
  // Version counters distinguish edits made *while a save is pending* from
  // the state that save persisted — clearing dirty unconditionally would
  // let the post-save reload clobber text the user just typed.
  const rootsVersion = useRef(0);
  const githubOrgsVersion = useRef(0);

  // Deployment admin: list all orgs + create. Org admin (role on an org
  // key): manage keys for their own org only. SSO sessions are org-scoped
  // member credentials — never deployment admin.
  const deploymentAdmin =
    who !== null && (who.auth === "admin" || who.auth === "open");
  const admin = deploymentAdmin || who?.role === "admin";
  const currentOrg = admin
    ? orgs.find((o) => o.org_id === selected) ?? null
    : orgs[0] ?? null;

  const load = useCallback(
    async (preferOrg?: string) => {
      const requestId = ++latestRequest.current;
      setBusy(true);
      setError(null);
      try {
        const identity = await getWhoAmI();
        if (identity.auth === "org-key" || identity.auth === "sso") {
          const mine = await getOrgMe();
          if (requestId !== latestRequest.current) return;
          setWho(identity);
          setOrgs([mine]);
          setSelected(mine.org_id);
          if (!rootsDirty.current) {
            setRootsText(mine.workspace_roots.join("\n"));
          }
          if (!githubOrgsDirty.current) {
            setGithubOrgsText(mine.github_orgs.join("\n"));
          }
        } else {
          const list = await listOrgs();
          if (requestId !== latestRequest.current) return;
          setWho(identity);
          setOrgs(list.orgs);
          const wanted = preferOrg ?? selected;
          const nextSelected =
            wanted && list.orgs.some((o) => o.org_id === wanted)
              ? wanted
              : (list.orgs[0]?.org_id ?? "");
          setSelected(nextSelected);
          const org = list.orgs.find((o) => o.org_id === nextSelected);
          // Keep each unsaved draft only while the same org stays
          // selected — a draft belongs to the org it was typed against.
          if (!rootsDirty.current || nextSelected !== selected) {
            rootsDirty.current = false;
            setRootsText(org?.workspace_roots.join("\n") ?? "");
          }
          if (!githubOrgsDirty.current || nextSelected !== selected) {
            githubOrgsDirty.current = false;
            setGithubOrgsText(org?.github_orgs.join("\n") ?? "");
          }
        }
      } catch (exc) {
        if (requestId === latestRequest.current) {
          setError(exc instanceof Error ? exc.message : String(exc));
        }
      } finally {
        if (requestId === latestRequest.current) setBusy(false);
      }
    },
    [selected],
  );

  useEffect(() => {
    // Loads on first activation and refreshes on every reactivation —
    // the view stays mounted while hidden, so orgs can go stale.
    if (!active) return;
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active]);

  const selectOrg = (orgId: string) => {
    // Invalidate any in-flight refresh — its completion must not restore
    // the pre-selection org or discard this draft.
    latestRequest.current += 1;
    setBusy(false);
    setSelected(orgId);
    const org = orgs.find((o) => o.org_id === orgId);
    rootsDirty.current = false;
    setRootsText(org?.workspace_roots.join("\n") ?? "");
    githubOrgsDirty.current = false;
    setGithubOrgsText(org?.github_orgs.join("\n") ?? "");
    setRevealedKey(null);
  };

  const run = async (
    action: () => Promise<void>,
    preferOrg?: () => string | undefined,
  ) => {
    setBusy(true);
    setError(null);
    try {
      await action();
      await load(preferOrg?.());
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : String(exc));
    } finally {
      setBusy(false);
    }
  };

  const onCreateOrg = () => {
    let createdId = "";
    return run(
      async () => {
        const result = await createOrg({ name: newOrgName.trim() });
        createdId = result.org.org_id;
        setRevealedKey(result.api_key);
        setNewOrgName("");
      },
      () => createdId || undefined,
    );
  };

  const onIssueKey = () =>
    run(async () => {
      if (!selected) return;
      const result = await issueOrgKey({
        org_id: selected,
        label: keyLabel.trim(),
        role: keyRole,
      });
      setRevealedKey(result.api_key);
      setKeyLabel("");
      setKeyRole("member");
    });

  const onSaveRoots = () =>
    run(async () => {
      if (!selected) return;
      const roots = rootsText
        .split("\n")
        .map((r) => r.trim())
        .filter(Boolean);
      const savedVersion = rootsVersion.current;
      await setOrgRoots({ org_id: selected, workspace_roots: roots });
      if (rootsVersion.current === savedVersion) rootsDirty.current = false;
    });

  const onDisconnectRoot = (root: string) =>
    run(async () => {
      if (!selected) return;
      await removeOrgRoot({ org_id: selected, root });
      setConfirmDisconnect(null);
    });

  const onSaveGitHubOrgs = () =>
    run(async () => {
      if (!selected) return;
      const slugs = githubOrgsText
        .split("\n")
        .map((s) => s.trim())
        .filter(Boolean);
      const savedVersion = githubOrgsVersion.current;
      await setOrgGitHubOrgs({ org_id: selected, github_orgs: slugs });
      if (githubOrgsVersion.current === savedVersion)
        githubOrgsDirty.current = false;
    });

  return (
    <section className="pane-spec api-view" aria-labelledby="api-access-heading">
      <div className="pane-head">
        <h2 id="api-access-heading" className="sr-only">
          API access
        </h2>
        <span className="tab on">API access</span>
        <span className="meta-right">
          API V1 · STABLE{who ? ` · ${who.auth}` : " · loading…"}
        </span>
      </div>

      <div className="scroll">
        {error ? (
          <p className="error-banner" role="alert">
            {error}
          </p>
        ) : null}

        <div className="form-row">
          <p className="field-note">
            {who && (who.auth === "org-key" || who.auth === "sso")
              ? `Connected as ${who.org_id ?? ""} (${who.auth}${who.subject ? ` · ${who.subject}` : ""}).`
              : "Org-key and GitHub sign-in moved to the Sign in screen."}
          </p>
          {onOpenSignIn ? (
            <button
              type="button"
              className="btn ghost"
              onClick={onOpenSignIn}
            >
              Sign in / switch account
            </button>
          ) : null}
        </div>

        {!who ? (
          <p className="empty-note">
            {busy ? "Resolving identity…" : "No identity data."}
          </p>
        ) : (
          <>
            {!admin ? (
              <p className="field-note">
                Read-only view — issuing, revoking, and root grants need an
                org-admin key or the deployment admin token.
              </p>
            ) : null}

            {deploymentAdmin ? (
              <div className="form-row">
                <label className="rail-field">
                  <span>Organization</span>
                  <select
                    value={selected}
                    onChange={(e) => selectOrg(e.target.value)}
                  >
                    {orgs.length === 0 ? (
                      <option value="">No orgs</option>
                    ) : null}
                    {orgs.map((org) => (
                      <option key={org.org_id} value={org.org_id}>
                        {org.name} ({org.org_id})
                      </option>
                    ))}
                  </select>
                </label>
                <button
                  type="button"
                  className="btn ghost"
                  disabled={busy}
                  onClick={() => void load()}
                >
                  {busy ? "Refreshing…" : "Refresh"}
                </button>
              </div>
            ) : null}

            {deploymentAdmin ? (
              <div className="form-row">
                <label className="rail-field">
                  <span>New organization</span>
                  <input
                    type="text"
                    value={newOrgName}
                    onChange={(e) => setNewOrgName(e.target.value)}
                    placeholder="acme-corp"
                  />
                </label>
                <button
                  type="button"
                  className="btn ghost"
                  disabled={busy || !newOrgName.trim()}
                  onClick={() => void onCreateOrg()}
                >
                  Create org
                </button>
              </div>
            ) : null}

            {revealedKey ? (
              <>
                <p className="field-note">
                  Key issued — shown once, store it now. It cannot be
                  retrieved again.
                </p>
                <p className="mono-block">{revealedKey}</p>
              </>
            ) : null}

            {currentOrg ? (
              <>
                <div className="dash-card">
                  <span className="dash-eyebrow mono">
                    API KEYS · {currentOrg.keys.length} active
                  </span>
                  <p className="field-note">
                    {currentOrg.name} · {currentOrg.workspace_roots.length}{" "}
                    roots · {currentOrg.sso_members.length} sso members ·{" "}
                    {currentOrg.usage_count} req
                    {currentOrg.monthly_request_quota > 0
                      ? `/${currentOrg.monthly_request_quota}`
                      : ""}
                    {currentOrg.usage_period
                      ? ` (${currentOrg.usage_period})`
                      : ""}
                    <span className="mono"> · {currentOrg.org_id}</span>
                  </p>
                  <KeyTable
                  org={currentOrg}
                  admin={admin}
                  busy={busy}
                  onRevoke={(keyId) =>
                    void run(async () => {
                      await revokeOrgKey({
                        org_id: currentOrg.org_id,
                        key_id: keyId,
                      });
                    })
                  }
                />
                </div>

                <div className="dash-card">
                  <span className="dash-eyebrow mono">MEMBERS</span>
                  <MemberTable org={currentOrg} />
                </div>

                {currentOrg.workspace_roots.length > 0 ? (
                  <div className="dash-card">
                    <span className="dash-eyebrow mono">REPOSITORIES</span>
                    <div className="ev-card">
                    {currentOrg.workspace_roots.map((root) => (
                      <div className="ev-card" key={root}>
                        <div className="ev-head">
                          <span className="mono">{root}</span>
                          {admin ? (
                            <button
                              type="button"
                              className="btn ghost"
                              disabled={busy}
                              onClick={() =>
                                setConfirmDisconnect(
                                  confirmDisconnect === root ? null : root,
                                )
                              }
                            >
                              Disconnect
                            </button>
                          ) : null}
                        </div>
                        {confirmDisconnect === root ? (
                          <div className="ev-card" role="alert">
                            <p className="empty-note">
                              Disconnecting <span className="mono">{root}</span>{" "}
                              revokes this org&apos;s access immediately:
                              drift audits, PR checks, and citation
                              verification against it stop working, its
                              cached index is purged, and stored evidence
                              links go stale on next freshness check.
                              Artifact history is retained.
                            </p>
                            <div className="form-row">
                              <button
                                type="button"
                                className="btn"
                                disabled={busy}
                                onClick={() => void onDisconnectRoot(root)}
                              >
                                Confirm disconnect
                              </button>
                              <button
                                type="button"
                                className="btn ghost"
                                disabled={busy}
                                onClick={() => setConfirmDisconnect(null)}
                              >
                                Cancel
                              </button>
                            </div>
                          </div>
                        ) : null}
                      </div>
                    ))}
                    </div>
                  </div>
                ) : null}

                {admin ? (
                  <>
                    <div className="dash-card">
                      <span className="dash-eyebrow mono">CREATE KEY</span>
                      <div className="form-row">
                        <label className="rail-field">
                          <span>Key label</span>
                        <input
                          type="text"
                          value={keyLabel}
                          onChange={(e) => setKeyLabel(e.target.value)}
                          placeholder="ci · laptop · staging"
                        />
                      </label>
                      <label className="rail-field">
                        <span>Role</span>
                        <select
                          value={keyRole}
                          onChange={(e) =>
                            setKeyRole(e.target.value as "admin" | "member")
                          }
                        >
                          <option value="member">member</option>
                          <option value="admin">admin</option>
                        </select>
                      </label>
                      <button
                        type="button"
                        className="btn ghost"
                        disabled={busy}
                        onClick={() => void onIssueKey()}
                      >
                        Issue key
                      </button>
                      </div>
                    </div>

                    {deploymentAdmin ? (
                      <>
                      <div className="dash-card">
                        <span className="dash-eyebrow mono">
                          WORKSPACE ROOTS
                        </span>
                        <label className="rail-field">
                          <span>Workspace roots (one per line)</span>
                          <textarea
                            className="prd-source"
                            rows={4}
                            value={rootsText}
                            onChange={(e) => {
                              rootsDirty.current = true;
                              rootsVersion.current += 1;
                              setRootsText(e.target.value);
                            }}
                          />
                        </label>
                        <p className="field-note">
                          Org keys can only index and audit repositories
                          under these roots. An empty list authenticates
                          but reaches nothing. Roots are the tenant
                          boundary — only the deployment admin can change
                          them.
                        </p>
                        <button
                          type="button"
                          className="btn ghost"
                          disabled={busy}
                          onClick={() => void onSaveRoots()}
                        >
                          Save roots
                        </button>
                      </div>

                      <div className="dash-card">
                        <span className="dash-eyebrow mono">GITHUB SSO</span>
                        <label className="rail-field">
                          <span>
                            GitHub SSO orgs (one slug per line)
                          </span>
                          <textarea
                            className="prd-source"
                            rows={3}
                            value={githubOrgsText}
                            onChange={(e) => {
                              githubOrgsDirty.current = true;
                              githubOrgsVersion.current += 1;
                              setGithubOrgsText(e.target.value);
                            }}
                          />
                        </label>
                        <p className="field-note">
                          Members of these GitHub organizations may sign in
                          and receive a member-role session for this org.
                          Like roots, this is a deployment-admin boundary —
                          empty disables SSO for the org.
                        </p>
                        <button
                          type="button"
                          className="btn ghost"
                          disabled={busy}
                          onClick={() => void onSaveGitHubOrgs()}
                        >
                          Save GitHub orgs
                        </button>
                      </div>
                      </>
                    ) : (
                      <p className="field-note">
                        Workspace roots are set by the deployment admin —
                        org admins can issue and revoke keys but cannot
                        change the tenant boundary.
                      </p>
                    )}

                    <div className="dash-card">
                      <span className="dash-eyebrow mono">REFERENCE</span>
                      <p className="field-note">
                        OpenAPI spec:{" "}
                        <a
                          className="dash-action"
                          href="/api/attestline/v1/openapi.json"
                          target="_blank"
                          rel="noreferrer"
                        >
                          GET /v1/openapi.json ↗
                        </a>
                      </p>
                      <p className="field-note">
                        Self-hosted deployments expose the same REST surface
                        locally via <span className="mono">attestline serve</span>.
                      </p>
                    </div>
                  </>
                ) : null}
              </>
            ) : (
              <p className="empty-note">
                {admin
                  ? "No organizations yet — create one above."
                  : "Org data unavailable."}
              </p>
            )}
          </>
        )}
      </div>
    </section>
  );
}
