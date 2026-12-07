"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  ApiError,
  getCommsEvents,
  getOrgMe,
  getPublishProviders,
  setCommsOptIn,
} from "@/lib/api";
import type {
  CommsEventsResponse,
  OrgView,
  PublishProvidersStatus,
} from "@/lib/types";

const MCP_TOOLS = [
  "attestline_index",
  "attestline_drift",
  "attestline_checklist",
  "attestline_ticket_sync",
  "attestline_release_notes",
  "attestline_flags",
  "attestline_semantic_audit",
  "attestline_telemetry_verify",
];

const WEBHOOK_ENDPOINTS = [
  "/v1/webhooks/github",
  "/v1/webhooks/linear",
  "/v1/webhooks/jira",
  "/v1/webhooks/slack",
  "/v1/webhooks/notion",
];

type Tone = "ok" | "warn" | "muted" | "info";

function statusChip(tone: Tone, label: string) {
  const cls =
    tone === "ok"
      ? "int-chip ok"
      : tone === "warn"
        ? "int-chip warn"
        : tone === "info"
          ? "int-chip info"
          : "int-chip muted";
  const mark =
    tone === "ok" ? "✓" : tone === "warn" ? "Δ" : tone === "info" ? "◈" : "○";
  return (
    <span className={cls}>
      <span className="int-chip-dot" />
      {mark} {label}
    </span>
  );
}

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

