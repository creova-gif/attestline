"use client";

import { useEffect, useState } from "react";
import {
  ApiError,
  exchangeGithubManifestCode,
  getGithubAppManifest,
  getGithubInstallationToken,
  getOrgMe,
} from "@/lib/api";
import type {
  GithubAppCredentials,
  GithubInstallationToken,
} from "@/lib/types";

const PERMISSIONS: { name: string; access: string; why: string; denied?: boolean }[] = [
  {
    name: "Repository contents",
    access: "READ",
    why: "Indexes source files so requirements can cite real symbols.",
  },
  {
    name: "Pull requests",
    access: "READ / WRITE",
    why: "Reads PR diffs and posts drift summaries for reviewers.",
  },
  {
    name: "Issues",
    access: "WRITE",
    why: "Posts drift findings as issue comments when configured.",
  },
  {
    name: "Checks",
    access: "READ / WRITE",
    why: "Posts drift check-runs on PRs.",
  },
  {
    name: "Merge queues",
    access: "READ",
    why: "Reads merge-queue state for gate evaluation.",
  },
  {
    name: "Metadata",
    access: "READ",
    why: "Reads repo name, default branch, and commit SHAs.",
  },
  {
    name: "Not requested",
    access: "× NO ACCESS",
    why: "Actions · Secrets · Org admin — never requested.",
    denied: true,
  },
];

const EVENTS = ["pull_request", "push", "check_run", "merge_group"];

function maskSecret(value: string): string {
  if (value.length <= 8) return "••••••••";
  return `${value.slice(0, 4)}••••••••${value.slice(-4)}`;
}

