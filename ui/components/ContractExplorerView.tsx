"use client";

import { useEffect, useMemo, useState } from "react";
import { getRepoFile } from "@/lib/api";
import type {
  ADRContract,
  ModelContract,
  RepoMap,
  RouteContract,
  TelemetryContract,
} from "@/lib/types";

type Kind = "model" | "route" | "telemetry" | "adr";
type Tab = "all" | Kind;

interface Facet {
  kind: Kind;
  key: string;
  label: string;
  count: number;
}

type ExplorerItem =
  | { kind: "model"; tag: string; data: ModelContract }
  | { kind: "route"; tag: string; data: RouteContract }
  | { kind: "telemetry"; tag: string; data: TelemetryContract }
  | { kind: "adr"; tag: string; data: ADRContract };

const KIND_LABEL: Record<Kind, string> = {
  model: "MODELS",
  route: "ROUTES",
  telemetry: "TELEMETRY",
  adr: "ADRS",
};

const TABS: { id: Tab; label: string }[] = [
  { id: "all", label: "All" },
  { id: "model", label: "Models" },
  { id: "route", label: "Routes" },
  { id: "telemetry", label: "Telemetry" },
  { id: "adr", label: "ADRs" },
];

function modelTag(model: ModelContract): string {
  const bases = model.base_classes.map((b) => b.toLowerCase());
  if (bases.includes("basemodel") || bases.includes("sqlmodel")) return "PYDANTIC";
  if (bases.some((b) => b.includes("dataclass"))) return "DATACLASS";
  if (bases.length > 0) return bases[0].toUpperCase().replace(/[^A-Z0-9]+/g, "");
  return "MODEL";
}

function routeTag(route: RouteContract): string {
  const ext = route.file_path.split(".").pop()?.toLowerCase() ?? "";
  if (ext === "py") return "PY";
  if (ext === "tsx") return "TSX";
  if (ext === "ts" || ext === "js" || ext === "jsx") return "TS";
  return ext ? ext.toUpperCase() : "ROUTE";
}

function telemetryTag(event: TelemetryContract): string {
  return event.source_kind.replace(/_/g, " ").toUpperCase();
}

function adrTag(adr: ADRContract): string {
  return adr.status ? adr.status.toUpperCase() : "ADR";
}

function citationOf(item: ExplorerItem): string {
  const d = item.data as { file_path: string; line: number };
  return `${d.file_path}:${d.line}`;
}

function itemKey(item: ExplorerItem): string {
  switch (item.kind) {
    case "model":
      return `model:${item.data.file_path}:${item.data.line}:${item.data.name}`;
    case "route":
      return `route:${item.data.file_path}:${item.data.line}:${item.data.method}:${item.data.path}`;
    case "telemetry":
      return `telemetry:${item.data.file_path}:${item.data.line}:${item.data.event_name}`;
    case "adr":
      return `adr:${item.data.file_path}:${item.data.line}:${item.data.adr_id}`;
  }
}

function rowLabel(item: ExplorerItem): string {
  switch (item.kind) {
    case "model":
      return item.data.name;
    case "route":
      return `${item.data.method} ${item.data.path}`;
    case "telemetry":
      return item.data.event_name;
    case "adr":
      return item.data.title || item.data.adr_id;
  }
}

function rowMeta(item: ExplorerItem): string | null {
  switch (item.kind) {
    case "model":
      return item.data.fields.length > 0
        ? `${item.data.fields.length} field${item.data.fields.length === 1 ? "" : "s"}`
        : null;
    case "route":
      return item.data.response_model ? `→ ${item.data.response_model}` : null;
    case "telemetry":
      return item.data.properties.length > 0
        ? `${item.data.properties.length} prop${item.data.properties.length === 1 ? "" : "s"}`
        : null;
    case "adr":
      return item.data.status || null;
  }
}

