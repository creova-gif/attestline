"use client";

import { useMemo, useState } from "react";
import { indexRepo } from "@/lib/api";
import type {
  DriftReport,
  RepoMap,
  SeverityLevel,
} from "@/lib/types";
import type { View } from "@/components/Workspace";

function parseRequirementCount(markdown: string): number {
  let n = 0;
  let inSpec = false;
  for (const raw of markdown.split("\n")) {
    const line = raw.trim();
    if (/^#{1,6}\s+/.test(line)) {
      inSpec = true;
      continue;
    }
    if (inSpec && /^[-*]\s+/.test(line)) n += 1;
  }
  return n;
}

function severityMark(sev: SeverityLevel): { glyph: string; cls: string } {
  switch (sev) {
    case "critical":
    case "high":
      return { glyph: "×", cls: "rd-block" };
    case "medium":
      return { glyph: "Δ", cls: "rd-drift" };
    case "low":
      return { glyph: "◌", cls: "rd-low" };
    default: {
      const _exhaustive: never = sev;
      return _exhaustive;
    }
  }
}

export default function RepoDashboardView({
  active = true,
  repoRoot,
  prdPath,
  prdMarkdown,
  repoMap,
  report,
  onNavigate,
  onRepoMap,
}: {
  active?: boolean;
  repoRoot: string;
  prdPath: string;
  prdMarkdown: string;
  repoMap: RepoMap | null;
  report: DriftReport | null;
  onNavigate?: (view: View) => void;
  onRepoMap?: (map: RepoMap) => void;
}) {
  const [reindexing, setReindexing] = useState(false);
  const [reindexNote, setReindexNote] = useState<string | null>(null);

  const contractTotal = repoMap
    ? repoMap.models.length +
      repoMap.routes.length +
      repoMap.telemetry.length +
      repoMap.adrs.length
    : 0;

  const blocking = report
    ? report.findings.filter(
        (f) => f.severity === "critical" || f.severity === "high",
      ).length
    : 0;

  const typeRows = useMemo(() => {
    if (!repoMap) return [];
    const modelsByLang = new Map<string, number>();
    for (const m of repoMap.models) {
      const lang = /\.tsx?$/.test(m.file_path)
        ? "TypeScript"
        : /\.py$/.test(m.file_path)
          ? "Python"
          : /\.go$/.test(m.file_path)
            ? "Go"
            : /\.rs$/.test(m.file_path)
              ? "Rust"
              : "Other";
      modelsByLang.set(lang, (modelsByLang.get(lang) ?? 0) + 1);
    }
    const routesByMethod = new Map<string, number>();
    for (const r of repoMap.routes) {
      routesByMethod.set(
        r.method,
        (routesByMethod.get(r.method) ?? 0) + 1,
      );
    }
    const telByKind = new Map<string, number>();
    for (const t of repoMap.telemetry) {
      telByKind.set(t.source_kind, (telByKind.get(t.source_kind) ?? 0) + 1);
    }
    const adrByStatus = new Map<string, number>();
    for (const a of repoMap.adrs) {
      adrByStatus.set(a.status, (adrByStatus.get(a.status) ?? 0) + 1);
    }
    const rows: { name: string; count: number; sub: string }[] = [];
    if (repoMap.models.length)
      rows.push({
        name: "Models",
        count: repoMap.models.length,
        sub: [...modelsByLang.entries()].map(([k, v]) => `${k} ${v}`).join(" · "),
      });
    if (repoMap.routes.length)
      rows.push({
        name: "Routes",
        count: repoMap.routes.length,
        sub: [...routesByMethod.entries()].map(([k, v]) => `${k} ${v}`).join(" · "),
      });
    if (repoMap.telemetry.length)
      rows.push({
        name: "Telemetry",
        count: repoMap.telemetry.length,
        sub: [...telByKind.entries()].map(([k, v]) => `${k} ${v}`).join(" · "),
      });
    if (repoMap.adrs.length)
      rows.push({
        name: "ADRs",
        count: repoMap.adrs.length,
        sub: [...adrByStatus.entries()].map(([k, v]) => `${k} ${v}`).join(" · "),
      });
    return rows;
  }, [repoMap]);

  const dirRows = useMemo(() => {
    if (!repoMap) return [];
    const dirs = new Map<string, number>();
    const files = new Set<string>();
    const add = (file: string) => {
      files.add(file);
      const parts = file.split("/");
      const dir = parts.length > 1 ? parts.slice(0, -1).join("/") : ".";
      dirs.set(dir, (dirs.get(dir) ?? 0) + 1);
    };
    for (const m of repoMap.models) add(m.file_path);
    for (const r of repoMap.routes) add(r.file_path);
    for (const t of repoMap.telemetry) add(t.file_path);
    for (const a of repoMap.adrs) add(a.file_path);
    return [...dirs.entries()]
      .map(([dir, n]) => ({ dir, n, files: files.size }))
      .sort((a, b) => b.n - a.n)
      .slice(0, 6);
  }, [repoMap]);

  const reqCount = useMemo(
    () => parseRequirementCount(prdMarkdown),
    [prdMarkdown],
  );

  const score = report?.alignment_score.overall_score ?? null;

  const doReindex = async () => {
    setReindexing(true);
    setReindexNote(null);
    try {
      const map = await indexRepo(repoRoot);
      onRepoMap?.(map);
      setReindexNote(`Re-indexed — ${map.indexed_files.length} files.`);
    } catch (exc) {
      setReindexNote(
        `Re-index failed: ${exc instanceof Error ? exc.message : String(exc)}`,
      );
    } finally {
      setReindexing(false);
    }
  };

  return (
    <section className="pane-spec" aria-labelledby="redash-heading">
      <div className="pane-head">
        <h2 id="redash-heading" className="sr-only">
          Repository dashboard
        </h2>
        <span className="tab on">Repository</span>
        <span className="meta-right mono">{repoRoot}</span>
      </div>

      <div className="scroll rd-wrap">
        <div className="rd-statusbar">
          <div className="rd-status-left">
            <span className="rd-repo mono">{repoRoot}</span>
            <span className="rd-indexed mono">
              {repoMap
                ? `${repoMap.indexed_files.length} files · ${contractTotal} contracts in index`
                : "no index loaded"}
            </span>
          </div>
          <button
            type="button"
            className="btn ghost"
            disabled={reindexing || !active}
            onClick={() => void doReindex()}
          >
            {reindexing ? "Indexing…" : "Re-index"}
          </button>
        </div>
        {reindexNote ? <p className="field-note">{reindexNote}</p> : null}

        <div className="rd-stats">
          <button
            type="button"
            className="rd-stat"
            onClick={() => onNavigate?.("contracts")}
          >
            <span className="rd-stat-label">CONTRACTS</span>
            <span className="rd-stat-value">{contractTotal}</span>
            <span className="rd-stat-sub">
              {repoMap
                ? `${typeRows.length} types indexed`
                : "run index to populate"}
            </span>
          </button>
          <button
            type="button"
            className="rd-stat"
            onClick={() => onNavigate?.("evidence")}
          >
            <span className="rd-stat-label">DRIFT FINDINGS</span>
            <span className="rd-stat-value">
              {report ? report.findings.length : "—"}
            </span>
            <span className="rd-stat-sub">
              {report
                ? blocking > 0
                  ? `${blocking} blocking`
                  : "none blocking"
                : "run an audit"}
            </span>
          </button>
          <button
            type="button"
            className="rd-stat"
            onClick={() => onNavigate?.("telemetry")}
          >
            <span className="rd-stat-label">TELEMETRY EVENTS</span>
            <span className="rd-stat-value">
              {repoMap ? repoMap.telemetry.length : "—"}
            </span>
            <span className="rd-stat-sub">indexed emit sites</span>
          </button>
          <button
            type="button"
            className="rd-stat"
            onClick={() => onNavigate?.("contracts")}
          >
            <span className="rd-stat-label">FILES INDEXED</span>
            <span className="rd-stat-value">
              {repoMap ? repoMap.indexed_files.length : "—"}
            </span>
            <span className="rd-stat-sub">repo tree scanned</span>
          </button>
        </div>

        <div className="rd-grid">
          <div className="rd-col">
            <div className="rd-card">
              <div className="rd-card-head">
                <span className="rd-card-title">CONTRACT TYPES</span>
                <span className="rd-card-note">{contractTotal} total</span>
              </div>
              {typeRows.length === 0 ? (
                <p className="field-note">No contracts indexed yet.</p>
              ) : (
                typeRows.map((r) => (
                  <div key={r.name} className="rd-row">
                    <span className="rd-row-name">{r.name}</span>
                    <span className="rd-row-sub mono">{r.sub}</span>
                    <span className="rd-row-count mono">{r.count}</span>
                  </div>
                ))
              )}
            </div>

            <div className="rd-card">
              <div className="rd-card-head">
                <span className="rd-card-title">BY DIRECTORY</span>
                <span className="rd-card-note">contract-bearing files</span>
              </div>
              {dirRows.length === 0 ? (
                <p className="field-note">No contracts indexed yet.</p>
              ) : (
                dirRows.map((d) => (
                  <div key={d.dir} className="rd-row">
                    <span className="mono rd-row-name rd-dir">{d.dir}/</span>
                    <span className="rd-row-count mono">{d.n}</span>
                  </div>
                ))
              )}
            </div>

            <div className="rd-card">
              <div className="rd-card-head">
                <span className="rd-card-title">OPEN FINDINGS</span>
                {report ? (
                  <button
                    type="button"
                    className="int-link"
                    onClick={() => onNavigate?.("evidence")}
                  >
                    view all {report.findings.length} →
                  </button>
                ) : null}
              </div>
              {!report ? (
                <p className="field-note">
                  No drift report yet — run an audit to populate findings.
                </p>
              ) : report.findings.length === 0 ? (
                <p className="field-note">No open findings — spec aligned.</p>
              ) : (
                report.findings.slice(0, 6).map((f, i) => {
                  const m = severityMark(f.severity);
                  return (
                    <button
                      key={i}
                      type="button"
                      className="rd-finding"
                      onClick={() => onNavigate?.("evidence")}
                    >
                      <span className={`rd-mark mono ${m.cls}`}>{m.glyph}</span>
                      <span className="rd-finding-main">
                        <span className="rd-finding-title mono">
                          {f.spec_reference}
                        </span>
                        <span className="rd-finding-msg">{f.message}</span>
                      </span>
                      {f.code_citation ? (
                        <span className="mono rd-finding-cite">
                          {f.code_citation}
                        </span>
                      ) : null}
                    </button>
                  );
                })
              )}
            </div>
          </div>

          <div className="rd-col">
            <div className="rd-card">
              <div className="rd-card-head">
                <span className="rd-card-title">LINKED SPEC</span>
                <span className="rd-card-note">{prdPath}</span>
              </div>
              <div className="rd-spec-row">
                <span className="mono rd-spec-name">{prdPath}</span>
                <span className="rd-row-sub">
                  {reqCount} requirements parsed from loaded markdown
                </span>
              </div>
              {report ? (
                <div className="rd-spec-stats">
                  <span className="rd-chip rd-chip-ok">
                    {report.matched_contracts} matched
                  </span>
                  <span className="rd-chip rd-chip-drift">
                    {report.findings.filter(
                      (f) => f.severity === "medium" || f.severity === "low",
                    ).length}{" "}
                    drift/low
                  </span>
                  <span className="rd-chip rd-chip-block">
                    {blocking} blocking
                  </span>
                </div>
              ) : null}
              <button
                type="button"
                className="int-link"
                onClick={() => onNavigate?.("requirements")}
              >
                Open requirements →
              </button>
            </div>

            <div className="rd-card">
              <div className="rd-card-head">
                <span className="rd-card-title">SPEC ALIGNMENT</span>
                {report ? (
                  <button
                    type="button"
                    className="int-link"
                    onClick={() => onNavigate?.("readiness")}
                  >
                    readiness →
                  </button>
                ) : null}
              </div>
              {score === null ? (
                <p className="field-note">
                  No audit run yet — alignment score appears after the first
                  drift audit.
                </p>
              ) : (
                <>
                  <div className="rd-score-row">
                    <span
                      className={`rd-score${score >= 80 ? " ok" : score >= 50 ? " warn" : " bad"}`}
                    >
                      {score}
                    </span>
                    <span className="rd-row-sub">/100 overall</span>
                  </div>
                  <div className="rd-spec-stats">
                    <span className="rd-chip">
                      {report!.matched_contracts}/
                      {report!.total_spec_contracts} contracts matched
                    </span>
                    <span className="rd-chip">
                      {report!.total_citations_checked} citations checked ·{" "}
                      {report!.fabricated_citations_count} fabricated
                    </span>
                  </div>
                  <p className="field-note">
                    Gate requires ≥80 with 0 blocking findings —{" "}
                    {score >= 80 && blocking === 0
                      ? "currently passing."
                      : "currently not passing."}
                  </p>
                </>
              )}
            </div>

            <div className="rd-card">
              <div className="rd-card-head">
                <span className="rd-card-title">NOT TRACKED</span>
              </div>
              <p className="field-note">
                Git history (commits behind HEAD, per-commit index history) and
                per-directory commit attribution are not part of the index —
                RepoMap stores contract signatures and citations only. Re-index
                to pick up file changes.
              </p>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