export default function GitHubAppView({
  active = true,
}: {
  active?: boolean;
}) {
  const [webhookUrl, setWebhookUrl] = useState("");
  const [manifest, setManifest] = useState<Record<string, unknown> | null>(null);
  const [code, setCode] = useState("");
  const [credentials, setCredentials] =
    useState<GithubAppCredentials | null>(null);
  const [installationId, setInstallationId] = useState("");
  const [installationToken, setInstallationToken] =
    useState<GithubInstallationToken | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [githubOrgs, setGithubOrgs] = useState<string[] | null>(null);

  useEffect(() => {
    if (!active) return;
    let cancelled = false;
    getOrgMe()
      .then((org) => {
        if (!cancelled) setGithubOrgs(org.github_orgs ?? []);
      })
      .catch(() => {
        if (!cancelled) setGithubOrgs([]);
      });
    return () => {
      cancelled = true;
    };
  }, [active]);

  const run = async (key: string, fn: () => Promise<void>) => {
    setBusy(key);
    setError(null);
    setNote(null);
    try {
      await fn();
    } catch (exc) {
      if (exc instanceof ApiError && (exc.status === 401 || exc.status === 403)) {
        setError(
          "These endpoints require the deployment admin credential — org keys and member sessions can't manage the GitHub App.",
        );
      } else {
        setError(exc instanceof Error ? exc.message : String(exc));
      }
    } finally {
      setBusy(null);
    }
  };

  const generateManifest = () =>
    run("manifest", async () => {
      if (!webhookUrl.trim()) {
        setError("Enter the public webhook URL first (…/v1/webhooks/github).");
        return;
      }
      const m = await getGithubAppManifest({
        name: "attestline-drift",
        webhook_url: webhookUrl.trim(),
      });
      setManifest(m);
      setCredentials(null);
      setInstallationToken(null);
      setNote("Manifest generated — paste it at GitHub's new-app page, then exchange the returned code below.");
    });

  const exchangeCode = () =>
    run("exchange", async () => {
      if (!code.trim()) {
        setError("Paste the code GitHub redirected with.");
        return;
      }
      const creds = await exchangeGithubManifestCode(code.trim());
      setCredentials(creds);
      setNote(
        "App created. client_secret, webhook_secret, and the PEM were returned once by GitHub — store them as ATTESTLINE_GITHUB_APP_* env vars now; this view only shows them masked.",
      );
    });

  const mintToken = () =>
    run("token", async () => {
      const id = Number.parseInt(installationId.trim(), 10);
      if (!Number.isFinite(id) || id <= 0) {
        setError("Enter a numeric installation ID.");
        return;
      }
      const tok = await getGithubInstallationToken(id);
      setInstallationToken(tok);
      setNote(`Installation token minted — expires ${tok.expires_at}.`);
    });

  return (
    <section className="pane-spec" aria-labelledby="ghapp-heading">
      <div className="pane-head">
        <h2 id="ghapp-heading" className="sr-only">
          GitHub App installation
        </h2>
        <span className="tab on">GitHub App</span>
        <span className="meta-right">{active ? "settings" : ""}</span>
      </div>

      <div className="scroll gha-wrap">
        <div className="gha-eyebrow mono">GitHub App installation</div>
        <div className="gha-title">Connect a repository to Attestline</div>
        <div className="gha-sub">
          Attestline ships a manifest-driven GitHub App flow: generate the
          manifest, create the app on GitHub, exchange the returned code for
          credentials, then mint per-installation tokens for check runs and PR
          comments.
        </div>

        <div className="gha-card">
          <div className="gha-card-head">
            <span className="gha-app-icon" aria-hidden="true">
              <svg width="22" height="22" viewBox="0 0 24 24">
                <path
                  d="M12 .297c-6.63 0-12 5.373-12 12 0 5.303 3.438 9.8 8.205 11.385.6.113.82-.258.82-.577 0-.285-.01-1.04-.015-2.04-3.338.724-4.042-1.61-4.042-1.61C4.422 18.07 3.633 17.7 3.633 17.7c-1.087-.744.084-.729.084-.729 1.205.084 1.838 1.236 1.838 1.236 1.07 1.835 2.809 1.305 3.495.998.108-.776.417-1.305.76-1.605-2.665-.3-5.466-1.332-5.466-5.93 0-1.31.465-2.38 1.235-3.22-.135-.303-.54-1.523.105-3.176 0 0 1.005-.322 3.3 1.23.96-.267 1.98-.399 3-.405 1.02.006 2.04.138 3 .405 2.28-1.552 3.285-1.23 3.285-1.23.645 1.653.24 2.873.12 3.176.765.84 1.23 1.91 1.23 3.22 0 4.61-2.805 5.625-5.475 5.92.42.36.81 1.096.81 2.22 0 1.606-.015 2.896-.015 3.286 0 .315.21.69.825.57C20.565 22.092 24 17.592 24 12.297c0-6.627-5.373-12-12-12"
                  fill="currentColor"
                />
              </svg>
            </span>
            <div className="gha-app-meta">
              <div className="gha-app-name mono">attestline-drift</div>
              <div className="gha-app-sub">
                by Attestline · requests the permissions below
              </div>
            </div>
          </div>

          <div className="gha-perm-table">
            <div className="gha-perm-row gha-perm-head">
              <span>Permission</span>
              <span>Access</span>
              <span>Why Attestline needs it</span>
            </div>
            {PERMISSIONS.map((p) => (
              <div
                key={p.name}
                className={`gha-perm-row${p.denied ? " denied" : ""}`}
              >
                <span>{p.name}</span>
                <span className="mono">{p.access}</span>
                <span className="gha-why">{p.why}</span>
              </div>
            ))}
          </div>

          <div className="gha-events mono">
            Subscribed events: {EVENTS.join(" · ")}
          </div>
        </div>

        <div className="gha-card">
          <div className="gha-step-title">Repository access</div>
          {githubOrgs === null ? (
            <p className="field-note">Loading org settings…</p>
          ) : githubOrgs.length > 0 ? (
            <div className="gha-repos">
              {githubOrgs.map((org) => (
                <div key={org} className="gha-repo">
                  <span className="gha-repo-check">✓</span>
                  <span className="mono">{org}</span>
                  <span className="gha-repo-tag mono">ALLOWLISTED</span>
                </div>
              ))}
            </div>
          ) : (
            <p className="field-note">
              No GitHub org allowlist configured — set one under API access
              (<span className="mono">PUT /v1/orgs/&#123;id&#125;/github-orgs</span>)
              to restrict which GitHub orgs can sign in.
            </p>
          )}
        </div>

        <div className="gha-card">
          <div className="gha-step-title">Step 1 — generate the manifest</div>
          <div className="gha-form">
            <label className="gha-field">
              <span className="mono gha-label">Webhook URL</span>
              <input
                type="text"
                value={webhookUrl}
                onChange={(e) => setWebhookUrl(e.target.value)}
                placeholder="https://your-api.example.com/v1/webhooks/github"
              />
            </label>
            <button
              type="button"
              className="btn"
              disabled={busy !== null}
              onClick={() => void generateManifest()}
            >
              {busy === "manifest" ? "Generating…" : "Generate manifest"}
            </button>
          </div>
          {manifest ? (
            <div className="gha-manifest">
              <div className="gha-manifest-head">
                <span className="mono">manifest.json</span>
                <button
                  type="button"
                  className="int-link"
                  onClick={() =>
                    void navigator.clipboard?.writeText(
                      JSON.stringify(manifest, null, 2),
                    )
                  }
                >
                  Copy JSON →
                </button>
              </div>
              <pre className="gha-json mono">
                {JSON.stringify(manifest, null, 2)}
              </pre>
              <a
                className="int-link"
                href="https://github.com/settings/apps/new"
                target="_blank"
                rel="noreferrer"
              >
                Open GitHub app creation ↗
              </a>
            </div>
          ) : null}
        </div>

        <div className="gha-card">
          <div className="gha-step-title">Step 2 — exchange the code</div>
          <p className="field-note">
            After creating the app, GitHub redirects with a{" "}
            <span className="mono">code</span> — exchange it for credentials.
          </p>
          <div className="gha-form">
            <label className="gha-field">
              <span className="mono gha-label">Code</span>
              <input
                type="text"
                value={code}
                onChange={(e) => setCode(e.target.value)}
                placeholder="code from the redirect URL"
              />
            </label>
            <button
              type="button"
              className="btn"
              disabled={busy !== null}
              onClick={() => void exchangeCode()}
            >
              {busy === "exchange" ? "Exchanging…" : "Exchange code"}
            </button>
          </div>
          {credentials ? (
            <div className="gha-creds">
              <div className="gha-creds-row">
                <span className="gha-cred-k mono">app_id</span>
                <span className="mono">{credentials.app_id}</span>
              </div>
              <div className="gha-creds-row">
                <span className="gha-cred-k mono">slug</span>
                <span className="mono">{credentials.slug}</span>
              </div>
              <div className="gha-creds-row">
                <span className="gha-cred-k mono">name</span>
                <span>{credentials.name}</span>
              </div>
              <div className="gha-creds-row">
                <span className="gha-cred-k mono">client_id</span>
                <span className="mono">{credentials.client_id}</span>
              </div>
              <div className="gha-creds-row">
                <span className="gha-cred-k mono">client_secret</span>
                <span className="mono">{maskSecret(credentials.client_secret)}</span>
              </div>
              <div className="gha-creds-row">
                <span className="gha-cred-k mono">webhook_secret</span>
                <span className="mono">{maskSecret(credentials.webhook_secret)}</span>
              </div>
              <div className="gha-creds-row">
                <span className="gha-cred-k mono">pem</span>
                <span className="mono">{maskSecret(credentials.pem)}</span>
              </div>
            </div>
          ) : null}
        </div>

        <div className="gha-card">
          <div className="gha-step-title">Step 3 — mint an installation token</div>
          <p className="field-note">
            After installing the app on a repo/org, mint a short-lived token for
            API calls. Requires <span className="mono">ATTESTLINE_GITHUB_APP_ID</span>{" "}
            + <span className="mono">ATTESTLINE_GITHUB_APP_PRIVATE_KEY</span> on
            the server.
          </p>
          <div className="gha-form">
            <label className="gha-field">
              <span className="mono gha-label">Installation ID</span>
              <input
                type="text"
                inputMode="numeric"
                value={installationId}
                onChange={(e) => setInstallationId(e.target.value)}
                placeholder="e.g. 12345678"
              />
            </label>
            <button
              type="button"
              className="btn"
              disabled={busy !== null}
              onClick={() => void mintToken()}
            >
              {busy === "token" ? "Minting…" : "Mint token"}
            </button>
          </div>
          {installationToken ? (
            <div className="gha-token">
              <div className="gha-creds-row">
                <span className="gha-cred-k mono">token</span>
                <span className="mono">{maskSecret(installationToken.token)}</span>
                <button
                  type="button"
                  className="int-link"
                  onClick={() =>
                    void navigator.clipboard?.writeText(
                      installationToken.token,
                    )
                  }
                >
                  Copy →
                </button>
              </div>
              <div className="gha-creds-row">
                <span className="gha-cred-k mono">expires_at</span>
                <span className="mono">{installationToken.expires_at}</span>
              </div>
            </div>
          ) : null}
        </div>

        {error ? (
          <p className="error-banner" role="alert">
            {error}
          </p>
        ) : null}
        {note ? <p className="field-note">{note}</p> : null}

        <div className="gha-foot">
          <span className="gha-lock" aria-hidden="true">
            <svg width="13" height="13" viewBox="0 0 13 13">
              <rect
                x="2.5"
                y="5.5"
                width="8"
                height="6"
                rx="1.5"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.3"
              />
              <path
                d="M4.5 5.5 V4 a2 2 0 0 1 4 0 V5.5"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.3"
              />
            </svg>
          </span>
          <span>
            Least-privilege — only the permissions listed above are requested.
            Revoke anytime in GitHub → Settings → Applications.
          </span>
        </div>
      </div>
    </section>
  );
}
