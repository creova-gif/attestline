"use client";

import { useCallback, useMemo, useState } from "react";
import { federateRepos } from "@/lib/api";
import type { FederateResponse } from "@/lib/types";

function parseRepos(text: string): Record<string, string> {
  const repos: Record<string, string> = {};
  for (const line of text.split("\n")) {
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith("#")) continue;
    const eq = trimmed.indexOf("=");
    if (eq <= 0) continue;
    repos[trimmed.slice(0, eq).trim()] = trimmed.slice(eq + 1).trim();
  }
  return repos;
}

export default function FederationView({
  prdMarkdown,
  prdPath,
}: {
  prdMarkdown: string;
  prdPath: string;
}) {
  const [reposText, setReposText] = useState("");
  const [result, setResult] = useState<FederateResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const repos = useMemo(() => parseRepos(reposText), [reposText]);

  const run = useCallback(async () => {
    setBusy(true);
    setError(null);
    try {
      setResult(
        await federateRepos({
          repos,
          prd_markdown: prdMarkdown.trim() ? prdMarkdown : null,
          prd_path: prdPath,
        }),
      );
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : String(exc));
    } finally {
      setBusy(false);
    }
  }, [repos, prdMarkdown, prdPath]);

  // Contract file paths arrive alias-prefixed ("api/app/models.py") —
  // group counts by that prefix to show the per-repo breakdown.
  const perRepo = useMemo(() => {
    if (!result) return [];
    const map = result.repo_map;
    const groups = new Map<
      string,
      { models: number; routes: number; telemetry: number; adrs: number; files: number }
    >();
    const bump = (path: string | undefined, kind: "models" | "routes" | "telemetry" | "adrs") => {
      const alias = (path ?? "").split("/")[0] || "(root)";
      const g = groups.get(alias) ?? { models: 0, routes: 0, telemetry: 0, adrs: 0, files: 0 };
      g[kind] += 1;
      groups.set(alias, g);
    };
    map.models.forEach((m) => bump(m.file_path, "models"));
    map.routes.forEach((r) => bump(r.file_path, "routes"));
    map.telemetry.forEach((t) => bump(t.file_path, "telemetry"));
    map.adrs.forEach((a) => bump(a.file_path, "adrs"));
    for (const f of map.indexed_files) {
      const alias = f.split("/")[0] || "(root)";
      const g = groups.get(alias) ?? { models: 0, routes: 0, telemetry: 0, adrs: 0, files: 0 };
      g.files += 1;
      groups.set(alias, g);
    }
    return [...groups.entries()].sort(([a], [b]) => a.localeCompare(b));
  }, [result]);

  const drift = result?.drift_report ?? null;

  return (
    <section className="pane-spec" aria-labelledby="federation-heading">
      <div className="pane-head">
        <h2 id="federation-heading" className="sr-only">
          Repository federation
        </h2>
        <span className="tab on">Federation</span>
        <span className="meta-right">
          alias-prefixed contract map across repos
        </span>
      </div>

      <div className="scroll">
        {error ? (
          <p className="error-banner" role="alert">
            {error}
          </p>
        ) : null}

        <label className="rail-field">
          Repositories — one <span className="mono">alias=path</span> per
          line
          <textarea
            className="prd-source"
            value={reposText}
            onChange={(event) => setReposText(event.target.value)}
            placeholder={"api=./backend\nweb=./frontend"}
            rows={4}
          />
        </label>
        <p className="empty-note">
          Each path must sit under an org workspace root. Aliases become
          citation prefixes — cite <span className="mono">api/app/models.py:3</span>{" "}
          to point into the <span className="mono">api</span> repo. The spec
          buffer is audited against the merged map.
        </p>

        {!result ? (
          <p className="empty-note">
            {busy
              ? "Indexing repositories and merging contract maps…"
              : "Add repositories above, then federate."}
          </p>
        ) : (
          <>
            <div className="score-strip">
              <span>{result.repo_map.models.length} models</span>
              <span>{result.repo_map.routes.length} routes</span>
              <span>{result.repo_map.telemetry.length} telemetry</span>
              <span>{result.repo_map.adrs.length} ADRs</span>
              <span>{result.repo_map.indexed_files.length} files</span>
            </div>

            {drift ? (
              <div className="score-strip">
                <span className={`chip ${drift.status === "DONE" ? "v" : "b"}`}>
                  spec audit: {drift.status}
                </span>
                <span>{drift.findings.length} finding(s)</span>
                <span>
                  score {drift.alignment_score.overall_score}
                </span>
              </div>
            ) : null}

            <h3 className="section-title">Per-repository breakdown</h3>
            {perRepo.map(([alias, counts]) => (
              <div className="ev-card" key={alias}>
                <div className="ev-head">
                  <span className="mono">{alias}</span>
                </div>
                <p className="empty-note">
                  {counts.models} models · {counts.routes} routes ·{" "}
                  {counts.telemetry} telemetry · {counts.adrs} ADRs ·{" "}
                  {counts.files} indexed files
                </p>
              </div>
            ))}
          </>
        )}

        <button
          type="button"
          className="btn ghost"
          disabled={busy || Object.keys(repos).length === 0}
          onClick={() => void run()}
        >
          {busy ? "Federating…" : "Federate repositories"}
        </button>
      </div>
    </section>
  );
}
