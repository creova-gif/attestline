"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  ApiError,
  clearOrgKey,
  createOrg,
  getOrgMe,
  getWhoAmI,
  listOrgs,
  setOrgKey,
  signupWorkspace,
} from "@/lib/api";
import type { OrgView, WhoAmI } from "@/lib/types";

type View =
  | "api-access"
  | "billing"
  | "sign-in"
  | "organizations";

function planLabel(org: OrgView): string {
  return org.plan_status && org.plan_status !== ""
    ? `${org.plan} · ${org.plan_status}`
    : org.plan;
}

function OrgCard({
  org,
  current,
  onManage,
  onBilling,
}: {
  org: OrgView;
  current: boolean;
  onManage: () => void;
  onBilling: () => void;
}) {
  return (
    <div className={`org-card${current ? " current" : ""}`}>
      <div className="org-card-head">
        <div>
          <span className="org-card-name">{org.name}</span>
          <span className="org-card-id mono">{org.org_id}</span>
        </div>
        {current ? <span className="chip v">current</span> : null}
      </div>
      <div className="org-card-chips">
        <span className="chip">{planLabel(org)}</span>
        {org.cancel_at_period_end ? (
          <span className="chip u">cancels at period end</span>
        ) : null}
        <span className="chip">
          {org.keys.filter((k) => !k.revoked).length} keys
        </span>
        <span className="chip">
          {org.sso_members.length} members
        </span>
      </div>
      <p className="field-note">
        {org.usage_count.toLocaleString()} requests
        {org.monthly_request_quota > 0
          ? ` / ${org.monthly_request_quota.toLocaleString()} this period`
          : " this period"}
        {org.usage_period ? ` (${org.usage_period})` : ""} · created{" "}
        {org.created_at}
      </p>
      {org.workspace_roots.length > 0 ? (
        <p className="field-note">
          {org.workspace_roots.length} workspace root
          {org.workspace_roots.length === 1 ? "" : "s"} connected
        </p>
      ) : (
        <p className="field-note">No repositories connected yet.</p>
      )}
      {current ? (
        <div className="form-row">
          <button
            type="button"
            className="btn ghost"
            onClick={onManage}
          >
            Keys &amp; access
          </button>
          <button
            type="button"
            className="btn ghost"
            onClick={onBilling}
          >
            Billing
          </button>
        </div>
      ) : null}
    </div>
  );
}

