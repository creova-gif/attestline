"use client";

import { useCallback, useEffect, useState } from "react";
import { getPublishProviders, publishRelease } from "@/lib/api";
import type {
  DriftReport,
  PublishProvider,
  PublishProvidersStatus,
  PublishResult,
} from "@/lib/types";

const TARGET_HINT: Record<PublishProvider, string> = {
  github: "owner/repo#pr_number",
  linear: "issue id, e.g. ENG-123",
  jira: "issue key, e.g. PROJ-456",
};

const PROVIDER_LABEL: Record<PublishProvider, string> = {
  github: "GitHub",
  linear: "Linear",
  jira: "Jira",
};

interface DestinationCardProps {
  provider: PublishProvider;
  configured: boolean | null;
  target: string;
  onTarget: (value: string) => void;
  jiraBaseUrl: string;
  onJiraBaseUrl: (value: string) => void;
  body: string;
  result: PublishResult | null;
  busy: boolean;
  error: string | null;
  onRun: (dryRun: boolean) => void;
}

function DestinationCard({
  provider,
  configured,
  target,
  onTarget,
  jiraBaseUrl,
  onJiraBaseUrl,
  body,
  result,
  busy,
  error,
  onRun,
}: DestinationCardProps) {
  const preview = body.trim() === "" ? "(empty comment body)" : body;
  return (
    <div className={`pub-card${provider === "github" ? " pub-card-wide" : ""}`}>
      <div className="pub-card-head">
        <span className="pub-provider">{PROVIDER_LABEL[provider]}</span>
        <span className="pub-target-hint mono">{TARGET_HINT[provider]}</span>
        <span className="pub-card-spacer" />
        {configured === null ? (
          <span className="chip u">status…</span>
        ) : configured ? (
          <span className="chip v">✓ connected</span>
        ) : (
          <span className="chip">not configured</span>
        )}
      </div>

      <label className="rail-field">
        Target
        <input
          type="text"
          value={target}
          onChange={(e) => onTarget(e.target.value)}
          placeholder={TARGET_HINT[provider]}
        />
      </label>
      {provider === "jira" ? (
        <label className="rail-field">
          Jira base URL
          <input
            type="text"
            value={jiraBaseUrl}
            onChange={(e) => onJiraBaseUrl(e.target.value)}
            placeholder="https://org.atlassian.net"
          />
        </label>
      ) : null}

      <div className="pub-preview">
        <span className="pub-preview-label">COMMENT PREVIEW</span>
        <p className="pub-preview-body">{preview}</p>
      </div>

      {error ? (
        <p className="error-banner" role="alert">
          {error}
        </p>
      ) : null}
      {result ? (
        <div className="score-strip">
          <span className={`chip ${result.dry_run ? "u" : "v"}`}>
            {result.dry_run ? "dry run — not posted" : "posted"}
          </span>
          <span className="mono">HTTP {result.status_code}</span>
          {result.url ? <span className="mono pub-url">{result.url}</span> : null}
        </div>
      ) : null}

      <div className="pub-card-foot">
        <span className="pub-foot-note">
          {busy ? "Publishing…" : "Will post comment · dry-run available"}
        </span>
        <span className="pub-card-spacer" />
        <button
          type="button"
          className="btn ghost"
          disabled={busy || target.trim() === "" || (provider === "jira" && jiraBaseUrl.trim() === "")}
          onClick={() => onRun(true)}
        >
          Dry run
        </button>
        <button
          type="button"
          className="btn"
          disabled={
            busy ||
            body.trim() === "" ||
            target.trim() === "" ||
            (provider === "jira" && jiraBaseUrl.trim() === "")
          }
          onClick={() => onRun(false)}
        >
          Publish
        </button>
      </div>
    </div>
  );
}

