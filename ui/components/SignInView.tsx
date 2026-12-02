"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  ApiError,
  clearOrgKey,
  getSSOStatus,
  hasOrgKey,
  getWhoAmI,
  selectSSOOrg,
  setOrgKey,
  signupWorkspace,
} from "@/lib/api";
import type { WhoAmI } from "@/lib/types";

export default function SignInView({
  active = true,
  onSignedIn,
}: {
  active?: boolean;
  /** Called when a member credential resolves — lifts the auth gate. */
  onSignedIn?: () => void;
}) {
  const [who, setWho] = useState<WhoAmI | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [keyInput, setKeyInput] = useState("");
  const [keyStored, setKeyStored] = useState(false);
  const [ssoAuthorizeUrl, setSsoAuthorizeUrl] = useState("");
  const [ssoPreToken, setSsoPreToken] = useState("");
  const [ssoPreOrgs, setSsoPreOrgs] = useState<string[]>([]);
  const [ssoNotice, setSsoNotice] = useState<string | null>(null);
  const [workspaceName, setWorkspaceName] = useState("");
  const [signupNotice, setSignupNotice] = useState<string | null>(null);
  const latestRequest = useRef(0);

  const member = who?.auth === "org-key" || who?.auth === "sso";

  const load = useCallback(async () => {
    const requestId = ++latestRequest.current;
    setBusy(true);
    setError(null);
    try {
      const identity = await getWhoAmI();
      if (requestId !== latestRequest.current) return;
      setWho(identity);
      // Any resolved credential lifts the gate — member keys and SSO
      // sessions, but also a pasted deployment token (auth "admin").
      if (onSignedIn && identity.authenticated) onSignedIn();
    } catch (exc) {
      if (requestId === latestRequest.current) {
        // A 401 here just means "not signed in" — the state this screen
        // exists to resolve, not an error worth bannering.
        if (!(exc instanceof ApiError && exc.status === 401)) {
          setError(exc instanceof Error ? exc.message : String(exc));
        }
      }
    } finally {
      if (requestId === latestRequest.current) setBusy(false);
    }
  }, [onSignedIn]);

  useEffect(() => {
    void getSSOStatus()
      .then((s) => setSsoAuthorizeUrl(s.github_sso ? s.authorize_url : ""))
      .catch(() => setSsoAuthorizeUrl(""));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!active) return;
    // A minted credential may land before this view activates — re-read
    // stored-credential state here, not on mount.
    setKeyStored(hasOrgKey());
    // Consume fragments the OAuth callback left via sessionStorage here, on
    // activation — Workspace's mount effect writes them after this view's
    // mount effect, so reading on mount would miss them. The pre-session
    // token is read WITHOUT removing it: the unauthenticated gate swaps in a
    // fresh SignInView instance, and the picker must survive that remount
    // (and dev-mode double effects). It is removed only by a successful
    // org selection below.
    try {
      const pre = window.sessionStorage.getItem("pmcursor_sso_pre");
      if (pre) {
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
    await load();
  };

  const signOut = async () => {
    clearOrgKey();
    setKeyStored(false);
    setWho(null);
    await load();
  };

  const createWorkspace = async () => {
    const name = workspaceName.trim();
    if (!name) return;
    setBusy(true);
    setError(null);
    setSignupNotice(null);
    try {
      const created = await signupWorkspace({ name });
      // The first admin key is returned exactly once — store it now.
      setOrgKey(created.api_key);
      setKeyStored(true);
      setWorkspaceName("");
      setSignupNotice(
        `Workspace “${created.org.name}” created — your admin key is saved in this browser.`,
      );
      await load();
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : String(exc));
    } finally {
      setBusy(false);
    }
  };

  const onSelectSSOOrg = async (orgId: string) => {
    setBusy(true);
    setError(null);
    try {
      const session = await selectSSOOrg({
        pre_token: ssoPreToken,
        org_id: orgId,
      });
      // A minted pms_ session is a member credential — same slot, same
      // Authorization header path as an org key.
      setOrgKey(session.token);
      setKeyStored(true);
      // Consumed — the picker does not re-appear on reactivation.
      try {
        window.sessionStorage.removeItem("pmcursor_sso_pre");
      } catch {
        // storage unavailable — nothing to clear
      }
      setSsoPreToken("");
      setSsoPreOrgs([]);
      setSsoNotice(`Signed in as ${session.login} (${session.org_id}).`);
      await load();
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : String(exc));
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="pane-spec" aria-labelledby="sign-in-heading">
      <div className="pane-head">
        <h2 id="sign-in-heading" className="sr-only">
          Sign in
        </h2>
        <span className="tab on">Sign in</span>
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

        {who ? (
          <div className="req">
            <span className="rid">
              {member ? (who.org_id ?? "org") : "deployment"}
            </span>
            <p>
              <span className="chip v">{who.auth}</span>{" "}
              {who.role ? <span className="chip">{who.role}</span> : null}{" "}
              {who.subject ? (
                <span className="cite">{who.subject}</span>
              ) : null}
            </p>
            <p className="field-note">
              {member
                ? who.auth === "sso"
                  ? "Signed in with GitHub — a member-role session for this org. Sessions expire; sign in again to renew or switch orgs."
                  : "Connected with an org API key — scoped to this org, stored in this browser only."
                : "This session uses the deployment credential — org sign-in below scopes this browser to one organization."}
            </p>
            {member ? (
              <div className="form-row">
                {who.auth === "sso" && ssoAuthorizeUrl ? (
                  <a
                    className="btn ghost"
                    href={ssoAuthorizeUrl}
                    onClick={() => {
                      try {
                        window.sessionStorage.setItem(
                          "pmcursor_sso_expect",
                          "1",
                        );
                      } catch {
                        // storage unavailable — callback will be ignored
                      }
                    }}
                  >
                    Switch organization
                  </a>
                ) : null}
                <button
                  type="button"
                  className="btn ghost"
                  disabled={busy}
                  onClick={() => void signOut()}
                >
                  Sign out
                </button>
              </div>
            ) : null}
          </div>
        ) : null}

        {keyStored && !member ? (
          <div className="form-row">
            <p className="field-note">
              A stored credential is being sent but was not accepted — clear
              it to sign in again.
            </p>
            <button
              type="button"
              className="btn ghost"
              disabled={busy}
              onClick={() => void signOut()}
            >
              Disconnect
            </button>
          </div>
        ) : null}

        <div className="form-row">
          <label className="rail-field">
            <span>Org key (pmk_…)</span>
            <input
              type="password"
              value={keyInput}
              onChange={(e) => setKeyInput(e.target.value)}
              placeholder={
                who?.auth === "org-key"
                  ? "paste a different key to switch orgs"
                  : "paste key to connect"
              }
              autoComplete="off"
            />
          </label>
          <button
            type="button"
            className="btn ghost"
            disabled={busy || !keyInput.trim()}
            onClick={() => void connectOrgKey()}
          >
            Connect
          </button>
        </div>
        <p className="field-note">
          A connected key scopes this session to that org. Stored in this
          browser only — never sent anywhere but the PMCursor API.
        </p>

        {!member ? (
          <div className="form-row">
            <label className="rail-field">
              <span>New workspace</span>
              <input
                type="text"
                value={workspaceName}
                onChange={(e) => setWorkspaceName(e.target.value)}
                placeholder="e.g. Acme Engineering"
                autoComplete="organization"
              />
            </label>
            <button
              type="button"
              className="btn"
              disabled={busy || !workspaceName.trim()}
              onClick={() => void createWorkspace()}
            >
              Create workspace
            </button>
          </div>
        ) : null}
        {signupNotice ? (
          <p className="field-note" role="status">
            {signupNotice}
          </p>
        ) : null}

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
      </div>
    </section>
  );
}
