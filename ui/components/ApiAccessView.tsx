"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  clearOrgKey,
  createOrg,
  getOrgMe,
  getSSOStatus,
  getWhoAmI,
  hasOrgKey,
  issueOrgKey,
  listOrgs,
  revokeOrgKey,
  selectSSOOrg,
  setOrgGitHubOrgs,
  setOrgKey,
  setOrgRoots,
} from "@/lib/api";
import type { OrgView, WhoAmI } from "@/lib/types";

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
        <div className="req" key={key.key_id}>
          <span className="rid">{key.key_id}</span>
          <p>
            <span className={`chip ${key.revoked ? "d" : "v"}`}>
              {key.revoked ? "revoked" : "active"}
            </span>{" "}
            <span className={`chip ${key.role === "admin" ? "w" : ""}`}>
              {key.role}
            </span>{" "}
            {key.label ? <span className="cite">{key.label}</span> : null}
          </p>
          <p className="field-note">
            issued {key.created_at}
            {key.last_used_at ? ` · last used ${key.last_used_at}` : ""}
          </p>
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

function MemberTable({ org }: { org: OrgView }) {
  if (org.sso_members.length === 0) {
    return null;
  }
  return (
    <>
      <p className="field-note">
        SSO members — GitHub identities that have signed in. Sign-in does
        not create an API key; members hold member-role sessions only.
      </p>
      {org.sso_members.map((member) => (
        <div className="req" key={member.subject}>
          <span className="rid">{member.subject}</span>
          <p>
            <span className="chip">sso</span>{" "}
            <span className="chip">member</span>
          </p>
          <p className="field-note">
            first seen {member.first_seen_at} · last seen{" "}
            {member.last_seen_at} · {member.sign_in_count} sign-in(s)
          </p>
        </div>
      ))}
    </>
  );
}