function facetGroups(items: ExplorerItem[]): { kind: Kind; facets: Facet[] }[] {
  const groups: { kind: Kind; facets: Facet[] }[] = [];
  for (const kind of ["model", "route", "telemetry", "adr"] as Kind[]) {
    const counts = new Map<string, { label: string; count: number }>();
    for (const item of items) {
      if (item.kind !== kind) continue;
      const key = item.tag;
      const label =
        kind === "telemetry" ? key.replace(/_/g, " ") : kind === "adr" ? key : key;
      const entry = counts.get(key) ?? { label, count: 0 };
      entry.count += 1;
      counts.set(key, entry);
    }
    groups.push({
      kind,
      facets: [...counts.entries()]
        .map(([key, v]) => ({ kind, key, label: v.label, count: v.count }))
        .sort((a, b) => b.count - a.count || a.label.localeCompare(b.label)),
    });
  }
  return groups;
}

export default function ContractExplorerView({
  repoRoot,
  repoMap,
}: {
  repoRoot: string;
  repoMap: RepoMap | null;
}) {
  const [tab, setTab] = useState<Tab>("all");
  const [facet, setFacet] = useState<{ kind: Kind; key: string } | null>(null);
  const [selectedKey, setSelectedKey] = useState<string | null>(null);
  const [snippet, setSnippet] = useState<string[] | null>(null);
  const [snippetError, setSnippetError] = useState<string | null>(null);

  const items = useMemo<ExplorerItem[]>(() => {
    if (!repoMap) return [];
    return [
      ...repoMap.models.map((data) => ({
        kind: "model" as const,
        tag: modelTag(data),
        data,
      })),
      ...repoMap.routes.map((data) => ({
        kind: "route" as const,
        tag: routeTag(data),
        data,
      })),
      ...repoMap.telemetry.map((data) => ({
        kind: "telemetry" as const,
        tag: telemetryTag(data),
        data,
      })),
      ...repoMap.adrs.map((data) => ({
        kind: "adr" as const,
        tag: adrTag(data),
        data,
      })),
    ];
  }, [repoMap]);

  const facets = useMemo(() => facetGroups(items), [items]);

  const visible = useMemo(
    () =>
      items.filter(
        (item) =>
          (tab === "all" || item.kind === tab) &&
          (!facet || (item.kind === facet.kind && item.tag === facet.key)),
      ),
    [items, tab, facet],
  );

  const selected = useMemo(
    () => items.find((item) => itemKey(item) === selectedKey) ?? null,
    [items, selectedKey],
  );

  useEffect(() => {
    setSelectedKey(visible[0] ? itemKey(visible[0]) : null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [visible.length, tab, facet?.key, facet?.kind]);

  useEffect(() => {
    if (!selected || !repoMap) {
      setSnippet(null);
      return;
    }
    const d = selected.data as { file_path: string; line: number };
    let cancelled = false;
    setSnippet(null);
    setSnippetError(null);
    getRepoFile({ repo_root: repoRoot, path: d.file_path })
      .then((res) => {
        if (cancelled) return;
        const lines = res.content.split("\n");
        setSnippet(lines.slice(Math.max(0, d.line - 1), d.line + 17));
      })
      .catch((exc) => {
        if (!cancelled) {
          setSnippetError(exc instanceof Error ? exc.message : String(exc));
        }
      });
    return () => {
      cancelled = true;
    };
  }, [selected, repoRoot, repoMap]);

  const counts = useMemo(() => {
    const c: Record<Tab, number> = {
      all: items.length,
      model: 0,
      route: 0,
      telemetry: 0,
      adr: 0,
    };
    for (const item of items) c[item.kind] += 1;
    return c;
  }, [items]);

  const selectFacet = (f: Facet) => {
    const next =
      facet && facet.kind === f.kind && facet.key === f.key
        ? null
        : { kind: f.kind, key: f.key };
    setFacet(next);
    setTab(next ? f.kind : "all");
  };

  return (
    <section className="pane-spec" aria-labelledby="explorer-heading">
      <div className="pane-head">
        <h2 id="explorer-heading" className="sr-only">
          Repository contract explorer
        </h2>
        <span className="tab on">Contract explorer</span>
        <span className="meta-right">
          {repoMap
            ? `${items.length} indexed · ${repoMap.indexed_files.length} files`
            : "index a repository first"}
        </span>
      </div>

      <div className="scroll">
        {!repoMap ? (
          <p className="empty-note">
            Index a repository from the rail first — the explorer lists every
            contract the indexer found.
          </p>
        ) : items.length === 0 ? (
          <p className="empty-note">
            The index found no contracts in this repository.
          </p>
        ) : (
          <div className="cxe-grid">
            <aside className="cxe-facets">
              <div className="cxe-facet-head mono">Contract types</div>
              {facets.map((group) => (
                <div key={group.kind} className="cxe-facet-group">
                  <div className="cxe-facet-kind mono">{KIND_LABEL[group.kind]}</div>
                  {group.facets.map((f) => (
                    <button
                      key={`${f.kind}:${f.key}`}
                      type="button"
                      className={`cxe-facet${
                        facet && facet.kind === f.kind && facet.key === f.key
                          ? " on"
                          : ""
                      }`}
                      onClick={() => selectFacet(f)}
                    >
                      <span>{f.label}</span>
                      <span className="mono cxe-facet-count">{f.count}</span>
                    </button>
                  ))}
                </div>
              ))}
              <div className="cxe-index-health">
                <div className="mono cxe-facet-head">Index health</div>
                <div className="mono cxe-health-line">
                  {items.length} contracts · {repoMap.indexed_files.length}{" "}
                  indexed files
                </div>
              </div>
            </aside>

            <div className="cxe-list">
              <div className="cxe-tabs" role="tablist">
                {TABS.map((t) => (
                  <button
                    key={t.id}
                    type="button"
                    role="tab"
                    aria-selected={tab === t.id}
                    className={`cxe-tab${tab === t.id ? " on" : ""}`}
                    onClick={() => {
                      setTab(t.id);
                      setFacet(null);
                    }}
                  >
                    {t.label}
                  </button>
                ))}
                <span className="mono cxe-sort">
                  {visible.length} shown · sort: index order
                </span>
              </div>
              <div className="cxe-rows">
                {visible.length === 0 ? (
                  <p className="empty-note">No contracts match this filter.</p>
                ) : (
                  visible.map((item) => {
                    const key = itemKey(item);
                    const meta = rowMeta(item);
                    const mono = item.kind !== "model" && item.kind !== "adr";
                    return (
                      <button
                        key={key}
                        type="button"
                        className={`cxe-row${selectedKey === key ? " on" : ""}`}
                        onClick={() => setSelectedKey(key)}
                      >
                        <span
                          className={`cxe-row-name${mono ? " mono" : ""}`}
                        >
                          {item.kind === "route" ? (
                            <>
                              <span className="cxe-method">
                                {item.data.method}
                              </span>{" "}
                              {item.data.path}
                            </>
                          ) : (
                            rowLabel(item)
                          )}
                        </span>
                        <span className="cxe-chip mono">{item.tag}</span>
                        <span className="mono cxe-row-cite">
                          {citationOf(item)}
                        </span>
                        {meta ? (
                          <span className="mono cxe-row-meta">{meta}</span>
                        ) : null}
                      </button>
                    );
                  })
                )}
              </div>
            </div>

            <div className="cxe-detail">
              {selected ? (
                <DetailPane
                  item={selected}
                  snippet={snippet}
                  snippetError={snippetError}
                  repoMap={repoMap}
                />
              ) : (
                <p className="empty-note">Select a contract to inspect it.</p>
              )}
            </div>
          </div>
        )}
      </div>
    </section>
  );
}

function DetailPane({
  item,
  snippet,
  snippetError,
  repoMap,
}: {
  item: ExplorerItem;
  snippet: string[] | null;
  snippetError: string | null;
  repoMap: RepoMap;
}) {
  const d = item.data as { file_path: string; line: number };
  const citation = `${d.file_path}:${d.line}`;
  const totalContracts =
    repoMap.models.length +
    repoMap.routes.length +
    repoMap.telemetry.length +
    repoMap.adrs.length;

  return (
    <div className="cxe-detail-inner">
      <div className="cxe-detail-head">
        <div className="cxe-detail-chips">
          <span className="cxe-chip mono">
            {KIND_LABEL[item.kind].slice(0, -1)} · {item.tag}
          </span>
        </div>
        <h3 className="cxe-detail-title">{rowLabel(item)}</h3>
        <div className="mono cxe-detail-cite">{citation}</div>
      </div>

      {snippetError ? (
        <p className="error-banner" role="alert">
          {snippetError}
        </p>
      ) : null}
      {snippet && snippet.length > 0 ? (
        <div className="cxe-snippet mono">
          {snippet.map((line, i) => (
            <div key={i} className="cxe-snippet-line">
              {line || " "}
            </div>
          ))}
        </div>
      ) : null}

      {item.kind === "model" ? (
        <>
          <div className="mono cxe-detail-label">
            Schema — {item.data.fields.length} field
            {item.data.fields.length === 1 ? "" : "s"}
          </div>
          <div className="cxe-fields">
            {item.data.fields.map((f) => (
              <div key={f.name} className="cxe-field">
                <span className="mono cxe-field-name">{f.name}</span>
                <span className="mono cxe-field-type">{f.type_annotation}</span>
                <span className="mono cxe-field-req">
                  {f.required ? "required" : "optional"}
                </span>
              </div>
            ))}
          </div>
        </>
      ) : null}

      {item.kind === "route" ? (
        <div className="cxe-fields">
          <div className="cxe-field">
            <span className="mono cxe-field-name">method</span>
            <span className="mono cxe-field-type">{item.data.method}</span>
            <span className="mono cxe-field-req">{item.data.path}</span>
          </div>
          <div className="cxe-field">
            <span className="mono cxe-field-name">handler</span>
            <span className="mono cxe-field-type">
              {item.data.function_name}
            </span>
            <span className="mono cxe-field-req" />
          </div>
          {item.data.request_model ? (
            <div className="cxe-field">
              <span className="mono cxe-field-name">request</span>
              <span className="mono cxe-field-type">
                → {item.data.request_model}
              </span>
              <span className="mono cxe-field-req" />
            </div>
          ) : null}
          {item.data.response_model ? (
            <div className="cxe-field">
              <span className="mono cxe-field-name">response</span>
              <span className="mono cxe-field-type">
                → {item.data.response_model}
              </span>
              <span className="mono cxe-field-req" />
            </div>
          ) : null}
        </div>
      ) : null}

      {item.kind === "telemetry" ? (
        <>
          <div className="mono cxe-detail-label">
            Properties — {item.data.properties.length}
          </div>
          <div className="cxe-props">
            {item.data.properties.length === 0 ? (
              <span className="mono cxe-field-req">none declared</span>
            ) : (
              item.data.properties.map((p) => (
                <span key={p} className="cxe-prop mono">
                  {p}
                </span>
              ))
            )}
          </div>
        </>
      ) : null}

      {item.kind === "adr" ? (
        <div className="cxe-fields">
          <div className="cxe-field">
            <span className="mono cxe-field-name">id</span>
            <span className="mono cxe-field-type">{item.data.adr_id}</span>
            <span className="mono cxe-field-req">{item.data.status}</span>
          </div>
          <div className="cxe-field">
            <span className="mono cxe-field-name">title</span>
            <span className="mono cxe-field-type">{item.data.title}</span>
            <span className="mono cxe-field-req" />
          </div>
        </div>
      ) : null}

      <div className="cxe-detail-foot mono">
        repomap · {totalContracts} contracts · {repoMap.indexed_files.length}{" "}
        indexed files
      </div>
    </div>
  );
}
