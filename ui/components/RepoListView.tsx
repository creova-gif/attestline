"use client";

import { Fragment, useEffect, useMemo, useState } from "react";
import { getAuditRuns, getOrgMe, indexRepo } from "@/lib/api";
import type {
  AuditRunRecord,
  OrgView,
  RepoMap,
} from "@/lib/types";

type IndexState =
  | { status: "idle" }
  | { status: "indexing" }
  | { status: "ok"; map: RepoMap }
  | { status: "error"; message: string };

function contractCount(map: RepoMap | null | undefined): number {
  if (!map) return 0;
  return (
    map.models.length +
    map.routes.length +
    map.telemetry.length +
    map.adrs.length
  );
}

function timeAgo(iso: string | null | undefined): string {
  if (!iso) return "—";
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) return "—";
  const mins = Math.max(0, Math.round((Date.now() - then) / 60000));
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins}m ago`;
  const hours = Math.floor(mins / 60);
  if (hours < 24) return `${hours}h ago`;
  return `${Math.floor(hours / 24)}d ago`;
}

function runStatusChip(status: AuditRunRecord["status"] | undefined) {
  if (!status) return null;
  const cls =
    status === "DONE"
      ? "repolist-chip repolist-chip-ok"
      : status === "DONE_WITH_CONCERNS"
        ? "repolist-chip repolist-chip-warn"
        : "repolist-chip repolist-chip-err";
  return <span className={cls}>{status.replace(/_/g, " ")}</span>;
}

type SortKey = "name" | "audit" | "findings";

export default function RepoListView({
  active = true,
  repoRoot,
  repoMap,
  onSelectRepo,
}: {
  active?: boolean;
  repoRoot: string;
  repoMap: RepoMap | null;
  onSelectRepo?: (root: string) => void;
}) {
  const [org, setOrg] = useState<OrgView | null>(null);
  const [orgError, setOrgError] = useState<string | null>(null);
  const [runs, setRuns] = useState<AuditRunRecord[]>([]);
  const [indexes, setIndexes] = useState<Record<string, IndexState>>({});
  const [filter, setFilter] = useState("");
  const [sort, setSort] = useState<SortKey>("audit");
  const [expanded, setExpanded] = useState<string | null>(null);

  useEffect(() => {
    if (!active) return;
    let cancelled = false;
    setOrgError(null);
    getOrgMe()
      .then((o) => {
        if (!cancelled) setOrg(o);
      })
      .catch((e: unknown) => {
        if (!cancelled)
          setOrgError(e instanceof Error ? e.message : "org lookup failed");
      });
    getAuditRuns(200)
      .then((res) => {
        if (!cancelled) setRuns(res.runs);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [active]);

  const roots = useMemo(() => {
    const set = new Set<string>();
    if (repoRoot) set.add(repoRoot);
    for (const r of org?.workspace_roots ?? []) set.add(r);
    return [...set];
  }, [org, repoRoot]);

  const latestRun = useMemo(() => {
    const map = new Map<string, AuditRunRecord>();
    for (const run of runs) {
      const prev = map.get(run.repo_root);
      if (!prev || run.timestamp > prev.timestamp) {
        map.set(run.repo_root, run);
      }
    }
    return map;
  }, [runs]);

  const indexFor = (root: string): IndexState => {
    if (indexes[root]) return indexes[root];
    if (root === repoRoot && repoMap) {
      return { status: "ok", map: repoMap };
    }
    return { status: "idle" };
  };

  const doIndex = async (root: string) => {
    setIndexes((prev) => ({ ...prev, [root]: { status: "indexing" } }));
    try {
      const map = await indexRepo(root);
      setIndexes((prev) => ({ ...prev, [root]: { status: "ok", map } }));
    } catch (e) {
      setIndexes((prev) => ({
        ...prev,
        [root]: {
          status: "error",
          message: e instanceof Error ? e.message : String(e),
        },
      }));
    }
  };

  const rows = useMemo(() => {
    const q = filter.trim().toLowerCase();
    let list = roots.filter((r) => !q || r.toLowerCase().includes(q));
    const runFor = (r: string) => latestRun.get(r);
    list = [...list].sort((a, b) => {
      if (sort === "name") return a.localeCompare(b);
      if (sort === "findings") {
        return (runFor(b)?.findings_total ?? -1) - (runFor(a)?.findings_total ?? -1);
      }
      return (runFor(b)?.timestamp ?? "").localeCompare(runFor(a)?.timestamp ?? "");
    });
    return list;
  }, [roots, filter, sort, latestRun]);

  const indexedCount = roots.filter((r) => {
    const s = indexFor(r);
    return s.status === "ok";
  }).length;
  const auditedCount = roots.filter((r) => latestRun.has(r)).length;
  const failedCount = roots.filter((r) => indexFor(r).status === "error").length;
  const findingCount = roots.reduce(
    (n, r) => n + (latestRun.get(r)?.findings_total ?? 0),
    0,
  );

  const statusChip = (root: string) => {
    const s = indexFor(root);
    if (s.status === "indexing")
      return <span className="repolist-chip repolist-chip-info">INDEXING</span>;
    if (s.status === "error")
      return <span className="repolist-chip repolist-chip-err">INDEX FAILED</span>;
    if (s.status === "ok")
      return <span className="repolist-chip repolist-chip-ok">INDEXED</span>;
    return <span className="repolist-chip">NOT INDEXED</span>;
  };

  return (
    <div className="repolist-view">
      <div className="repolist-head">
        <div>
          <h1 className="repolist-title">Repositories</h1>
          <p className="repolist-sub">
            {org ? org.name : "Workspace"} · {roots.length} root
            {roots.length === 1 ? "" : "s"}
            {orgError ? " · org lookup failed — showing current repo only" : ""}
          </p>
        </div>
        <div className="repolist-chips">
          <span className="repolist-chip repolist-chip-ok">
            ✓ INDEXED · {indexedCount}
          </span>
          <span className="repolist-chip repolist-chip-warn">
            Δ FINDINGS · {findingCount}
          </span>
          <span className="repolist-chip repolist-chip-err">
            × FAILED · {failedCount}
          </span>
          <span className="repolist-chip">AUDITED · {auditedCount}</span>
        </div>
      </div>

      <div className="repolist-toolbar">
        <input
          className="repolist-filter"
          type="search"
          placeholder="Filter repositories…"
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
        />
        <select
          className="repolist-sort"
          value={sort}
          onChange={(e) => setSort(e.target.value as SortKey)}
          aria-label="Sort repositories"
        >
          <option value="audit">last audit</option>
          <option value="name">name</option>
          <option value="findings">findings</option>
        </select>
      </div>

      <div className="repolist-table-wrap">
        <table className="repolist-table">
          <thead>
            <tr>
              <th className="repolist-th-expand" />
              <th>Repository</th>
              <th>Index status</th>
              <th>Contracts</th>
              <th>Findings</th>
              <th>Last audit</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((root) => {
              const idx = indexFor(root);
              const run = latestRun.get(root);
              const isOpen = expanded === root;
              const isCurrent = root === repoRoot;
              return (
                <Fragment key={root}>
                  <tr
                    className={`repolist-row${isCurrent ? " repolist-row-current" : ""}`}
                  >
                    <td>
                      <button
                        type="button"
                        className="repolist-expand"
                        onClick={() => setExpanded(isOpen ? null : root)}
                        aria-label={isOpen ? "Collapse" : "Expand"}
                      >
                        {isOpen ? "▾" : "›"}
                      </button>
                    </td>
                    <td>
                      <div className="repolist-name mono">{root}</div>
                      {isCurrent && (
                        <div className="repolist-current mono">current</div>
                      )}
                    </td>
                    <td>{statusChip(root)}</td>
                    <td className="repolist-num">
                      {idx.status === "ok" ? contractCount(idx.map) : "—"}
                    </td>
                    <td className="repolist-num">
                      {run ? (
                        <span
                          className={
                            run.findings_total > 0
                              ? "repolist-findings repolist-findings-warn"
                              : "repolist-findings"
                          }
                        >
                          {run.findings_total}
                        </span>
                      ) : (
                        "—"
                      )}
                    </td>
                    <td className="repolist-num">{timeAgo(run?.timestamp)}</td>
                    <td>
                      <div className="repolist-actions">
                        {idx.status === "idle" || idx.status === "error" ? (
                          <button
                            type="button"
                            className="repolist-btn"
                            onClick={() => void doIndex(root)}
                          >
                            {idx.status === "error" ? "Retry" : "Index"}
                          </button>
                        ) : idx.status === "indexing" ? (
                          <span className="repolist-btn repolist-btn-disabled mono">
                            …
                          </span>
                        ) : null}
                        {onSelectRepo && (
                          <button
                            type="button"
                            className="repolist-btn"
                            onClick={() => onSelectRepo(root)}
                          >
                            Open
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                  {isOpen && (
                    <tr className="repolist-detail-row">
                      <td colSpan={7}>
                        <div className="repolist-detail">
                          <div className="repolist-detail-col">
                            <div className="repolist-detail-label mono">
                              WORKSPACE ROOT
                            </div>
                            <div className="mono">{root}</div>
                            {idx.status === "ok" && (
                              <>
                                <div className="repolist-detail-label mono">
                                  CONTRACTS
                                </div>
                                <div className="mono">
                                  {idx.map.models.length} models ·{" "}
                                  {idx.map.routes.length} routes ·{" "}
                                  {idx.map.telemetry.length} telemetry ·{" "}
                                  {idx.map.adrs.length} ADRs ·{" "}
                                  {idx.map.indexed_files.length} files
                                </div>
                              </>
                            )}
                            {idx.status === "error" && (
                              <div className="repolist-detail-err mono">
                                {idx.message}
                              </div>
                            )}
                          </div>
                          <div className="repolist-detail-col">
                            <div className="repolist-detail-label mono">
                              LATEST AUDIT
                            </div>
                            {run ? (
                              <>
                                <div className="mono">
                                  {run.timestamp} · score {run.score} ·{" "}
                                  {run.matched_contracts}/
                                  {run.total_spec_contracts} matched ·{" "}
                                  {run.citations_checked} citations ·{" "}
                                  {run.fabricated_citations} fabricated
                                </div>
                                {runStatusChip(run.status)}
                              </>
                            ) : (
                              <div className="repolist-muted">
                                No audit runs recorded for this root.
                              </div>
                            )}
                          </div>
                        </div>
                      </td>
                    </tr>
                  )}
                </Fragment>
              );
            })}
            {rows.length === 0 && (
              <tr>
                <td colSpan={7} className="repolist-empty">
                  No repositories match “{filter}”.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      <p className="repolist-footer mono">
        roots from GET /v1/orgs/&#123;id&#125; · audit history from
        GET /v1/audit-runs · index on demand via POST /v1/index — there is no
        git commit/branch tracking, so commit and policy columns are omitted.
      </p>
    </div>
  );
}
