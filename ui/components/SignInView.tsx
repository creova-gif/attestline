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
      const pre = window.sessionStorage.getItem("attestline_sso_pre");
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
      const ssoError = window.sessionStorage.getItem("attestline_sso_error");
      if (ssoError) {
        window.sessionStorage.removeItem("attestline_sso_error");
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
        window.sessionStorage.removeItem("attestline_sso_pre");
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
    <div className="signin">
      <aside className="signin-brand" aria-hidden="true">
        <div className="signin-brand-top">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src={`${process.env.NEXT_PUBLIC_BASE_PATH ?? ""}/brand/attestline-symbol.svg`}
            alt=""
            width={20}
            height={20}
          />
          <span className="signin-brand-name">attestline</span>
          <span className="signin-brand-ver mono">CLI · API V1</span>
        </div>

        <div className="signin-brand-mid">
          <p className="signin-eyebrow mono">Evidence-first delivery</p>
          <h1 className="signin-display">
            Spec.
            <br />
            <span className="signal">Verify.</span>
            <br />
            Ship.
          </h1>
          <p className="signin-lede">
            Attestline audits your spec against the repo — every claim cited to
            file:line, every drift flagged before it ships.
          </p>
        </div>

        <div className="signin-brand-bottom">
          <div className="signin-audit mono">
            <div className="signin-audit-head">
              <span className="dot-r" />
              <span className="dot-a" />
              <span className="dot-g" />
              <span className="signin-audit-tag">LOCAL AUDIT — NO ACCOUNT</span>
            </div>
            <div className="signin-audit-line">
              <span className="signal">$</span> attestline index --repo .
            </div>
            <div className="signin-audit-sub">
              contracts indexed · citations resolve against HEAD
            </div>
          </div>
          <div className="signin-proof">
            <div className="signin-proof-row">
              <span className="signin-proof-mark ok">✓</span>
              Citations verified against the repo index
            </div>
            <div className="signin-proof-row">
              <span className="signin-proof-mark warn">Δ</span>
              Drift surfaced before merge, not after release
            </div>
            <div className="signin-proof-row">
              <span className="signin-proof-mark bad">×</span>
              Fabricated evidence blocked at the PR gate
            </div>
          </div>
        </div>
      </aside>

      <div className="signin-main">
        <div className="signin-card">
          <div className="signin-card-head">
            <h2 id="sign-in-heading">Sign in to Attestline</h2>
            <p>
              Workspace evidence, org-scoped. Create a workspace or connect
              with a key.
            </p>
          </div>

          {error ? (
            <p className="error-banner" role="alert">
              {error}
            </p>
          ) : null}
          {ssoNotice ? (
            <p className="field-note" role="status">
              {ssoNotice}
            </p>
          ) : null}
          {signupNotice ? (
            <p className="field-note" role="status">
              {signupNotice}
            </p>
          ) : null}

          {who ? (
            <div className="signin-session">
              <div className="signin-session-row">
                <span className="rid">
                  {member ? (who.org_id ?? "org") : "deployment"}
                </span>
                <span className={`chip ${member ? "v" : ""}`.trim()}>
                  {who.auth}
                </span>
                {who.role ? <span className="chip">{who.role}</span> : null}
              </div>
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
                            "attestline_sso_expect",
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

          {ssoPreToken ? (
            <div className="signin-field">
              <label htmlFor="sso-org">Sign in — choose an organization</label>
              <select
                id="sso-org"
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
            </div>
          ) : null}

          {ssoAuthorizeUrl && !member ? (
            <a
              className="sso-btn"
              href={ssoAuthorizeUrl}
              onClick={() => {
                // Mark this tab as expecting an SSO callback so a planted
                // #sso_token fragment in a fresh tab is ignored.
                try {
                  window.sessionStorage.setItem("attestline_sso_expect", "1");
                } catch {
                  // storage unavailable — callback will be ignored; the
                  // workspace shows a retry message for that case
                }
              }}
            >
              <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">
                <path
                  d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27s1.36.09 2 .27c1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0 0 16 8c0-4.42-3.58-8-8-8z"
                  fill="currentColor"
                />
              </svg>
              Continue with GitHub
            </a>
          ) : null}

          <div className="signin-divider mono">
            <span className="signin-divider-line" />
            {ssoAuthorizeUrl ? "OR CONTINUE WITH KEY" : "CONTINUE WITH KEY"}
            <span className="signin-divider-line" />
          </div>

          <div className="signin-field">
            <label htmlFor="org-key">Org key (pmk_…)</label>
            <input
              id="org-key"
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
          </div>
          <button
            type="button"
            className="btn"
            disabled={busy || !keyInput.trim()}
            onClick={() => void connectOrgKey()}
          >
            Connect
          </button>
          <p className="field-note">
            A connected key scopes this session to that org. Stored in this
            browser only — never sent anywhere but the Attestline API.
          </p>

          {!member ? (
            <>
              <div className="signin-divider mono">
                <span className="signin-divider-line" />
                NEW WORKSPACE
                <span className="signin-divider-line" />
              </div>
              <div className="signin-field">
                <label htmlFor="workspace-name">Workspace name</label>
                <input
                  id="workspace-name"
                  type="text"
                  value={workspaceName}
                  onChange={(e) => setWorkspaceName(e.target.value)}
                  placeholder="e.g. Acme Engineering"
                  autoComplete="organization"
                />
              </div>
              <button
                type="button"
                className="btn ghost"
                disabled={busy || !workspaceName.trim()}
                onClick={() => void createWorkspace()}
              >
                Create workspace
              </button>
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
}
