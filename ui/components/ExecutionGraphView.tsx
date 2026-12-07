"use client";

import { useMemo, useState } from "react";
import { ApiError, buildExecutionGraph } from "@/lib/api";
import type {
  ExecutionGraph,
  GraphEdge,
  GraphNode,
  GraphNodeKind,
} from "@/lib/types";

const KIND_ORDER: GraphNodeKind[] = [
  "requirement",
  "contract",
  "artifact",
  "finding",
];

const KIND_LABEL: Record<GraphNodeKind, string> = {
  requirement: "Requirements",
  contract: "Contracts",
  artifact: "Artifacts",
  finding: "Findings",
};

const EDGE_LABEL: Record<string, string> = {
  cites: "cites",
  implements: "implements",
  contradicts: "contradicts",
  links: "links",
  evidences: "evidences",
};

function shortId(id: string): string {
  const parts = id.split(":");
  return parts.length > 1 ? parts.slice(1).join(":") : id;
}

export default function ExecutionGraphView({
  repoRoot,
  prdPath,
  prdMarkdown,
}: {
  repoRoot: string;
  prdPath: string;
  prdMarkdown: string;
}) {
  const [graph, setGraph] = useState<ExecutionGraph | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [kindFilter, setKindFilter] = useState<GraphNodeKind | "all">("all");

  const run = async () => {
    setBusy(true);
    setError(null);
    try {
      setGraph(
        await buildExecutionGraph({
          prd_markdown: prdMarkdown,
          repo_root: repoRoot,
          prd_path: prdPath,
        }),
      );
      setSelected(null);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
      setGraph(null);
    } finally {
      setBusy(false);
    }
  };

  const nodeById = useMemo(() => {
    const m = new Map<string, GraphNode>();
    for (const n of graph?.nodes ?? []) m.set(n.id, n);
    return m;
  }, [graph]);

  const visibleNodes = useMemo(() => {
    const nodes = graph?.nodes ?? [];
    const filtered =
      kindFilter === "all" ? nodes : nodes.filter((n) => n.kind === kindFilter);
    return [...filtered].sort(
      (a, b) => b.degree - a.degree || a.label.localeCompare(b.label),
    );
  }, [graph, kindFilter]);

  const connectedEdges = useMemo(() => {
    if (!graph || !selected) return [];
    return graph.edges.filter((e) => e.src === selected || e.dst === selected);
  }, [graph, selected]);

  const grouped = useMemo(() => {
    const groups = new Map<GraphNodeKind, GraphNode[]>();
    for (const n of visibleNodes) {
      const list = groups.get(n.kind) ?? [];
      list.push(n);
      groups.set(n.kind, list);
    }
    return KIND_ORDER.filter((k) => groups.has(k)).map((k) => ({
      kind: k,
      nodes: groups.get(k) ?? [],
    }));
  }, [visibleNodes]);

  return (
    <section className="pane-spec" aria-labelledby="xg-heading">
      <div className="pane-head">
        <div>
          <h2 id="xg-heading" className="sr-only">
            Execution graph
          </h2>
          <div className="ver-eyebrow mono">Execution graph · moat phase 2</div>
          <div className="ver-title">How spec, code, and work connect</div>
          <div className="ver-sub">
            Requirements, indexed contracts, artifacts, and drift findings
            joined into one graph — every edge is a deterministic rule you can
            inspect, not a model inference.
          </div>
        </div>
        <button
          type="button"
          className="btn-primary"
          onClick={() => void run()}
          disabled={busy}
        >
          {busy ? "Building…" : graph ? "Rebuild" : "Build graph"}
        </button>
      </div>

      {error ? <div className="ver-error">{error}</div> : null}

      {graph ? (
        <>
          <div className="ver-stats">
            {KIND_ORDER.map((k) => (
              <button
                key={k}
                type="button"
                className={`ver-stat xg-stat${kindFilter === k ? " on" : ""}`}
                onClick={() =>
                  setKindFilter(kindFilter === k ? "all" : k)
                }
              >
                <span className="ver-stat-n">
                  {graph.node_counts[k] ?? 0}
                </span>
                <span className="ver-stat-l mono">{KIND_LABEL[k]}</span>
              </button>
            ))}
            <div className="ver-stat">
              <span className="ver-stat-n">{graph.edges.length}</span>
              <span className="ver-stat-l mono">EDGES</span>
            </div>
            <div className="ver-stat dim">
              <span className="ver-stat-n">{graph.orphans}</span>
              <span className="ver-stat-l mono">UNCONNECTED</span>
            </div>
          </div>
          <div className="ver-scan mono">
            {Object.entries(graph.edge_counts)
              .map(([k, v]) => `${v} ${EDGE_LABEL[k] ?? k}`)
              .join(" · ") || "no edges"}{" "}
            · engine {graph.engine} · repo {graph.repo_root}
          </div>

          <div className="xg-layout">
            <div className="xg-nodes">
              {grouped.map((g) => (
                <div key={g.kind} className="xg-group">
                  <div className="xg-group-head mono">
                    {KIND_LABEL[g.kind].toUpperCase()} · {g.nodes.length}
                  </div>
                  {g.nodes.map((n) => (
                    <button
                      key={n.id}
                      type="button"
                      className={`xg-node${selected === n.id ? " on" : ""}`}
                      onClick={() =>
                        setSelected(selected === n.id ? null : n.id)
                      }
                    >
                      <span className="xg-node-label">{n.label}</span>
                      <span className="xg-node-detail">{n.detail}</span>
                      <span
                        className={`xg-degree${n.degree === 0 ? " zero" : ""}`}
                      >
                        {n.degree}
                      </span>
                    </button>
                  ))}
                </div>
              ))}
              {visibleNodes.length === 0 ? (
                <div className="ver-empty">No nodes of this kind.</div>
              ) : null}
            </div>

            <div className="xg-edges">
              <div className="xg-group-head mono">
                {selected
                  ? `EDGES · ${shortId(selected)}`
                  : "ALL EDGES"}
              </div>
              {selected === null && graph.edges.length > 200 ? (
                <div className="ver-empty">
                  Showing first 200 of {graph.edges.length} edges — select a
                  node to inspect its connections.
                </div>
              ) : null}
              <ul className="xg-edge-list">
                {(selected ? connectedEdges : graph.edges.slice(0, 200)).map(
                  (e: GraphEdge, i: number) => {
                    const s = nodeById.get(e.src);
                    const d = nodeById.get(e.dst);
                    return (
                      <li key={i} className="xg-edge">
                        <span className={`xg-edge-kind ${e.kind}`}>
                          {EDGE_LABEL[e.kind] ?? e.kind}
                        </span>
                        <span className="xg-edge-path mono">
                          {s ? shortId(s.id) : e.src}
                          <span className="xg-arrow"> → </span>
                          {d ? shortId(d.id) : e.dst}
                        </span>
                        {e.label ? (
                          <span className="xg-edge-label mono">
                            {e.label}
                          </span>
                        ) : null}
                      </li>
                    );
                  },
                )}
              </ul>
              {selected && connectedEdges.length === 0 ? (
                <div className="ver-empty">
                  This node has no edges — it is unconnected to the rest of
                  the graph.
                </div>
              ) : null}
            </div>
          </div>

          <div className="ver-foot mono">
            Edge rules: requirement→contract on file/route citation
            resolution and contract-name mentions; requirement→finding on
            spec_reference match; artifact→artifact/contract/telemetry on
            evidence links; finding→contract on code_citation file match.
            Not yet in the graph: people, ticket entities, calendar, and
            outcomes — those arrive with the integration phases.
          </div>
        </>
      ) : (
        <div className="ver-idle">
          <p>
            The execution graph is the join layer for everything Attestline can
            verify: spec requirements, indexed contracts, product artifacts,
            and drift findings — as nodes with typed, inspectable edges.
          </p>
          <ul>
            <li>
              <strong>cites</strong> — a requirement cites a file/route that
              resolves in the index.
            </li>
            <li>
              <strong>implements</strong> — a contract name appears in the
              requirement text.
            </li>
            <li>
              <strong>contradicts</strong> — a drift finding references the
              requirement.
            </li>
            <li>
              <strong>links / evidences</strong> — artifact evidence links and
              finding code citations.
            </li>
          </ul>
          <p className="ver-idle-note mono">
            Scoped to {repoRoot} · spec {prdPath} · org artifacts included
            when authenticated with an org key.
          </p>
        </div>
      )}
    </section>
  );
}
