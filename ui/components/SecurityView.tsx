"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  ApiError,
  getOrgMe,
  getSSOStatus,
  getWhoAmI,
} from "@/lib/api";
import type { OrgView, SSOStatus, WhoAmI } from "@/lib/types";
import MemberTable from "@/components/MemberTable";

const REPO_BLOB =
  "https://github.com/creova-gif/attestline/blob/main/docs/THREAT_MODEL.md";
const SECURITY_ADVISORIES =
  "https://github.com/creova-gif/attestline/security/advisories";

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
  const [sso, setSso] = useState<SSOStatus | null>(null);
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
      const ssoStatus = await getSSOStatus().catch(() => null);
      if (requestId !== latestRequest.current) return;
      setWho(identity);
      setOrg(me);
      setSso(ssoStatus);
    } catch (exc) {
      if (requestId !== latestRequest.current) return;
      // 401 means no credential — the Security screen still renders the
      // posture note rather than an error banner.
      if (!(exc instanceof ApiError && exc.status === 401)) {
        setError(exc instanceof Error ? exc.message : String(exc));
      }
      setWho(null);
      setOrg(null);
      setSso(null);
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
          Security &amp; compliance
        </h2>
        <span className="tab on">Security &amp; compliance</span>
        <span className="meta-right">
          {busy
            ? "loading…"
            : who
              ? `auth: ${who.auth}`
              : "unauthenticated"}
        </span>
      </div>

      <div className="scroll">
        {error ? (
          <p className="error-banner" role="alert">
            {error}
          </p>
        ) : null}

        <p className="sec-lede">
          What Attestline does with your code and specs — verified against the
          actual data paths, not marketing claims.
        </p>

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

        <div className="mono sec-section-head">Data handling map</div>
        <div className="sec-flow">
          <div className="sec-flow-step">
            <div className="mono sec-step-num">01 · YOUR REPO</div>
            <div className="sec-step-title">Source code</div>
            <div className="sec-step-body">
              full files, read by the indexer at the configured workspace root
            </div>
          </div>
          <div className="sec-flow-arrow">→</div>
          <div className="sec-flow-step">
            <div className="mono sec-step-num">02 · WORKSPACE ROOT</div>
            <div className="sec-step-title">Contract index</div>
            <div className="sec-step-body">
              models, routes, telemetry, ADRs — signatures + file:line
              citations, not documents
            </div>
          </div>
          <div className="sec-flow-arrow">→</div>
          <div className="sec-flow-step">
            <div className="mono sec-step-num">03 · ATTESTLINE API</div>
            <div className="sec-step-title">Audits &amp; reports</div>
            <div className="sec-step-body">
              drift findings, gate results, published summaries — org-scoped
            </div>
          </div>
        </div>

        <div className="sec-cols">
          <div className="sec-col">
            <div className="mono sec-col-head">Sent to the API</div>
            <ul className="sec-list">
              <li>
                spec markdown — required to audit declarations against the
                index
              </li>
              <li>
                repo file contents — on demand via{" "}
                <span className="mono">/v1/repo/file</span>, capped at 256KB
                per file for cited evidence
              </li>
              <li>
                contract signatures, <span className="mono">file:line</span>{" "}
                citations, audit event metadata, org + repo IDs
              </li>
            </ul>
          </div>
          <div className="sec-col">
            <div className="mono sec-col-head">Never sent</div>
            <ul className="sec-list">
              <li>environment variables and secrets</li>
              <li>
                files outside the configured workspace roots — every repo path
                is containment-checked server-side
              </li>
              <li>
                telemetry payloads — sample verification accepts your events
                explicitly; live connectors are opt-in
              </li>
            </ul>
          </div>
        </div>

        <div className="mono sec-section-head">Auth &amp; transport</div>
        <div className="sec-checks">
          <div className="sec-check">
            <span className="sec-check-mark ok">✓</span>
            <div>
              <div className="sec-check-title">API keys hashed</div>
              <div className="sec-check-body">
                <span className="mono">pmk_</span> keys are stored as SHA-256
                hashes — the plaintext is shown once at issuance and never
                recoverable.
              </div>
            </div>
          </div>
          <div className="sec-check">
            <span className="sec-check-mark ok">✓</span>
            <div>
              <div className="sec-check-title">Webhook HMAC signatures</div>
              <div className="sec-check-body">
                GitHub, Linear, Jira, and Stripe webhook deliveries are
                signature-verified before processing.
              </div>
            </div>
          </div>
          <div className="sec-check">
            <span
              className={`sec-check-mark ${sso?.github_sso ? "ok" : "dim"}`}
            >
              {sso?.github_sso ? "✓" : "○"}
            </span>
            <div>
              <div className="sec-check-title">
                GitHub SSO {sso?.github_sso ? "enabled" : "not configured"}
              </div>
              <div className="sec-check-body">
                {sso?.github_sso
                  ? "Members can sign in with GitHub; sessions are stateless and member-role."
                  : "Set GITHUB_CLIENT_ID/GITHUB_CLIENT_SECRET to enable GitHub sign-in."}
              </div>
            </div>
          </div>
          <div className="sec-check">
            <span className="sec-check-mark ok">✓</span>
            <div>
              <div className="sec-check-title">Org-scoped isolation</div>
              <div className="sec-check-body">
                every index, key, and audit event is namespaced by org —
                cross-org reads are rejected, not filtered.
              </div>
            </div>
          </div>
          <div className="sec-check">
            <span className="sec-check-mark ok">✓</span>
            <div>
              <div className="sec-check-title">HTTPS everywhere</div>
              <div className="sec-check-body">
                the hosted API and app are served over TLS; webhook secrets
                and provider tokens stay server-side.
              </div>
            </div>
          </div>
        </div>

        <div className="mono sec-section-head">
          What we don&apos;t claim
        </div>
        <div className="sec-honest">
          <div className="sec-honest-card">
            <span className="sec-honest-mark">—</span>
            <div>
              <div className="sec-honest-title">No SOC 2 report yet</div>
              <div className="sec-honest-body">
                a Type II audit is in progress — ask for the letter of
                engagement if your review requires it.
              </div>
            </div>
          </div>
          <div className="sec-honest-card">
            <span className="sec-honest-mark">—</span>
            <div>
              <div className="sec-honest-title">
                Not a substitute for pen-testing
              </div>
              <div className="sec-honest-body">
                Attestline verifies spec↔code alignment, not exploit
                resistance.
              </div>
            </div>
          </div>
          <div className="sec-honest-card">
            <span className="sec-honest-mark">—</span>
            <div>
              <div className="sec-honest-title">Indexes ≠ source escrow</div>
              <div className="sec-honest-body">
                contract summaries can&apos;t reconstruct your source — by
                design.
              </div>
            </div>
          </div>
          <div className="sec-honest-card">
            <span className="sec-honest-mark">—</span>
            <div>
              <div className="sec-honest-title">
                No regulated-data certifications
              </div>
              <div className="sec-honest-body">
                not HIPAA / PCI attested — keep PHI and card data out of spec
                files.
              </div>
            </div>
          </div>
        </div>
        <p className="field-note">
          If a claim matters to your security review, ask — we&apos;ll answer
          in writing, not marketing.
        </p>

        {org ? (
          <>
            <div className="mono sec-section-head">SSO members</div>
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
          <a
            className="btn ghost sec-link"
            href={REPO_BLOB}
            target="_blank"
            rel="noreferrer"
          >
            Threat model ↗
          </a>
          <a
            className="btn ghost sec-link"
            href={SECURITY_ADVISORIES}
            target="_blank"
            rel="noreferrer"
          >
            Report a vulnerability ↗
          </a>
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
