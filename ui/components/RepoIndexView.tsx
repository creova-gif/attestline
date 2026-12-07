"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { indexRepo } from "@/lib/api";
import type { RepoMap } from "@/lib/types";

function contractCount(map: RepoMap): number {
  return (
    map.models.length +
    map.routes.length +
    map.telemetry.length +
    map.adrs.length
  );
}

function fileHasContracts(map: RepoMap, file: string): boolean {
  return (
    map.models.some((m) => m.file_path === file) ||
    map.routes.some((r) => r.file_path === file) ||
    map.telemetry.some((t) => t.file_path === file) ||
    map.adrs.some((a) => a.file_path === file)
  );
}

function langOf(file: string): string {
  if (/\.tsx?$/.test(file)) return "ts";
  if (/\.py$/.test(file)) return "py";
  if (/\.go$/.test(file)) return "go";
  if (/\.rs$/.test(file)) return "rs";
  return "other";
}

const LANG_LABEL: Record<string, string> = {
  py: "Python",
  ts: "TypeScript",
  go: "Go",
  rs: "Rust",
  other: "Other",
};

export default function RepoIndexView({
  active = true,
  repoRoot,
  repoMap,
  onRepoMap,
}: {
  active?: boolean;
  repoRoot: string;
  repoMap: RepoMap | null;
  onRepoMap?: (map: RepoMap) => void;
}) {
  const [indexing, setIndexing] = useState(false);
  const [elapsedMs, setElapsedMs] = useState(0);
  const [lastMs, setLastMs] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    if (!indexing) return;
    const start = Date.now();
    timer.current = setInterval(
      () => setElapsedMs(Date.now() - start),
      200,
    );
    return () => {
      if (timer.current) clearInterval(timer.current);
    };
  }, [indexing]);

  const reindex = async () => {
    setIndexing(true);
    setError(null);
    setElapsedMs(0);
    const start = Date.now();
    try {
      const map = await indexRepo(repoRoot);
      setLastMs(Date.now() - start);
      onRepoMap?.(map);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : String(exc));
    } finally {
      setIndexing(false);
    }
  };

  const stats = useMemo(() => {
    if (!repoMap) return null;
    const files = repoMap.indexed_files;
    const withContracts = files.filter((f) => fileHasContracts(repoMap, f));
    const coverage =
      files.length > 0 ? Math.round((withContracts.length / files.length) * 100) : 0;
    return {
      files: files.length,
      contracts: contractCount(repoMap),
      coverage,
      noContracts: files.length - withContracts.length,
    };
  }, [repoMap]);

  const extractors = useMemo(() => {
    if (!repoMap) return [];
    const langs = new Map<string, number>();
    for (const m of repoMap.models) {
      langs.set(langOf(m.file_path), (langs.get(langOf(m.file_path)) ?? 0) + 1);
    }
    const routeMethods = new Map<string, number>();
    for (const r of repoMap.routes) {
      routeMethods.set(
        r.method,
        (routeMethods.get(r.method) ?? 0) + 1,
      );
    }
    const telemetryKinds = new Map<string, number>();
    for (const t of repoMap.telemetry) {
      telemetryKinds.set(
        t.source_kind,
        (telemetryKinds.get(t.source_kind) ?? 0) + 1,
      );
    }
    const adrStatuses = new Map<string, number>();
    for (const a of repoMap.adrs) {
      adrStatuses.set(a.status, (adrStatuses.get(a.status) ?? 0) + 1);
    }
    const top = (m: Map<string, number>, n = 3) =>
      [...m.entries()]
        .sort((a, b) => b[1] - a[1])
        .slice(0, n)
        .map(([k, v]) => `${k} ×${v}`)
        .join(" · ");
    return [
      {
        name: "Models",
        detail: `${repoMap.models.length} contracts · ${top(langs) || "—"}`,
        count: repoMap.models.length,
      },
      {
        name: "Routes",
        detail: `${repoMap.routes.length} contracts · ${top(routeMethods) || "—"}`,
        count: repoMap.routes.length,
      },
      {
        name: "Telemetry",
        detail: `${repoMap.telemetry.length} events · ${top(telemetryKinds) || "—"}`,
        count: repoMap.telemetry.length,
      },
      {
        name: "ADRs",
        detail: `${repoMap.adrs.length} records · ${top(adrStatuses) || "—"}`,
        count: repoMap.adrs.length,
      },
    ];
  }, [repoMap]);

  const perFile = useMemo(() => {
    if (!repoMap) return [];
    const groups = new Map<string, string[]>();
    const add = (file: string, name: string) => {
      const list = groups.get(file) ?? [];
      list.push(name);
      groups.set(file, list);
    };
    for (const m of repoMap.models) add(m.file_path, m.name);
    for (const r of repoMap.routes)
      add(r.file_path, `${r.method} ${r.path}`);
    for (const t of repoMap.telemetry) add(t.file_path, t.event_name);
    for (const a of repoMap.adrs) add(a.file_path, a.adr_id);
    return [...groups.entries()]
      .map(([file, names]) => ({ file, names }))
      .sort((a, b) => b.names.length - a.names.length)
      .slice(0, 14);
  }, [repoMap]);

  const quietFiles = useMemo(() => {
    if (!repoMap) return [];
    return repoMap.indexed_files
      .filter((f) => !fileHasContracts(repoMap, f))
      .slice(0, 8);
  }, [repoMap]);

  const elapsedLabel =
    elapsedMs < 1000
      ? `${elapsedMs}ms`
      : `${(elapsedMs / 1000).toFixed(1)}s`;

  return (
    <section className="pane-spec" aria-labelledby="repoindex-heading">
      <div className="pane-head">
        <h2 id="repoindex-heading" className="sr-only">
          Repository indexing
        </h2>
        <span className="tab on">Index</span>
        <span className="meta-right mono">{repoRoot}</span>
      </div>

      <div className="scroll ridx-wrap">
        <div className="ridx-statusbar">
          {indexing ? (
            <span className="ridx-live">
              <span className="ridx-dot" /> INDEXING · {elapsedLabel}
            </span>
          ) : repoMap ? (
            <span className="ridx-done">
              <span className="ridx-dot ok" /> INDEXED
              {lastMs !== null ? ` · ${(lastMs / 1000).toFixed(1)}s` : ""}
            </span>
          ) : (
            <span className="ridx-idle">NOT INDEXED</span>
          )}
          <button
            type="button"
            className="btn ghost"
            disabled={indexing}
            onClick={() => void reindex()}
          >
            {indexing ? "Indexing…" : repoMap ? "Reindex" : "Index repo"}
          </button>
        </div>

        {error ? (
          <p className="error-banner" role="alert">
            {error}
          </p>
        ) : null}

        {repoMap === null && !indexing ? (
          <p className="field-note">
            No index loaded for {repoRoot} — run Index repo to scan contracts.
          </p>
        ) : null}

        {stats ? (
          <>
            <div className="ridx-stats">
              <div className="ridx-stat">
                <span className="ridx-stat-label">FILES SCANNED</span>
                <span className="ridx-stat-value">{stats.files}</span>
              </div>
              <div className="ridx-stat">
                <span className="ridx-stat-label">CONTRACTS FOUND</span>
                <span className="ridx-stat-value">{stats.contracts}</span>
              </div>
              <div className="ridx-stat">
                <span className="ridx-stat-label">FILES W/O CONTRACTS</span>
                <span className="ridx-stat-value">{stats.noContracts}</span>
              </div>
              <div className="ridx-stat">
                <span className="ridx-stat-label">COVERAGE</span>
                <span className="ridx-stat-value">{stats.coverage}%</span>
              </div>
            </div>

            <div className="ridx-card">
              <div className="ridx-card-head">
                <span className="ridx-card-title">CONTRACT EXTRACTION</span>
                <span className="ridx-card-note">
                  {extractors.filter((e) => e.count > 0).length} of{" "}
                  {extractors.length} extractors matched
                </span>
              </div>
              {extractors.map((e) => (
                <div key={e.name} className="ridx-extractor">
                  <span
                    className={`ridx-mark${e.count > 0 ? " ok" : ""}`}
                  >
                    {e.count > 0 ? "✓" : "—"}
                  </span>
                  <div className="ridx-extractor-meta">
                    <span className="ridx-extractor-name">{e.name}</span>
                    <span className="ridx-extractor-detail mono">
                      {e.detail}
                    </span>
                  </div>
                  <span className="ridx-extractor-count mono">
                    {e.count}
                  </span>
                </div>
              ))}
            </div>

            <div className="ridx-grid2">
              <div className="ridx-card">
                <div className="ridx-card-head">
                  <span className="ridx-card-title">EXTRACTION DETAIL</span>
                  <span className="ridx-card-note">
                    file → contracts found
                  </span>
                </div>
                {perFile.length === 0 ? (
                  <p className="field-note">No contracts extracted.</p>
                ) : (
                  <div className="ridx-filelist">
                    {perFile.map((g) => (
                      <div key={g.file} className="ridx-fileline">
                        <span className="mono ridx-file">{g.file}</span>
                        <span className="mono ridx-names">
                          → {g.names.slice(0, 4).join(", ")}
                          {g.names.length > 4
                            ? ` +${g.names.length - 4}`
                            : ""}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="ridx-card">
                <div className="ridx-card-head">
                  <span className="ridx-card-title">
                    FILES WITHOUT CONTRACTS
                  </span>
                  <span className="ridx-card-note">
                    {quietFiles.length > 0
                      ? "indexed, yielded no contracts"
                      : ""}
                  </span>
                </div>
                {quietFiles.length === 0 ? (
                  <p className="field-note">
                    Every indexed file produced at least one contract.
                  </p>
                ) : (
                  <div className="ridx-filelist">
                    {quietFiles.map((f) => (
                      <div key={f} className="ridx-fileline">
                        <span className="mono ridx-file">{f}</span>
                        <span className="mono ridx-names">— no contracts</span>
                      </div>
                    ))}
                  </div>
                )}
                <p className="field-note">
                  These files are scanned and counted in coverage but contribute
                  no contracts — expected for configs, tests, and assets.
                </p>
              </div>
            </div>

            <p className="field-note ridx-foot">
              Indexing is synchronous — there is no live log or ETA. The index
              stores contract signatures and file:line citations, not file
              contents; re-run to pick up changes. CLI equivalent:{" "}
              <span className="mono">attestline index --repo {repoRoot}</span>.
            </p>
          </>
        ) : null}
      </div>
    </section>
  );
}
