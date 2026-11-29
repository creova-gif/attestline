"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, getOrgMe, getWhoAmI } from "@/lib/api";
import type { OrgView, WhoAmI } from "@/lib/types";
import MemberTable from "@/components/MemberTable";

function formatExpiry(expiresAt: number | null | undefined): string | null {
  if (expiresAt == null) return null;
  return new Date(expiresAt * 1000).toLocaleString();
}

export default function SecurityView({
  active = true,
  onOpenAuditLog,
  onOpenApiAccess,
}: {
  active?: boolean;
  onOpenAuditLog?: () => void;
  onOpenApiAccess?: () => void;
}) {
  const [who, setWho] = useState<WhoAmI | null>(null);
  const [org, setOrg] = useState<OrgView | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const member = who?.auth === "org-key" || who?.auth === "sso";
  const expiry = formatExpiry(who?.expires_at);
  // The view stays mounted while hidden; a slow load must not overwrite a
  // newer identity if the credential changed (sign in/out) meanwhile.
  const latestRequest = useRef(0);

  const load = useCallback(async () => {
    const requestId = ++latestRequest.current;
    setBusy(true);
    setError(null);
    try {
      const identity = await getWhoAmI();
      const me =
        identity.auth === "org-key" || identity.auth === "sso"
          ? await getOrgMe()
          : null;
      if (requestId !== latestRequest.current) return;
      setWho(identity);
      setOrg(me);
    } catch (exc) {
      if (requestId !== latestRequest.current) return;
      // 401 means no credential — the Security screen still renders the
      // posture note rather than an error banner.
      if (!(exc instanceof ApiError && exc.status === 401)) {
        setError(exc instanceof Error ? exc.message : String(exc));
      }
      setWho(null);
      setOrg(null);
    } finally {
      if (requestId === latestRequest.current) setBusy(false);
    }
  }, []);

  useEffect(() => {
    if (!active) return;
    void load();
  }, [active, load]);

  return (
    <section className="pane-spec" aria-labelledby="security-heading">
      <div className="pane-head">
        <h2 id="security-heading" className="sr-only">
          Security
        </h2>
        <span className="tab on">Security</span>
        <span className="meta-right">
          {busy ? "loading…" : who ? `auth: ${who.auth}` : "unauthenticated"}
        </span>
      </div>

      <div className="scroll">
        {error ? (
          <p className="error-banner" role="alert">
            {error}
          </p>
        ) : null}

        <div className="req">
          <span className="rid">{member ? (who?.org_id ?? "org") : "session"}</span>
          <p>
            <span className="chip v">{who?.auth ?? "none"}</span>{" "}
            {who?.role ? <span className="chip">{who.role}</span> : null}{" "}
            {who?.subject ? <span className="cite">{who.subject}</span> : null}
          </p>
          <p className="field-note">
            {!who
              ? "No credential resolved — this deployment requires sign-in for org-scoped data."
              : who.auth === "open"
                ? "Open deployment — authentication is not required."
                : who.auth === "admin"
                  ? "Deployment credential — full administrative access. Org-scoped views use this browser's stored credential when present."
                  : who.auth === "sso"
                    ? `GitHub sign-in — member-role session${expiry ? ` expiring ${expiry}` : ""}. Sessions are stateless; sign in again to renew.`
                    : "Org API key — scoped to this org, stored in this browser only."}
          </p>
          {expiry ? (
            <p className="field-note">Session expires {expiry}.</p>
          ) : null}
        </div>

        {org ? (
          <>
            <h3 className="subhead">SSO members</h3>
            <MemberTable org={org} />
            {org.sso_members.length === 0 ? (
              <p className="field-note">
                No GitHub sign-ins recorded for this org yet.
              </p>
            ) : null}
          </>
        ) : member ? (
          <p className="field-note">
            Member directory unavailable for this credential.
          </p>
        ) : null}

        <div className="form-row">
          {onOpenAuditLog ? (
            <button
              type="button"
              className="btn ghost"
              onClick={onOpenAuditLog}
            >
              Audit log
            </button>
          ) : null}
          {onOpenApiAccess ? (
            <button
              type="button"
              className="btn ghost"
              onClick={onOpenApiAccess}
            >
              API access
            </button>
          ) : null}
        </div>
        <p className="field-note">
          Key issuance, workspace roots, and the GitHub-org allowlist are
          administered under API access; auth events are recorded in the
          audit log.
        </p>
      </div>
    </section>
  );
}