export default function PublishView({ report }: { report?: DriftReport | null }) {
  const [providers, setProviders] = useState<PublishProvidersStatus | null>(null);
  const [targets, setTargets] = useState<Record<PublishProvider, string>>({
    github: "",
    linear: "",
    jira: "",
  });
  const [jiraBaseUrl, setJiraBaseUrl] = useState("");
  const [body, setBody] = useState("");
  const [results, setResults] = useState<Partial<Record<PublishProvider, PublishResult>>>({});
  const [errors, setErrors] = useState<Partial<Record<PublishProvider, string>>>({});
  const [busyProvider, setBusyProvider] = useState<PublishProvider | null>(null);

  useEffect(() => {
    getPublishProviders()
      .then(setProviders)
      .catch(() => setProviders(null));
  }, []);

  const openFindings = report?.findings?.length ?? null;

  const run = useCallback(
    async (provider: PublishProvider, dryRun: boolean) => {
      setBusyProvider(provider);
      setErrors((prev) => {
        const next = { ...prev };
        delete next[provider];
        return next;
      });
      try {
        const result = await publishRelease({
          provider,
          target: targets[provider].trim(),
          body,
          jira_base_url: provider === "jira" ? jiraBaseUrl.trim() || undefined : undefined,
          dry_run: dryRun,
        });
        setResults((prev) => ({ ...prev, [provider]: result }));
      } catch (exc) {
        setErrors((prev) => ({
          ...prev,
          [provider]: exc instanceof Error ? exc.message : String(exc),
        }));
      } finally {
        setBusyProvider(null);
      }
    },
    [targets, body, jiraBaseUrl],
  );

  const lastResult =
    results.github ?? results.linear ?? results.jira ?? null;

  return (
    <section className="pane-spec" aria-labelledby="publish-heading">
      <div className="pane-head">
        <h2 id="publish-heading" className="sr-only">
          Publish
        </h2>
        <span className="tab on">Publish</span>
        <span className="meta-right">post findings to a provider</span>
      </div>

      <div className="scroll pub-scroll">
        <div className="pub-head">
          <h3 className="pub-title">Publish findings to…</h3>
          <p className="pub-sub">
            {openFindings === null
              ? "Post the comment below to a destination. Live publishes call the provider API from the Attestline server using its configured tokens."
              : `${openFindings} open finding${openFindings === 1 ? "" : "s"} in the latest audit. Post the comment below to a destination — live publishes call the provider API using the server's configured tokens.`}
          </p>
        </div>

        <label className="rail-field pub-body-field">
          Comment body
          <textarea
            className="prd-source"
            rows={8}
            value={body}
            onChange={(e) => setBody(e.target.value)}
            placeholder="Markdown comment to post — e.g. the generated ticket comment or release notes"
          />
        </label>

        <div className="pub-grid">
          <DestinationCard
            provider="github"
            configured={providers?.github ?? null}
            target={targets.github}
            onTarget={(v) => setTargets((t) => ({ ...t, github: v }))}
            jiraBaseUrl={jiraBaseUrl}
            onJiraBaseUrl={setJiraBaseUrl}
            body={body}
            result={results.github ?? null}
            busy={busyProvider === "github"}
            error={errors.github ?? null}
            onRun={(dry) => void run("github", dry)}
          />
          <div className="pub-col">
            <DestinationCard
              provider="linear"
              configured={providers?.linear ?? null}
              target={targets.linear}
              onTarget={(v) => setTargets((t) => ({ ...t, linear: v }))}
              jiraBaseUrl={jiraBaseUrl}
              onJiraBaseUrl={setJiraBaseUrl}
              body={body}
              result={results.linear ?? null}
              busy={busyProvider === "linear"}
              error={errors.linear ?? null}
              onRun={(dry) => void run("linear", dry)}
            />
            <DestinationCard
              provider="jira"
              configured={providers?.jira ?? null}
              target={targets.jira}
              onTarget={(v) => setTargets((t) => ({ ...t, jira: v }))}
              jiraBaseUrl={jiraBaseUrl}
              onJiraBaseUrl={setJiraBaseUrl}
              body={body}
              result={results.jira ?? null}
              busy={busyProvider === "jira"}
              error={errors.jira ?? null}
              onRun={(dry) => void run("jira", dry)}
            />
          </div>
        </div>

        {lastResult ? (
          <div className="pub-dryrun">
            <div className="pub-dryrun-head">
              <span className="pub-preview-label">LAST RESULT</span>
              <span className="mono">
                {lastResult.provider} · {lastResult.target_id}
              </span>
            </div>
            <p className="mono pub-dryrun-body">
              {lastResult.dry_run
                ? "would post comment"
                : `posted — HTTP ${lastResult.status_code}`}{" "}
              · {lastResult.body_preview}
            </p>
          </div>
        ) : null}

        <p className="field-note">
          Live publish calls the provider API from the Attestline server using its
          configured tokens. Dry run previews the payload without posting.
        </p>
      </div>
    </section>
  );
}