export default function IntegrationsView({
  active = true,
  onOpenApiAccess,
}: {
  active?: boolean;
  onOpenApiAccess?: () => void;
}) {
  const [providers, setProviders] = useState<PublishProvidersStatus | null>(
    null,
  );
  const [org, setOrg] = useState<OrgView | null>(null);
  const [comms, setComms] = useState<CommsEventsResponse | null>(null);
  const [commsErr, setCommsErr] = useState<string | null>(null);
  const [commsBusy, setCommsBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const latestRequest = useRef(0);

  const load = useCallback(async () => {
    const requestId = ++latestRequest.current;
    setBusy(true);
    setError(null);
    try {
      const [prov, me, cm] = await Promise.all([
        getPublishProviders(),
        getOrgMe().catch((exc) => {
          if (exc instanceof ApiError && exc.status === 401) return null;
          throw exc;
        }),
        getCommsEvents().catch(() => null),
      ]);
      if (requestId !== latestRequest.current) return;
      setProviders(prov);
      setOrg(me);
      setComms(cm);
    } catch (exc) {
      if (requestId !== latestRequest.current) return;
      setError(exc instanceof Error ? exc.message : String(exc));
      setProviders(null);
      setOrg(null);
    } finally {
      if (requestId === latestRequest.current) setBusy(false);
    }
  }, []);

  useEffect(() => {
    if (!active) return;
    void load();
  }, [active, load]);

  const toggleComms = async (optedIn: boolean) => {
    setCommsBusy(true);
    setCommsErr(null);
    try {
      await setCommsOptIn(optedIn, org?.org_id);
      setComms(await getCommsEvents(org?.org_id));
    } catch (exc) {
      setCommsErr(exc instanceof Error ? exc.message : String(exc));
    } finally {
      setCommsBusy(false);
    }
  };

  const activeKeys = (org?.keys ?? []).filter((k) => !k.revoked);
  const lastKeyUse = activeKeys
    .map((k) => k.last_used_at)
    .filter((v): v is string => Boolean(v))
    .sort()
    .at(-1);
  const configuredCount = providers
    ? [providers.github, providers.linear, providers.jira].filter(Boolean)
        .length
    : 0;

  return (
    <section className="pane-spec" aria-labelledby="integrations-heading">
      <div className="pane-head">
        <h2 id="integrations-heading" className="sr-only">
          Integrations
        </h2>
        <span className="tab on">Integrations</span>
        <span className="meta-right">
          {busy
            ? "loading…"
            : providers
              ? `${configuredCount} configured · ${activeKeys.length} keys active`
              : "unauthenticated"}
        </span>
      </div>

      <div className="scroll">
        {error ? (
          <p className="error-banner" role="alert">
            {error}
          </p>
        ) : null}

        <div className="int-head">
          <div>
            <div className="int-eyebrow mono">Settings / Integrations</div>
            <div className="int-title">Integrations</div>
            <div className="int-sub">
              Data planes, plugins, and credentials that feed the drift engine.
            </div>
          </div>
          <div className="int-summary mono">
            {providers
              ? `${configuredCount} CONFIGURED · ${activeKeys.length} KEYS · ${WEBHOOK_ENDPOINTS.length} WEBHOOKS`
              : "STATUS UNAVAILABLE"}
          </div>
        </div>

        <div className="int-grid">
          <div className="int-card">
            <div className="int-card-head">
              <span className="int-glyph" aria-hidden="true">
                ⬡
              </span>
              <span className="int-name">GitHub</span>
              <span className="int-spacer" />
              {providers
                ? statusChip(
                    providers.github ? "ok" : "muted",
                    providers.github ? "CONFIGURED" : "NOT CONFIGURED",
                  )
                : statusChip("muted", "STATUS…")}
            </div>
            <div className="int-card-body">
              <div>
                Publish token{" "}
                {providers?.github ? "configured on the server" : "not set"} ·
                check runs and comments post via{" "}
                <span className="mono">/v1/publish</span>
              </div>
              <div>
                {org && org.github_orgs.length > 0
                  ? `GitHub org allowlist: ${org.github_orgs.join(", ")}`
                  : "No GitHub org allowlist set — SSO sign-in accepts any GitHub account"}
              </div>
              <div>
                GitHub App manifest + installation-token endpoints are live for
                self-hosted installs.
              </div>
            </div>
            <div className="int-card-foot">
              <span>
                {providers?.github
                  ? "publish + webhooks ready"
                  : "set GITHUB_TOKEN to enable"}
              </span>
              {onOpenApiAccess ? (
                <button
                  type="button"
                  className="int-link"
                  onClick={onOpenApiAccess}
                >
                  Manage →
                </button>
              ) : null}
            </div>
          </div>

          <div className="int-card">
            <div className="int-card-head">
              <span className="int-glyph" aria-hidden="true">
                ◇
              </span>
              <span className="int-name">Linear</span>
              <span className="int-spacer" />
              {providers
                ? statusChip(
                    providers.linear ? "ok" : "muted",
                    providers.linear ? "CONFIGURED" : "NOT CONFIGURED",
                  )
                : statusChip("muted", "STATUS…")}
            </div>
            <div className="int-card-body">
              <div>
                Issue comments post via <span className="mono">/v1/publish</span>{" "}
                when a token is configured.
              </div>
              <div>
                <span className="mono">/v1/webhooks/linear</span> is live and
                HMAC-verified.
              </div>
            </div>
            <div className="int-card-foot">
              <span>
                {providers?.linear ? "webhook + publish ready" : "set LINEAR_TOKEN"}
              </span>
              {onOpenApiAccess ? (
                <button
                  type="button"
                  className="int-link"
                  onClick={onOpenApiAccess}
                >
                  Manage →
                </button>
              ) : null}
            </div>
          </div>

          <div className="int-card">
            <div className="int-card-head">
              <span className="int-glyph" aria-hidden="true">
                ◆
              </span>
              <span className="int-name">Jira</span>
              <span className="int-spacer" />
              {providers
                ? statusChip(
                    providers.jira ? "ok" : "muted",
                    providers.jira ? "CONFIGURED" : "NOT CONFIGURED",
                  )
                : statusChip("muted", "STATUS…")}
            </div>
            <div className="int-card-body">
              <div>
                Issue comments post via <span className="mono">/v1/publish</span>{" "}
                when a token is configured.
              </div>
              <div>
                <span className="mono">/v1/webhooks/jira</span> is live and
                HMAC-verified.
              </div>
            </div>
            <div className="int-card-foot">
              <span>
                {providers?.jira ? "webhook + publish ready" : "set JIRA_TOKEN"}
              </span>
              {onOpenApiAccess ? (
                <button
                  type="button"
                  className="int-link"
                  onClick={onOpenApiAccess}
                >
                  Manage →
                </button>
              ) : null}
            </div>
          </div>

          <div className="int-card">
            <div className="int-card-head">
              <span className="int-glyph" aria-hidden="true">
                #
              </span>
              <span className="int-name">Slack</span>
              <span className="int-spacer" />
              {comms
                ? statusChip(
                    comms.opted_in ? "ok" : "muted",
                    comms.opted_in ? "OPTED IN" : "NOT OPTED IN",
                  )
                : statusChip("muted", "STATUS…")}
            </div>
            <div className="int-card-body">
              <div>
                <span className="mono">/v1/webhooks/slack</span> — Events API
                intake, HMAC-verified (v0 signature + 5-minute replay window),
                delivery-deduplicated.
              </div>
              <div>
                Set <span className="mono">ATTESTLINE_SLACK_SIGNING_SECRET</span>{" "}
                on the API; events store as artifacts only after your org opts
                in. Excerpts truncated — raw payloads never kept.
              </div>
            </div>
            <div className="int-card-foot">
              <span>
                {comms
                  ? `${comms.events.length} event${comms.events.length === 1 ? "" : "s"} stored`
                  : "consent-gated ingestion"}
              </span>
              <button
                type="button"
                className="int-link"
                disabled={commsBusy || comms === null}
                onClick={() => void toggleComms(!(comms?.opted_in ?? false))}
              >
                {commsBusy
                  ? "Saving…"
                  : comms?.opted_in
                    ? "Opt out →"
                    : "Opt in →"}
              </button>
            </div>
          </div>

          <div className="int-card">
            <div className="int-card-head">
              <span className="int-glyph" aria-hidden="true">
                N
              </span>
              <span className="int-name">Notion</span>
              <span className="int-spacer" />
              {comms
                ? statusChip(
                    comms.opted_in ? "ok" : "muted",
                    comms.opted_in ? "OPTED IN" : "NOT OPTED IN",
                  )
                : statusChip("muted", "STATUS…")}
            </div>
            <div className="int-card-body">
              <div>
                <span className="mono">/v1/webhooks/notion</span> — webhook
                intake, HMAC-verified (<span className="mono">
                  X-Notion-Signature</span>), verification-token handshake
                supported.
              </div>
              <div>
                Set <span className="mono">ATTESTLINE_NOTION_WEBHOOK_SECRET</span>{" "}
                on the API; shares the same org opt-in as Slack.
              </div>
            </div>
            <div className="int-card-foot">
              <span>page/database change events</span>
              <button
                type="button"
                className="int-link"
                disabled={commsBusy || comms === null}
                onClick={() => void toggleComms(!(comms?.opted_in ?? false))}
              >
                {comms?.opted_in ? "Opt out →" : "Opt in →"}
              </button>
            </div>
          </div>

          <div className="int-card">
            <div className="int-card-head">
              <span className="int-glyph mono">&gt;_</span>
              <span className="int-name">MCP server</span>
              <span className="int-spacer" />
              {statusChip("info", "LOCAL")}
            </div>
            <div className="int-card-body">
              <div>
                <span className="mono">attestline mcp</span> — stdio transport,
                runs on your machine, indexes only your workspace root.
              </div>
              <div className="int-tools">
                {MCP_TOOLS.map((t) => (
                  <span key={t} className="int-tool mono">
                    {t}
                  </span>
                ))}
              </div>
            </div>
            <div className="int-card-foot">
              <span>8 tools · no network calls beyond your API</span>
              <button
                type="button"
                className="int-link"
                onClick={() => {
                  void navigator.clipboard?.writeText("attestline mcp");
                }}
              >
                Copy command →
              </button>
            </div>
          </div>

          <div className="int-card">
            <div className="int-card-head">
              <span className="int-glyph" aria-hidden="true">
                ✳
              </span>
              <span className="int-name">Cursor plugin</span>
              <span className="int-spacer" />
              {statusChip("info", "SHIPS IN REPO")}
            </div>
            <div className="int-card-body">
              <div>
                <span className="mono">.cursor-plugin/plugin.json</span> ships
                with Attestline — install via the Cursor plugin directory or
                point your client at the repo.
              </div>
              <div>
                Validate manifests with{" "}
                <span className="mono">attestline validate-plugin</span>.
              </div>
            </div>
            <div className="int-card-foot">
              <span>manifest + rules bundled</span>
              <button
                type="button"
                className="int-link"
                onClick={() => {
                  void navigator.clipboard?.writeText(
                    "attestline validate-plugin --repo .",
                  );
                }}
              >
                Copy command →
              </button>
            </div>
          </div>

          <div className="int-card">
            <div className="int-card-head">
              <span className="int-glyph" aria-hidden="true">
                ✦
              </span>
              <span className="int-name">Claude plugin</span>
              <span className="int-spacer" />
              {statusChip("info", "SHIPS IN REPO")}
            </div>
            <div className="int-card-body">
              <div>
                <span className="mono">.claude-plugin/plugin.json</span> ships
                alongside the Cursor manifest — same rules, Claude layout.
              </div>
              <div>
                Both manifests are checked for name/version consistency by the
                validator.
              </div>
            </div>
            <div className="int-card-foot">
              <span>manifest bundled</span>
              <button
                type="button"
                className="int-link"
                onClick={() => {
                  void navigator.clipboard?.writeText(
                    "attestline validate-plugin --repo .",
                  );
                }}
              >
                Copy command →
              </button>
            </div>
          </div>

          <div className="int-card">
            <div className="int-card-head">
              <span className="int-glyph" aria-hidden="true">
                ⚿
              </span>
              <span className="int-name">API keys</span>
              <span className="int-spacer" />
              {statusChip(
                activeKeys.length > 0 ? "ok" : "muted",
                activeKeys.length > 0 ? "ACTIVE" : "NONE",
              )}
            </div>
            <div className="int-card-body">
              <div>
                {activeKeys.length > 0
                  ? `${activeKeys.length} active key${activeKeys.length === 1 ? "" : "s"} · last used ${timeAgo(lastKeyUse) ?? "never"}`
                  : "No active org keys — issue one to call the API from CI or scripts."}
              </div>
              <div>
                Keys are SHA-256 hashed at rest; plaintext is shown once at
                issuance. Roles: admin / member.
              </div>
            </div>
            <div className="int-card-foot">
              <span>
                {org ? `${org.org_id} · ${org.plan}` : "org-scoped"}
              </span>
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

          <div className="int-card">
            <div className="int-card-head">
              <span className="int-glyph" aria-hidden="true">
                ∿
              </span>
              <span className="int-name">Webhooks</span>
              <span className="int-spacer" />
              {statusChip("ok", "HMAC-VERIFIED")}
            </div>
            <div className="int-card-body">
              <div className="int-webhooks">
                {WEBHOOK_ENDPOINTS.map((ep) => (
                  <span key={ep} className="mono int-tool">
                    {ep}
                  </span>
                ))}
              </div>
              <div>
                Every delivery is signature-verified before processing; events
                land in the org audit log.
              </div>
            </div>
            <div className="int-card-foot">
              <span>delivery status not reported by the API</span>
              <button
                type="button"
                className="int-link"
                onClick={() => {
                  void navigator.clipboard?.writeText(WEBHOOK_ENDPOINTS.join("\n"));
                }}
              >
                Copy endpoints →
              </button>
            </div>
          </div>

          <div className="int-card int-add">
            <div className="int-add-title">+ Add integration</div>
            <div className="int-add-body">
              Sentry and calendar connectors aren&apos;t built yet — open a
              GitHub issue to request one. Slack/Notion inbound ingestion is
              live above (opt-in required); outbound posting needs provider
              tokens that stay server-side.
            </div>
          </div>
        </div>

        {commsErr ? (
          <p className="error-banner" role="alert">
            {commsErr}
          </p>
        ) : null}
        {comms && comms.events.length > 0 ? (
          <div className="comms-events">
            <div className="comms-events-title mono">
              RECENT COMMS EVENTS · {comms.events.length}
            </div>
            {comms.events.slice(0, 8).map((ev) => (
              <div key={ev.artifact_id} className="comms-event">
                <span className="comms-event-provider mono">
                  {ev.provider}
                </span>
                <span className="comms-event-type mono">{ev.event_type}</span>
                <span className="comms-event-excerpt">{ev.excerpt}</span>
                <span className="comms-event-when mono">
                  {timeAgo(ev.created_at) ?? ev.created_at}
                </span>
              </div>
            ))}
          </div>
        ) : null}

        <div className="int-foot mono">
          Integration events appear in the audit log under their event names
          (publish_*, webhook_*, key_*). Secrets stay server-side — the UI only
          ever sees configured/not-configured.
        </div>
      </div>
    </section>
  );
}