export default function ApiAccessView({ active = true }: { active?: boolean }) {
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
  const [keyInput, setKeyInput] = useState("");
  const [keyStored, setKeyStored] = useState(false);
  const [githubOrgsText, setGithubOrgsText] = useState("");
  const [ssoAuthorizeUrl, setSsoAuthorizeUrl] = useState("");
  const [ssoPreToken, setSsoPreToken] = useState("");
  const [ssoPreOrgs, setSsoPreOrgs] = useState<string[]>([]);
  const [ssoNotice, setSsoNotice] = useState<string | null>(null);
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
    void getSSOStatus()
      .then((s) => setSsoAuthorizeUrl(s.github_sso ? s.authorize_url : ""))
      .catch(() => setSsoAuthorizeUrl(""));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    // Loads on first activation and refreshes on every reactivation —
    // the view stays mounted while hidden, so orgs can go stale.
    if (!active) return;
    // A session minted by an in-tab SSO sign-in lands before this view
    // activates — re-read stored-credential state here, not on mount.
    setKeyStored(hasOrgKey());
    // Consume fragments the OAuth callback left via sessionStorage here, on
    // activation — Workspace's own mount effect writes them after this view's
    // mount effect, so reading on mount would miss them.
    try {
      const pre = window.sessionStorage.getItem("pmcursor_sso_pre");
      if (pre) {
        window.sessionStorage.removeItem("pmcursor_sso_pre");
        const raw = pre.slice(5).split(".")[0];
        const payload = JSON.parse(
          atob(raw.replace(/-/g, "+").replace(/_/g, "/")),
        ) as { orgs?: string[] };
        if (Array.isArray(payload.orgs) && payload.orgs.length > 0) {
          setSsoPreToken(pre);
          setSsoPreOrgs(payload.orgs);
        }
      }
      const ssoError = window.sessionStorage.getItem("pmcursor_sso_error");
      if (ssoError) {
        window.sessionStorage.removeItem("pmcursor_sso_error");
        setSsoNotice(
          {
            bad_state: "Sign-in expired or was tampered with — try again.",
            exchange_failed:
              "GitHub sign-in failed while exchanging the code — try again.",
            no_org:
              "Your GitHub account is not a member of any organization allowed to sign in here.",
          }[ssoError] ?? "GitHub sign-in failed.",
        );
      }
    } catch {
      // sessionStorage unavailable — SSO helpers simply stay unset
    }
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active]);

  const connectOrgKey = async () => {
    const key = keyInput.trim();
    if (!key) return;
    setOrgKey(key);
    setKeyStored(true);
    setKeyInput("");
    setRevealedKey(null);
    await load();
  };

  const disconnectOrgKey = async () => {
    clearOrgKey();
    setKeyStored(false);
    setRevealedKey(null);
    await load();
  };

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

  const onSelectSSOOrg = (orgId: string) =>
    run(async () => {
      const session = await selectSSOOrg({
        pre_token: ssoPreToken,
        org_id: orgId,
      });
      // A minted pms_ session is a member credential — same slot, same
      // Authorization header path as an org key.
      setOrgKey(session.token);
      setKeyStored(true);
      setSsoPreToken("");
      setSsoPreOrgs([]);
      setSsoNotice(`Signed in as ${session.login} (${session.org_id}).`);
    });

  return (
    <section className="pane-spec" aria-labelledby="api-access-heading">
      <div className="pane-head">
        <h2 id="api-access-heading" className="sr-only">
          API access
        </h2>
        <span className="tab on">API access</span>
        <span className="meta-right">
          {who ? `auth: ${who.auth}` : "loading…"}
        </span>
      </div>

      <div className="scroll">
        {error ? (
          <p className="error-banner" role="alert">
            {error}
          </p>
        ) : null}

        <div className="form-row">
          <label className="rail-field">
            <span>Org key (pmk_…)</span>
            <input
              type="password"
              value={keyInput}
              onChange={(e) => setKeyInput(e.target.value)}
              placeholder={keyStored ? "key connected" : "paste key to connect"}
              autoComplete="off"
            />
          </label>
          {keyStored ? (
            <button
              type="button"
              className="btn ghost"
              disabled={busy}
              onClick={() => void disconnectOrgKey()}
            >
              Disconnect
            </button>
          ) : (
            <button
              type="button"
              className="btn ghost"
              disabled={busy || !keyInput.trim()}
              onClick={() => void connectOrgKey()}
            >
              Connect
            </button>
          )}
        </div>
        <p className="field-note">
          A connected key scopes this session to that org. Stored in this
          browser only — never sent anywhere but the PMCursor API.
        </p>

        {ssoAuthorizeUrl || ssoPreToken || ssoNotice ? (
          <>
            {ssoNotice ? (
              <p className="field-note" role="status">
                {ssoNotice}
              </p>
            ) : null}
            {ssoPreToken ? (
              <div className="form-row">
                <label className="rail-field">
                  <span>Sign in — choose an organization</span>
                  <select
                    defaultValue=""
                    onChange={(e) => {
                      if (e.target.value) void onSelectSSOOrg(e.target.value);
                    }}
                  >
                    <option value="" disabled>
                      Select org…
                    </option>
                    {ssoPreOrgs.map((orgId) => (
                      <option key={orgId} value={orgId}>
                        {orgId}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
            ) : null}
            {ssoAuthorizeUrl ? (
              <p>
                <a
                  className="btn ghost"
                  href={ssoAuthorizeUrl}
                  onClick={() => {
                    // Mark this tab as expecting an SSO callback so a planted
                    // #sso_token fragment in a fresh tab is ignored.
                    try {
                      window.sessionStorage.setItem("pmcursor_sso_expect", "1");
                    } catch {
                      // storage unavailable — callback will be ignored; the
                      // workspace shows a retry message for that case
                    }
                  }}
                >
                  Sign in with GitHub
                </a>
              </p>
            ) : null}
          </>
        ) : null}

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
                <div className="score-strip">
                  <span>
                    {currentOrg.name} · {currentOrg.keys.length} keys ·{" "}
                    {currentOrg.workspace_roots.length} roots ·{" "}
                    {currentOrg.sso_members.length} sso members
                  </span>
                  <span className="mono">{currentOrg.org_id}</span>
                </div>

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

                <MemberTable org={currentOrg} />

                {admin ? (
                  <>
                    <div className="form-row">
                      <label className="rail-field">
                        <span>Issue key (label)</span>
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

                    {deploymentAdmin ? (
                      <>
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
                      </>
                    ) : (
                      <p className="field-note">
                        Workspace roots are set by the deployment admin —
                        org admins can issue and revoke keys but cannot
                        change the tenant boundary.
                      </p>
                    )}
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