export default function OrganizationsView({
  active = true,
  onNavigate,
}: {
  active?: boolean;
  onNavigate?: (view: View) => void;
}) {
  const [who, setWho] = useState<WhoAmI | null>(null);
  const [current, setCurrent] = useState<OrgView | null>(null);
  const [others, setOthers] = useState<OrgView[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [newOrgName, setNewOrgName] = useState("");
  const [revealedKey, setRevealedKey] = useState<string | null>(null);
  const [revealedOrg, setRevealedOrg] = useState<string | null>(null);
  const latestRequest = useRef(0);

  const deploymentAdmin =
    who !== null && (who.auth === "admin" || who.auth === "open");
  const member = who?.auth === "org-key" || who?.auth === "sso";

  const load = useCallback(async () => {
    const requestId = ++latestRequest.current;
    setBusy(true);
    setError(null);
    try {
      const identity = await getWhoAmI();
      if (requestId !== latestRequest.current) return;
      setWho(identity);
      if (identity.auth === "org-key" || identity.auth === "sso") {
        const mine = await getOrgMe();
        if (requestId !== latestRequest.current) return;
        setCurrent(mine);
        setOthers([]);
      } else {
        const list = await listOrgs();
        if (requestId !== latestRequest.current) return;
        const mine = identity.org_id
          ? list.orgs.find((o) => o.org_id === identity.org_id) ?? null
          : null;
        setCurrent(mine);
        setOthers(list.orgs.filter((o) => o.org_id !== mine?.org_id));
      }
    } catch (exc) {
      if (requestId === latestRequest.current) {
        setError(exc instanceof Error ? exc.message : String(exc));
      }
    } finally {
      if (requestId === latestRequest.current) setBusy(false);
    }
  }, []);

  useEffect(() => {
    if (!active) return;
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active]);

  const createOrganization = async () => {
    const name = newOrgName.trim();
    if (!name) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      // Deployment admin creates via the orgs API; member credentials use
      // the public self-serve signup — both return the first admin key once.
      const created = deploymentAdmin
        ? await createOrg({ name })
        : await signupWorkspace({ name });
      setRevealedKey(created.api_key);
      setRevealedOrg(created.org.org_id);
      setNewOrgName("");
      setShowCreate(false);
      setNotice(
        `Workspace “${created.org.name}” created — store the key below or switch to it now.`,
      );
      await load();
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : String(exc));
    } finally {
      setBusy(false);
    }
  };

  const switchToCreated = () => {
    // revealedKey belongs to revealedOrg — store it as this browser's
    // credential, then reload so every view re-scopes to the new org.
    if (!revealedKey) return;
    setOrgKey(revealedKey);
    window.location.reload();
  };

  const signOut = () => {
    clearOrgKey();
    window.location.reload();
  };

  return (
    <section className="pane-spec" aria-labelledby="organizations-heading">
      <div className="pane-head">
        <h2 id="organizations-heading" className="sr-only">
          Organizations
        </h2>
        <span className="tab on">Organizations</span>
        <span className="meta-right">
          {who ? `auth: ${who.auth}` : "loading…"}
        </span>
      </div>
      <div className="scroll">
        <div className="orgs-head">
          <div>
            <h3 className="orgs-title">Organizations</h3>
            <p className="field-note">
              Workspaces are isolated — keys, evidence, and billing scope to
              one organization.
            </p>
          </div>
          <div className="form-row">
            <button
              type="button"
              className="btn"
              disabled={busy}
              onClick={() => setShowCreate((v) => !v)}
            >
              + Create organization
            </button>
            <button
              type="button"
              className="btn ghost"
              onClick={() => onNavigate?.("sign-in")}
            >
              Sign in / switch account
            </button>
          </div>
        </div>

        <p className="org-banner" role="note">
          Creating or switching organizations re-scopes this browser
          session — every view reloads against the selected workspace.
        </p>

        {error ? (
          <p className="error-banner" role="alert">
            {error}
          </p>
        ) : null}
        {notice ? (
          <p className="field-note" role="status">
            {notice}
          </p>
        ) : null}

        {showCreate ? (
          <div className="ev-card">
            <div className="ev-head">
              <span>New organization</span>
            </div>
            <div className="form-row">
              <label className="rail-field">
                <span>Name</span>
                <input
                  type="text"
                  value={newOrgName}
                  onChange={(e) => setNewOrgName(e.target.value)}
                  placeholder="acme-engineering"
                  autoComplete="organization"
                />
              </label>
              <button
                type="button"
                className="btn"
                disabled={busy || !newOrgName.trim()}
                onClick={() => void createOrganization()}
              >
                {busy ? "Creating…" : "Create"}
              </button>
              <button
                type="button"
                className="btn ghost"
                disabled={busy}
                onClick={() => setShowCreate(false)}
              >
                Cancel
              </button>
            </div>
            {member ? (
              <p className="field-note">
                Self-serve workspaces start on the Community plan — upgrade
                from Billing any time.
              </p>
            ) : null}
          </div>
        ) : null}

        {revealedKey ? (
          <div className="ev-card">
            <div className="ev-head">
              <span>
                Admin key for <span className="mono">{revealedOrg}</span>
              </span>
              <span className="chip w">shown once</span>
            </div>
            <p className="field-note">
              Store this key now — it cannot be retrieved again.
            </p>
            <p className="mono-block">{revealedKey}</p>
            <div className="form-row">
              <button
                type="button"
                className="btn"
                onClick={switchToCreated}
              >
                Switch to this workspace
              </button>
              <button
                type="button"
                className="btn ghost"
                onClick={() => {
                  setRevealedKey(null);
                  setRevealedOrg(null);
                }}
              >
                Dismiss
              </button>
            </div>
          </div>
        ) : null}

        {!who ? (
          <p className="empty-note">
            {busy ? "Resolving identity…" : "No identity data."}
          </p>
        ) : member ? (
          current ? (
            <OrgCard
              org={current}
              current
              onManage={() => onNavigate?.("api-access")}
              onBilling={() => onNavigate?.("billing")}
            />
          ) : (
            <p className="empty-note">
              No organization is attached to this credential.
            </p>
          )
        ) : deploymentAdmin ? (
          <>
            <div className="orgs-grid">
              {others.map((org) => (
                <OrgCard
                  key={org.org_id}
                  org={org}
                  current={false}
                  onManage={() => onNavigate?.("api-access")}
                  onBilling={() => onNavigate?.("billing")}
                />
              ))}
              {current ? (
                <OrgCard
                  org={current}
                  current
                  onManage={() => onNavigate?.("api-access")}
                  onBilling={() => onNavigate?.("billing")}
                />
              ) : null}
            </div>
            {others.length === 0 && !current ? (
              <p className="empty-note">No organizations yet.</p>
            ) : null}
          </>
        ) : (
          <p className="empty-note">
            This credential is not scoped to an organization.{" "}
            {who.auth === "admin"
              ? "Deployment sessions see every org above."
              : "Sign in with an org key or GitHub to scope this browser."}
          </p>
        )}

        {member ? (
          <div className="form-row">
            <button
              type="button"
              className="btn ghost"
              onClick={signOut}
            >
              Sign out
            </button>
          </div>
        ) : null}
      </div>
    </section>
  );
}
