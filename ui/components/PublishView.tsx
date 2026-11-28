"use client";

import { useCallback, useState } from "react";
import { publishRelease } from "@/lib/api";
import type { PublishProvider, PublishResult } from "@/lib/types";

const TARGET_HINT: Record<PublishProvider, string> = {
  github: "owner/repo#pr_number",
  linear: "issue id, e.g. ENG-123",
  jira: "issue key, e.g. PROJ-456",
};

export default function PublishView() {
  const [provider, setProvider] = useState<PublishProvider>("github");
  const [target, setTarget] = useState("");
  const [jiraBaseUrl, setJiraBaseUrl] = useState("");
  const [body, setBody] = useState("");
  const [dryRun, setDryRun] = useState(true);
  const [result, setResult] = useState<PublishResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const run = useCallback(async () => {
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      setResult(
        await publishRelease({
          provider,
          target: target.trim(),
          body,
          jira_base_url: jiraBaseUrl.trim() || undefined,
          dry_run: dryRun,
        }),
      );
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : String(exc));
    } finally {
      setBusy(false);
    }
  }, [provider, target, body, jiraBaseUrl, dryRun]);

  return (
    <section className="pane-spec" aria-labelledby="publish-heading">
      <div className="pane-head">
        <h2 id="publish-heading" className="sr-only">
          Publish
        </h2>
        <span className="tab on">Publish</span>
        <span className="meta-right">post findings to a provider</span>
      </div>

      <div className="scroll">
        {error ? (
          <p className="error-banner" role="alert">
            {error}
          </p>
        ) : null}

        <div className="form-row">
          <label className="rail-field">
            Provider
            <select
              value={provider}
              onChange={(e) => { setProvider(e.target.value as PublishProvider); setResult(null); }}
            >
              <option value="github">github</option>
              <option value="linear">linear</option>
              <option value="jira">jira</option>
            </select>
          </label>
          <label className="rail-field">
            Target
            <input
              type="text"
              value={target}
              onChange={(e) => { setTarget(e.target.value); setResult(null); }}
              placeholder={TARGET_HINT[provider]}
            />
          </label>
          {provider === "jira" ? (
            <label className="rail-field">
              Jira base URL
              <input
                type="text"
                value={jiraBaseUrl}
                onChange={(e) => { setJiraBaseUrl(e.target.value); setResult(null); }}
                placeholder="https://org.atlassian.net"
              />
            </label>
          ) : null}
        </div>

        <label className="rail-field">
          Comment body
          <textarea
            className="prd-source"
            rows={8}
            value={body}
            onChange={(e) => { setBody(e.target.value); setResult(null); }}
            placeholder="Markdown comment to post — e.g. the generated ticket comment or release notes"
          />
        </label>

        <label className="check-row">
          <input
            type="checkbox"
            checked={dryRun}
            onChange={(e) => { setDryRun(e.target.checked); setResult(null); }}
          />
          Dry run — preview only, nothing is posted
        </label>
        {!dryRun ? (
          <p className="field-note">
            Live publish calls the provider API from the PMCursor server using
            its configured tokens. Uncomment only when the preview looks right.
          </p>
        ) : null}

        {result ? (
          <>
            <div className="score-strip">
              <span className={`chip ${result.dry_run ? "u" : "v"}`}>
                {result.dry_run ? "dry run — not posted" : "posted"}
              </span>
              <span className="chip">{result.provider}</span>
              <span className="mono">{result.target_id}</span>
              <span className="mono">HTTP {result.status_code}</span>
            </div>
            {result.url ? (
              <p className="field-note mono">{result.url}</p>
            ) : null}
            <h3 className="section-title">Payload preview</h3>
            <pre className="mono-block">{result.body_preview}</pre>
          </>
        ) : null}

        <button
          type="button"
          className="btn ghost"
          disabled={busy || (!dryRun && (target.trim() === "" || body === ""))}
          onClick={() => void run()}
        >
          {busy ? "Publishing…" : dryRun ? "Preview publish" : "Publish"}
        </button>
      </div>
    </section>
  );
}
