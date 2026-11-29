"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  clearOrgKey,
  createOrg,
  getOrgMe,
  getWhoAmI,
  hasOrgKey,
  issueOrgKey,
  listOrgs,
  revokeOrgKey,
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
  const latestRequest = useRef(0);
  const rootsDirty = useRef(false);

  // Deployment admin: list all orgs + create. Org admin (role on an org
  // key): manage keys/roots for their own org only.
  const deploymentAdmin = who !== null && who.auth !== "org-key";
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
        if (identity.auth === "org-key") {
          const mine = await getOrgMe();
          if (requestId !== latestRequest.current) return;
          setWho(identity);
          setOrgs([mine]);
          setSelected(mine.org_id);
          if (!rootsDirty.current) {
            setRootsText(mine.workspace_roots.join("\n"));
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
          // Keep an unsaved roots draft only while the same org stays
          // selected — a draft belongs to the org it was typed against.
          if (!rootsDirty.current || nextSelected !== selected) {
            rootsDirty.current = false;
            setRootsText(org?.workspace_roots.join("\n") ?? "");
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
    setKeyStored(hasOrgKey());
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    // Loads on first activation and refreshes on every reactivation —
    // the view stays mounted while hidden, so orgs can go stale.
    if (active) void load();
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
      await setOrgRoots({ org_id: selected, workspace_roots: roots });
      rootsDirty.current = false;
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
          A connected key scopes this session to that org (read-only). Stored
          in this browser only — never sent anywhere but the PMCursor API.
        </p>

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
                    {currentOrg.workspace_roots.length} roots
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
